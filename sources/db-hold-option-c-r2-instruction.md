# U46 — One reviewed Option C recovery build-and-scan attempt (`r2`)

3 December 2026, current project chat. Assistant asked the concrete `AUTH-030` question immediately after `AUTH-029` run `47109443610` failed on `lib/apk/db/scripts.tar.gz`:

> May I record `U46` / `AUTH-030` to apply the minimal inspector fix (add `"lib/apk/db/scripts.tar.gz"` to `APK_DB_ALLOWED_PATHS` and collect all unexpected APK-layer members before raising), add regression tests, obtain fresh independent preparation review, and run ONE Option C build-and-scan attempt on new previously absent ref `codex/postgres-option-c-authorized-20261203-r2`?
> Same boundaries: offline `--network none`, exec-form `/sbin/apk`, `--no-scripts`, zero PostgreSQL startup, zero retries, all 27 `AUTH-007` files and all 4 consumed execution refs untouched, and independent review of the live scan artifact.

Founder replied immediately:

> Continue please

Recorded as contextual founder approval (`AUTH-030`) for one single-attempt Option C build-and-scan run on previously absent `codex/postgres-option-c-authorized-20261203-r2` after independent preparation review passes. Same boundaries as `AUTH-029`: no PostgreSQL startup, no retries, no `AUTH-007` rebinding, no held-PR merges, no spend, no deployment.
