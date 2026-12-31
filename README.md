# Sprite Sentinel

**One approved project. A calm morning digest. Work that survives interruption.**

Sprite Sentinel is a standalone competition agent for personal, read-only
project review. It turns an observed GitHub issue and pull-request window into
an owner-reviewed digest with direct links, observation times, coverage limits,
and a local integrity receipt. A scope change while a request is in flight
fences off the old worker; completed compatible checkpoints survive restarts.

## Current implementation and status

- Private owner workspace: one exact operator-approved public GitHub
  repository, read-only connector access, voice transcript review where browser
  speech recognition is available, and equivalent typed commands.
- Durable SQLite state: exclusive leases, epoch fencing, idempotent command
  references, recovery and one final local receipt per completed epoch.
- Morning Digest: an authenticated projection of the current completed receipt.
  Plain-English scope and provenance, timestamps, every observed row in the
  bounded window and owner-reviewed copy action. No public feed, automatic
  alert, background external publication, or arbitrary URL fetch.
- Separate judge process: an accessible illustrative six-step interactive
  replay. It cannot see the owner database, discover a connector, or dispatch
  commands. Its page and JSON are fixed local fixtures.

**Local source candidate only.** This does not claim a deployed Sprite, real
GitHub connector response, real microphone recognition, completed competition
submission, or live public URL. SHA-256 detects content changes against the
stored digest; it is not a platform attestation or tamper-proof signature.

The original `HACKMAS_README.md` is preserved as the initial concept, not
the current implementation or validated deployment procedure. This README is
the source of truth for the implemented release candidate. Any future broader
watchlist, messaging, or public evidence operation requires separate review.

## Quick start (Python 3.11+, standard library)

The native owner service is private/loopback-only. The exact repository must
be public and approved by the operator independently before any real connector
is accessed. Configure the actual Sprite connector separately with least
privilege read-only access to that repo, before running the owner service.
No GitHub key is supplied to the Python code; the scoped connector handles
provider authentication. A separate generated private owner capability protects
the local owner API.

    python sprite_sentinel.py --repo OWNER/PUBLIC-REPO --db /private/state/ledger.sqlite --token-file /private/state/owner.cap

Create the private state parent directory with owner-only permissions first.
Open the local owner workspace in the authorized environment, enter the private
owner capability, and issue `Review OWNER slash PUBLIC-REPO`. Voice input is
first transcribed and reviewed. While the mission is running, use `Pause`,
`Issues only`, `Pull requests only`, `Both`, `Resume` or `Cancel`. Reconnect
with the same owner identity to inspect the latest mission. On completion,
**Prepare digest**, inspect the read-only text, and explicitly copy if desired.

A local judge fixture never needs an owner credential:

    python judge_demo.py --enable-judge-demo --port 8081

It is loopback-only. Deploying a separately isolated public fixture process is
a distinct release decision; never publicly expose the owner service.

## Verification

    python -m unittest -v test_sentinel_digest test_relay test_judge_demo
    CHROMIUM_PATH=/path/to/chromium python browser_check.py
    CHROMIUM_PATH=/path/to/chromium python judge_browser_check.py

Tests use synthetic fixture data on isolated local loopback servers. No live
provider calls, financial action, account creation, external messages, or fees.
See `EVIDENCE.md` and `JUDGE_REPLAY_REVIEW.md`.

## Real competition certification still required

1. Verify the event requirements and appropriate Fly account/Sprite eligibility.
2. Authorize a separate competition-only Sprite and a public test repository;
   configure an exact read-only GitHub connector scope.
3. Privately certify a real connector read, the interrupted in-flight mission,
   restart recovery and receipt integrity. Explicitly disclose text fallback
   unless browser speech itself is actually certified.
4. Review a fixed, narrowly redacted proof artifact, never exposing owner
   capabilities, mission identifiers, private data or the owner API. Only then
   authorize a public demonstration URL and competition-only source publication.
5. Submit the exact approved entry through the official event process.

No license selected yet. Existing owner work and public concept are preserved.
