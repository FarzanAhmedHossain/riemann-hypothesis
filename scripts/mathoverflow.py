#!/usr/bin/env python3
"""Read-only command-line client for the MathOverflow (Stack Exchange API 2.3).

Credentials are sent as HTTP headers, never in URLs:

  X-API-Key           your Stack Apps application key   (raises quota 300 -> 10,000/day)
  X-API-Access-Token  your OAuth access token            (needed for `me`, `inbox`, ...)

In a Claude Code cloud session the environment's *network secrets* inject both
headers for api.stackexchange.com, so nothing needs to be configured here.
On a local machine, set MO_API_KEY and MO_ACCESS_TOKEN instead.

Public commands (question, answers, search, user, ...) work with no credentials.
See scripts/MATHOVERFLOW.md for setup.
"""
from __future__ import annotations

import argparse
import gzip
import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.stackexchange.com/2.3"
SITE = "mathoverflow"
# Default fields plus Markdown bodies of questions, answers and comments (and post links).
# Created once with /filters/create?base=default&include=question.body_markdown;
# answer.body_markdown;comment.body;comment.body_markdown;question.link;answer.link — filters never expire.
BODY_FILTER = "!FuhdYD2u)f5mDpBvoEM6dWN5ib"


class ApiError(RuntimeError):
    pass


def call(path: str, params: dict | None = None, *, site: bool = True) -> dict:
    """GET an API path and return the decoded JSON wrapper object."""
    query = {k: v for k, v in (params or {}).items() if v is not None}
    if site:
        query.setdefault("site", SITE)
    url = f"{API}/{path.lstrip('/')}?{urllib.parse.urlencode(query)}"
    headers = {"Accept-Encoding": "gzip", "User-Agent": "mathoverflow-cli/1.0"}
    if os.environ.get("MO_API_KEY"):
        headers["X-API-Key"] = os.environ["MO_API_KEY"]
    if os.environ.get("MO_ACCESS_TOKEN"):
        headers["X-API-Access-Token"] = os.environ["MO_ACCESS_TOKEN"]
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            encoding = response.headers.get("Content-Encoding")
    except urllib.error.HTTPError as err:  # the API returns JSON error bodies with 4xx codes
        raw, encoding = err.read(), err.headers.get("Content-Encoding")
    if encoding == "gzip":
        raw = gzip.decompress(raw)
    data = json.loads(raw)
    if "error_id" in data:
        raise ApiError(f"{data.get('error_name')} ({data['error_id']}): {data.get('error_message')}")
    if data.get("backoff"):  # the API asks clients to wait before the next call to this method
        print(f"[api asks for a {data['backoff']}s backoff]", file=sys.stderr)
        time.sleep(data["backoff"])
    return data


def text(value: str | None) -> str:
    return html.unescape(value or "")


def show_posts(items: list[dict], kind: str) -> None:
    for it in items:
        when = time.strftime("%Y-%m-%d", time.gmtime(it.get("creation_date", 0)))
        owner = text(it.get("owner", {}).get("display_name"))
        if kind == "question":
            mark = "✓" if it.get("is_answered") else " "
            print(f"[{it['question_id']}] {mark} score {it.get('score', 0):>4}  "
                  f"{it.get('answer_count', 0)} ans  {when}  {owner}")
            print(f"    {text(it.get('title'))}")
            if it.get("tags"):
                print(f"    tags: {', '.join(it['tags'])}")
            print(f"    {it.get('link', '')}")
        else:
            mark = "✓" if it.get("is_accepted") else " "
            print(f"[answer {it['answer_id']} on q{it.get('question_id')}] {mark} "
                  f"score {it.get('score', 0)}  {when}  {owner}")
        if it.get("body_markdown") or it.get("body"):
            print(text(it.get("body_markdown") or it.get("body")).strip())
            print("-" * 72)


