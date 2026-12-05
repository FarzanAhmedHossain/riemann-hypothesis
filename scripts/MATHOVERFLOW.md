# MathOverflow API access for Claude Code

`scripts/mathoverflow.py` is a read-only client for MathOverflow. It uses the Stack Exchange
API 2.3 and only the Python standard library.

```bash
python3 scripts/mathoverflow.py status                 # which credentials are being applied
python3 scripts/mathoverflow.py search "riemann hypothesis" --tag nt.number-theory --sort votes
python3 scripts/mathoverflow.py question 17209         # question with its Markdown body
python3 scripts/mathoverflow.py answers 17209          # answers, highest score first
python3 scripts/mathoverflow.py comments 17232         # comments on a question or answer
python3 scripts/mathoverflow.py me | inbox | my-questions | my-answers | reputation
python3 scripts/mathoverflow.py raw tags/riemann-hypothesis/faq pagesize=5   # any GET endpoint
```

Add `--json` to see the raw API response, and `--page/--pagesize` to page through results.

Public commands need no credentials and allow 300 requests per day per IP. `me`, `inbox`,
`my-*` and `reputation` need an access token. Adding an application key raises the quota to
10,000 requests per day.

## One-time setup

1. **Register an application** at <https://stackapps.com/apps/oauth/register>:
   - *OAuth Domain*: `stackexchange.com`
   - tick **Enable Client Side OAuth Flow**
   - The next page shows the **Client Id** and the **Key**. You don't need the client secret,
     so don't share it.

2. **Get an access token for your account.** Open this URL in your browser, with your Client Id
   in place of `CLIENT_ID`, and approve the request:

   ```
   https://stackoverflow.com/oauth/dialog?client_id=CLIENT_ID&scope=read_inbox,no_expiry,private_info&redirect_uri=https://stackexchange.com/oauth/login_success
   ```

   The browser then lands on `https://stackexchange.com/oauth/login_success#access_token=...`.
   Your token is the text after `access_token=` and before the next `&`, if there is one.

   These scopes are read-only. `no_expiry` makes the token last until you revoke it. Leave out
   `write_access` unless you want tools to be able to post, comment or vote as you.

3. **Store the credentials as headers, not in files or URLs.** The Stack Exchange API reads
   them from these HTTP headers:

   | Header | Value |
   |---|---|
   | `X-API-Key` | the application **Key** |
   | `X-API-Access-Token` | the **access token** |

   - *Claude Code cloud sessions:* in the cloud environment's settings, add both as
     **Network secrets** for host `api.stackexchange.com`. Each one goes in its own header
     with no prefix. The proxy adds them to every request, and the client needs no
     configuration.
   - *Local machine:* `export MO_API_KEY=...` and `export MO_ACCESS_TOKEN=...`. The client sends
     them as the same headers.

4. Check: `python3 scripts/mathoverflow.py status` should say "application key applied" and
   "signed in as <your name>".

## Revoking

Remove the token from your Stack Exchange account's authorized applications. You can also
call `https://api.stackexchange.com/2.3/access-tokens/<token>/invalidate`. Then delete the
network secrets.
