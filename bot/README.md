# LumnFx Discord app

Slash commands for the LumnFx server, served by a Cloudflare Worker over
Discord's HTTP interactions API (no always-on process, no dependencies).

| Command | What it does |
|---|---|
| `/open` | Trades and orders running now, as on the Open now post |
| `/stats` | The live track record in numbers and the latest five trades |
| `/alerts` | Buttons to turn Gold, Crypto and US indices pings on or off (adds or removes the role) |
| `/help` | What the bot does |

Replies are visible only to the member who asked. The numbers come from
`state.json`, `journal.json` and `nursery.json` in this repo, which the hourly
run commits; `src/data.js` mirrors `track_record.py`, so the bot and
#track-record always agree.

## Setup

1. Create the application in the Discord developer portal and copy its
   Application ID and Public Key into `wrangler.toml`.
2. On the Bot page, reset the token and store it as a Worker secret (it is
   never committed): `npx wrangler secret put DISCORD_BOT_TOKEN`.
3. `npx wrangler deploy`.
4. In the portal, set the Interactions Endpoint URL to the Worker's URL.
   Discord sends a signed PING, and the Worker registers the slash commands
   on the server when it receives it. Saving the URL again re-registers them, or, without the portal:
   `curl -X POST -H "x-admin-key: $ADMIN_KEY" https://lumnfx-bot.hvbfmwjzn9.workers.dev/admin/register`
   (ADMIN_KEY is a Worker secret; anything without it gets 403).
5. Invite the app with the `bot` and `applications.commands` scopes and the
   Manage Roles permission, then drag its role above Gold, Crypto and
   US indices so `/alerts` can change them.

## The Sentinel (`src/brain.js`)

An always-on Durable Object in the same Worker that wakes itself every minute
with its own alarm (the free plan's five cron triggers are all in use). It reads spot gold from gold-api.com, keeps three
days of minute prices, runs round 43's SMC structure logic on 15-minute candles
built from them (`src/sentinel_logic.js`, checked against
`research/srsmc_lab.py` on 4,000 candles: identical), and watches the map the
hourly run publishes in `brain.json` (`brain.py`). It posts as things happen:
price nearing, breaking or rejecting a level, a 15-minute BOS or CHoCH, sudden
moves, news before and after, the session opens, and the open trade nearing or
reaching its stop, target or entry. It also reads the chart for entries on its own: when price has just come back
to a level from the trade's side (a pullback into support in an uptrend, a
retest of a level it broke) and the 15-minute chart turns that way (a BOS,
CHoCH or a close beyond the last three candles), with the daily trend agreeing,
a stop beyond the level and room to the next opposing level, it posts an entry
read with entry, stop, target and its reasons. These reads are unproven: each
is followed to its stop or target (or 24 hours) and kept in the Sentinel's own
record, which every read and close quotes. Four more variants and a control are
tracked silently beside it, and every 15-minute turn is logged with its context
and what price did over the next 24 hours (`src/reads.js`, `research/SENTINEL.md`);
`sentinel_log.py` copies them into `data/sentinel/` every three hours. Trades for members are still decided
by the hourly run.

Secrets: `BRAIN_WEBHOOK` (the channel it posts to) and, optionally, `GH_TOKEN`, a
fine-grained token with Actions: write on this repo, so it can start the trade
watch (`watch.yml`) the moment an open trade nears a level. Check it with
`curl -X POST -H "x-admin-key: $ADMIN_KEY" https://lumnfx-bot.hvbfmwjzn9.workers.dev/admin/brain/dispatch-test`
(GitHub status 204 means it works). State:
`curl -H "x-admin-key: $ADMIN_KEY" https://lumnfx-bot.hvbfmwjzn9.workers.dev/admin/brain`.
