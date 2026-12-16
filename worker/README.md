# Course gate (Cloudflare Worker)

Locks the "Run the Agent" button to course members. The website sends the ID; the Worker answers `{"ok": true|false}`.
The ID list is stored only as the Worker secret `ROSTER`. It is never in this repository or the web page.

## Deploy (about 20 minutes, free, no credit card)

1. Sign up at https://dash.cloudflare.com/sign-up (free plan).
2. Left menu: **Compute (Workers)** → **Workers & Pages** → **Create** → **Create Worker** → name it `dg-gate` → **Deploy**.
3. **Edit code** → delete everything → paste `gate.js` from this folder → **Deploy**.
4. Back on the Worker page: **Settings** → **Variables and Secrets** → **Add** → Type **Secret**, Name `ROSTER`,
   Value = all student and staff IDs, separated by commas → **Deploy**.
5. Copy the Worker URL (like `https://dg-gate.<name>.workers.dev`) and send it to whoever builds the site.
6. In `agent/build_w13.py`, set `const GATE='<the URL>';`, rebuild, check, push.

## Behaviour

- `GATE` empty: no lock (same as before).
- Wrong ID: "Not on the course list".
- Worker unreachable: the Agent runs anyway, so the site never breaks.
- After one successful unlock, the same browser is remembered.
- This is a course gate, not strong security: the news source itself is public.
