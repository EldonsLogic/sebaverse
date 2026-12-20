# Offline response review signals

DEV-017 scoped diagnostic follow-up; R063 and R068. Threat: structural checks miss teaching defects in synthetic responses; budget: one small standalone module, focused tests and independent review. No learner-facing integration or live evaluation is included.

The completed comparison remains frozen and consumed. This separate helper highlights obvious opposite-script responses and multiple question marks for reviewer attention. Script ratios cannot establish language, dialect, comprehension, single-step reasoning or teaching quality. Mixed/short text remains uncertain; one question can still contain multiple cues. Findings are triage signals, never a semantic pass or model eligibility decision.

Acceptance: bounded strict input; neutral characters excluded from script ratios; conservative opposite-script flags in both directions; multiple-question flag only for hints; synthetic negative and boundary tests; no evaluator/prompt/grant/receipt changes. No dependencies added. Historical scores remain unchanged. No new provider request or credential access.

Source ownership: module author owns only backend/modules/providers/grounded_review_signals.py; test author owns only backend/tests/resilience/test_grounded_review_signals.py. Root owns this record and handover. Independent reviewer reads the final delta. Actual results are recorded below after checks.

## Offline triage checkpoint — 17 December
Added standalone grounded_review_signals helper with independently authored synthetic tests; no existing evaluator or frozen artifact changed. Root final checks: focused 56 passed; full resilience 599 passed; document/economics/foundation and whitespace checks passed. Independent read-only review accepted with script/punctuation limitations explicitly retained. Private offline triage does not change historical grades, receipts, consumed scope or model eligibility. Next recommended work: define reviewed one-cue/language repair policy offline before any separately authorized future cohort. Current database supplier failure and all phase/learner holds remain.
