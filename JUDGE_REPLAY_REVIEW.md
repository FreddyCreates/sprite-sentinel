# Judge-facing replay — isolated review candidate

This is a separate, read-only HTTP process for a competition judge to inspect the
interruption/recovery interaction. It imports no owner worker, database, capability
or connector code. Its only data is six explicitly labeled illustrative fixture
steps; it accepts no user-controlled input, no repository name, no receipt IDs,
no arbitrary evidence file, and no command. Unknown routes return 404 and mutation
methods return 405. The actual owner listener and files are unchanged.

Local-only, explicit opt-in:

    python3 judge_demo.py --enable-judge-demo --port 8081

It binds to loopback only. It is not yet a public URL. It cannot fetch GitHub,
voice, models, or Fly. Its displays remain labeled "local fixture" and "not
certified". It is a replay, not evidence that an actual Sprite or connector ran.
No actual production data are included.

Validation (Python standard library for server tests; optional Playwright browser):
    
    python3 -m unittest -v test_judge_demo test_relay
    CHROMIUM_PATH=/path/to/chromium python3 judge_browser_check.py

## Public launch gate, not completed

Public repo and public demo require separate owner approval. Keep this process
separate from the private owner capability listener and its state. Before making
a public URL, authorize the competition-only repo and exact deployment, provision
an isolated allowed Sprite without charge, and perform the original real connector
certification privately. Only after independently verifying that the approved
repository is public and the actual evidence belongs to that exact repository,
review a fixed redacted proof artifact separately. A future public projection may
show approved aggregate counts, evidence time, and non-secret attestation
limitations, never raw provider rows, owner mission/credential IDs, repository
inventories or private URLs. Do not automatically project the owner's database.
No production proof mode is implemented or claimed. Judges must be told this is
an illustrative local replay until those real gates are met.
