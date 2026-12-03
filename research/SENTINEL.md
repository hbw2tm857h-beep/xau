# The Sentinel's live record: entry-read variants and observations

Fixed on 3 Dec 2026, before the Sentinel had made a read. Code: `bot/src/reads.js` (rules), `bot/src/brain.js` (the live loop), `sentinel_log.py` (export to `data/sentinel/`).

## Why

Rounds 1-44 tested 1,628 ideas on gold's history, and the history is used up: every new idea is checked on data earlier rounds have already looked at. The Sentinel reads gold live, so what it sees from now on has not been fitted by anyone. This file fixes, before any of it exists, what is recorded and how it will be judged, so the live record can settle questions history no longer can.

## What is recorded

**Observations.** Every 15-minute turn the Sentinel sees (a BOS, a CHoCH, or a close beyond the extreme of the three candles before it), whether or not any rule takes it, with its context at that moment: direction, kind of turn, price, hourly ATR, session, daily trend, hourly and 15-minute structure, the level touched from the trade's side (kind, distance in ATRs, whether it is a retest), room to the next opposing level in ATRs, minutes to the next and since the last listed release, which variants took it and, if V1 did not, why. For 24 hours after, the best move for it and the worst against it (in ATRs) at 1, 4 and 24 hours.

**Reads.** Five variants, each with its own record, one open read at a time per variant:

| Variant | Rule |
|---|---|
| V1 `v1_pullback` (posted) | Daily trend (or, with none, hourly structure) agrees; price came back to a level from the trade's side within 90 minutes; any 15-minute turn the trade's way; stop 0.1 ATR beyond the level and the turn, between 0.2 and 1.5 ATR; at least 1.5R to the next opposing level; target 2R or the room, whichever is less |
| V2 `v2_pullback_choch` | V1, confirmed only by a CHoCH |
| V3 `v3_retest` | V1, only at a level broken the trade's way in the last 8 hours |
| V4 `v4_hourly_agrees` | V1, and the hourly structure agrees |
| V5 `v5_no_level` (control) | Any 15-minute turn with the trend; stop 0.1 ATR beyond the turn, between 0.2 and 1.5 ATR; target 2R |

A read settles at its stop, its target or after 24 hours at the price then, less $0.35. Prices are sampled once a minute from gold-api.com spot, so a wick inside a minute can be missed; that is the same for every variant.

## Review, fixed now

When V1 has 50 closed reads, each variant is read once:

* V1 **holds** if its average R is above zero and above V5's over the same period. Beating V5 is what shows that the levels add something beyond trading turns with the trend.
* V2-V4 are reported against V1. A variant that beat V1 is a lead for the next review, not a change.
* The observations are then read for what separated reads that worked from those that did not. Anything found that way is a new hypothesis, tested on the reads that come after it, never on the ones it came from.

No variant reaches members because of this review alone: a variant that holds goes to Bradley as the case for a decision. The research tags W1-W6 (`research/live_watch.py`) can be joined to these records afterwards from their timestamps, because each uses public data with known publication times.