def finish(data: dict, args) -> None:
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    print(f"[quota {data.get('quota_remaining')}/{data.get('quota_max')}"
          f"{', more pages' if data.get('has_more') else ''}]", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", action="store_true", help="print the raw API response")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--pagesize", type=int, default=20)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="check connectivity and which credentials are being applied")
    sub.add_parser("me", help="your MathOverflow profile (needs access token)")
    sub.add_parser("inbox", help="your unread inbox items (needs read_inbox scope)")
    sub.add_parser("my-questions", help="your questions (needs access token)")
    sub.add_parser("my-answers", help="your answers (needs access token)")
    sub.add_parser("reputation", help="your recent reputation changes (needs access token)")
    q = sub.add_parser("question", help="a question with its body, e.g. `question 12345`")
    q.add_argument("ids", nargs="+")
    a = sub.add_parser("answers", help="answers to a question, with bodies")
    a.add_argument("id")
    c = sub.add_parser("comments", help="comments on a question or answer")
    c.add_argument("id")
    s = sub.add_parser("search", help="full-text search, e.g. `search 'riemann hypothesis' --tag nt.number-theory`")
    s.add_argument("query")
    s.add_argument("--tag", action="append", default=[])
    s.add_argument("--sort", default="relevance", choices=["relevance", "votes", "creation", "activity"])
    u = sub.add_parser("user", help="a user's public profile by id")
    u.add_argument("id")
    r = sub.add_parser("raw", help="GET any API path, e.g. `raw tags/nt.number-theory/info`")
    r.add_argument("path")
    r.add_argument("param", nargs="*", help="extra key=value query parameters")
    args = p.parse_args(argv)

    paging = {"page": args.page, "pagesize": args.pagesize}
    try:
        if args.cmd == "status":
            info = call("info")
            print(f"MathOverflow API reachable; {info['items'][0]['total_questions']} questions.")
            print(f"quota max {info['quota_max']}: "
                  + ("application key applied" if info["quota_max"] > 300 else "no application key"))
            try:
                me = call("me")
                print(f"access token applied: signed in as {text(me['items'][0]['display_name'])}"
                      if me.get("items") else "access token applied, but no MathOverflow profile")
            except ApiError as err:
                print(f"no usable access token ({err})")
            return 0
        if args.cmd == "me":
            data = call("me")
            for it in data["items"]:
                print(f"{text(it['display_name'])} (user {it['user_id']}), reputation {it['reputation']}")
                print(f"badges {it.get('badge_counts')}  {it.get('link')}")
        elif args.cmd == "inbox":
            data = call("me/inbox/unread", {**paging, "filter": "withbody"})
            for it in data["items"]:
                when = time.strftime("%Y-%m-%d %H:%M", time.gmtime(it["creation_date"]))
                print(f"{when}  {it['item_type']}: {text(it.get('title'))}\n    {it.get('link')}")
                if it.get("body"):
                    print(f"    {text(it['body'])[:300]}")
            if not data["items"]:
                print("No unread inbox items.")
        elif args.cmd == "my-questions":
            data = call("me/questions", {**paging, "sort": "activity"})
            show_posts(data["items"], "question")
        elif args.cmd == "my-answers":
            data = call("me/answers", {**paging, "sort": "activity"})
            show_posts(data["items"], "answer")
        elif args.cmd == "reputation":
            data = call("me/reputation", paging)
            for it in data["items"]:
                when = time.strftime("%Y-%m-%d", time.gmtime(it["on_date"]))
                print(f"{when}  {it['reputation_change']:+d}  {it['vote_type']} on {it['post_type']} {it['post_id']}")
        elif args.cmd == "question":
            data = call(f"questions/{';'.join(args.ids)}", {"filter": BODY_FILTER})
            show_posts(data["items"], "question")
        elif args.cmd == "answers":
            data = call(f"questions/{args.id}/answers", {**paging, "sort": "votes", "filter": BODY_FILTER})
            show_posts(data["items"], "answer")
        elif args.cmd == "comments":
            data = call(f"posts/{args.id}/comments", {**paging, "sort": "creation", "order": "asc",
                                                      "filter": BODY_FILTER})
            for it in data["items"]:
                print(f"[{it.get('score', 0)}] {text(it['owner'].get('display_name'))}: {text(it.get('body_markdown'))}")
        elif args.cmd == "search":
            data = call("search/advanced", {**paging, "q": args.query, "sort": args.sort, "order": "desc",
                                            "tagged": ";".join(args.tag) or None})
            show_posts(data["items"], "question")
        elif args.cmd == "user":
            data = call(f"users/{args.id}")
            for it in data["items"]:
                print(f"{text(it['display_name'])} (user {it['user_id']}), reputation {it['reputation']}  {it.get('link')}")
        elif args.cmd == "raw":
            extra = dict(kv.split("=", 1) for kv in args.param)
            data = call(args.path, extra)
            if not args.json:
                print(json.dumps(data, indent=2, ensure_ascii=False))
        finish(data, args)
    except ApiError as err:
        print(f"error: {err}", file=sys.stderr)
        if "access_token" in str(err) or "key" in str(err):
            print("hint: see scripts/MATHOVERFLOW.md for credential setup", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
