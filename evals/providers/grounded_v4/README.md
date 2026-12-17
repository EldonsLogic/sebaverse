# Fixed-v3 Haiku 5.5 comparison

This candidate uses the exact original v3 cases, policy, sources and rubric. Model/settings and tariff differ; earlier outcomes and allowances remain unchanged.

Grant: maximum eight calls, 384 output tokens, USD 0.25 inside existing USD 30, no retries, renewed expiry 18 December 2026 00:00 UTC (02:00 Cairo). Requests explicitly disable thinking at medium effort and select global inference. Native usage is priced with the separate short-context profile. Default is dry.

Preparation/review/check status: `development/evidence/haiku55-comparison-2026-12-16/README.md`. Operator command after final acceptance/CI: `backend/.venv/bin/python tools/eval_grounded_tutor_live.py --version v4 --live` once, hidden key only. Offline replay: `--version v4 --replay`. No candidate call has run.

The founder approved renewal on 17 December after the original unused window expired. `expired-grant-20261216.json` preserves that closed grant; only scope identity, expiry and authority wording change. Requests and all budget limits are unchanged.
