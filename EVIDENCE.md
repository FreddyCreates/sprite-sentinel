# Verification status — December 29, 2026

- 10/10 isolated Python tests passed, including real process interruption, one committed receipt after restart, stale epoch fence, one lease among eight concurrent contenders, exact request replay and scoped connector validation.
- Real Chromium desktop (1280) and mobile (390) checks passed through loopback UI using fixture connector transport. Voice transcript confirmation and text fallback supported; actual microphone recognition not certified.
- Fly account, real Sprite, real connector/provider and public hosting remain unverified. No registration or submission.
- New standalone source written during Hack-mas, inspired by durable workflow concepts. No existing production source or credentials are included. A public license has not been selected.
- Raw local logs, ZIP, runtime ledger, generated owner capability and caches are intentionally excluded from this repository. This summary records historical checks, not a fresh hosted certification.

## December 31 slow-connector review
- 13/13 standard-library tests passed. Real local HTTP discovery and repository GET delayed 11 seconds each: elapsed 22.047 seconds, exactly two GETs, one claim, one receipt; an independent claim after 20.4 seconds was rejected. No database clock manipulation in this test.
- Cancel during discovery: one discovery GET, zero subsequent repository GETs or receipts. Old owner/epoch cannot renew after pause or replacement. The original crash fixture retains its separately disclosed simulated lease expiry.
- Lease is checked and renewed immediately before each GET, not blindly on a background heartbeat. The existing per-socket timeout is not a hard whole-response deadline; streaming stalls and multi-host real provider conditions remain unverified. Browser tests are historical, not rerun here. No actual provider, account, connector or deployment used.

## Sprite Sentinel local candidate

- Actual owner browser at 390 and 1280: owner-authenticated mission, in-flight scope change to issues, discarded old pull response, receipt completion, authenticated digest preparation, reload recovery of identical digest. No horizontal overflow or browser errors.
- Separate judge browser at 390 and 1280: explicit fixture status through six steps, reset, no external calls or mutations.
- New digest tests: authenticated completed read, unavailable unfinished and out-of-scope receipts, receipt integrity and exact receipt binding, control characters neutralized in copied titles. No connector calls are made by the digest read.
- All tests use isolated synthetic fixtures; no evidence of a deployed Sprite or live connector.
