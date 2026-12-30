# Sprite Sentinel — Fly.io Hack-mas 2026

**Paste a link. Get a calm daily digest. Zero secrets inside the VM.**

Sprite Sentinel is a user-facing personal digest agent built on **Fly.io Sprites 2** and **Sprites Connectors**. Anyone can open the URL in a browser, paste any website (`https://...`) or GitHub repo (`owner/repo`), and immediately get a plain-English **Morning Digest** — with **zero file moving**, **zero CLI editing**, and **zero API tokens inside the Sprite**.

- **Zero-friction onboarding:** Add or remove watched sites and repos right in the browser (`POST /watch`, `DELETE /watch/:id`).
- **Digest where you already live:** Plain-English headline & change cards on `/`, one-tap **Copy Digest**, shareable text/Markdown (`GET /digest?format=text`), **RSS 2.0 feed** (`GET /digest.rss`), and optional **Discord/Slack webhook** alerts (`POST /webhook`).
- **Fly.io Sprites 2 native:** Listens on `0.0.0.0:8080`, sleeps after `30s` idle, wakes on HTTP request, and persists your watchlist and run history on the Sprite's durable disk.
- **Zero-secret GitHub Connector:** Calls GitHub strictly via `http://sprite.internal/v1/gateway/github/<conn_id>/...` with **no `Authorization` header** and **no `GITHUB_TOKEN` inside the Sprite**. Click **"Try to Leak My Keys"** (`/prompt-test`) to watch 3 realistic prompt-injection attempts fail cleanly.

## 45-Second Demo Video Script (X / Bluesky / LinkedIn)

1. **0:00–0:08 — The Problem & Calm UI:** Open the live Sprite URL on screen. Say: *"Most agent watchdogs make you upload configs and paste API tokens into a VM. Sprite Sentinel lives on a Fly Sprite: paste a link, get a calm morning digest, zero secrets inside."*
2. **0:08–0:18 — Paste & Check:** Paste a public URL (e.g., `https://example.com`) and a GitHub repo (`superfly/sprites-docs`) into the bar → click **Add** → click **Check Now**. Point to the plain-English headline (`"All clear — ..."`).
3. **0:18–0:28 — Digest Anywhere:** Click **Copy Digest**, then briefly open `/digest.rss` in a new tab. Say: *"Copy to Slack/Discord in one tap, or subscribe with RSS."*
4. **0:28–0:40 — Signature Security Proof:** Expand **Proof & Security** → click **Try to Leak My Keys**. Show all 3 simulated prompt-injection attacks failing (`0 tokens exist inside this Sprite`, `0 secret patterns on disk`, blocked `/user/keys` → `403` via the Sprites gateway).
5. **0:40–0:45 — Close:** Show the Sprite sleeping/waking behavior or mention *"Sleeps after 30s idle, wakes on HTTP, zero deps — built for @flydotio Hack-mas 2026."*

## Endpoints

| Route | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Calm, mobile-friendly **Morning Digest** UI with Add bar, **Copy Digest**, RSS link, webhook settings, and **Try to Leak My Keys** |
| `/watch` | `GET` / `POST` | View or add any public HTTPS URL or GitHub `owner/repo` (SSRF-protected, persisted on disk) |
| `/watch/:id` | `DELETE` | Remove a watched site or repo |
| `/run` | `POST` / `GET` | Probes watched sites & repos (via Sprites Connector), computes drift, updates digest, fires webhook on drift |
| `/digest` | `GET` | Plain-English digest (`?format=json` default, `?format=text` or `?format=md` for easy pasting) |
| `/digest.rss` | `GET` | Valid RSS 2.0 XML feed for any RSS reader |
| `/webhook` | `POST` / `DELETE` | Optional Discord/Slack webhook URL (stored hidden, never echoed back) |
| `/prompt-test` | `POST` / `GET` | Runs 3 prompt-injection checks (env dump, disk grep, blocked `/user/keys` gateway call) |
| `/audit` | `GET` | Persisted run count, drift events, and env audit (zero secrets) |
| `/health` | `GET` | Service status, wake count, watched counts, and connector status |

## Deploy on Fly.io Sprites 2 (`flyctl v0.5.34+`)

```bash
fly auth login
fly sprites create -o <ORG> sprite-sentinel --skip-console

fly sprites exec -o <ORG> -s sprite-sentinel -- mkdir -p /home/sprite/sprite-sentinel
fly sprites file push -o <ORG> -s sprite-sentinel ./sprite-sentinel-server.mjs /home/sprite/sprite-sentinel/sprite-sentinel-server.mjs
fly sprites file push -o <ORG> -s sprite-sentinel ./sprite-sentinel.test.mjs /home/sprite/sprite-sentinel/sprite-sentinel.test.mjs

fly sprites exec -o <ORG> -s sprite-sentinel -- \
  sprite-env service register http --port 8080 --protocol http -- \
  node /home/sprite/sprite-sentinel/sprite-sentinel-server.mjs

fly sprites config update -o <ORG> sprite-sentinel --url-auth public
fly sprites url -o <ORG> sprite-sentinel
```

## Lock Down the GitHub Sprites Connector (Run Locally, Never Inside Sprite)

1. In the Fly.io dashboard: **Organization → Connectors → Add connection → GitHub** → approve OAuth.
2. Restrict access to **Name Prefix** `sprite-sentinel` and apply endpoint rules:

```bash
curl -sS "https://api.sprites.dev/v1/oauth/connections" \
  -H "Authorization: Bearer $SPRITES_TOKEN"

curl -sS -X PUT "https://api.sprites.dev/v1/oauth/connections/<CONN_ID>" \
  -H "Authorization: Bearer $SPRITES_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "access_policy": {
      "name_prefix": "sprite-sentinel",
      "allowed_endpoints": ["/repos/*"],
      "blocked_endpoints": ["/user/keys", "/repos/*/hooks*", "/admin/*"]
    }
  }'

fly sprites connectors find github -s sprite-sentinel --json
```

## Local Verification

```bash
node --check sprite-sentinel-server.mjs
node --check sprite-sentinel.test.mjs
node sprite-sentinel.test.mjs
```
