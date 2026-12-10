# Continue Sebaverse from the reconciled checkpoint

Read AGENTS.md, CURRENT-STATE.md, QUALITY-BAR.md and ACTIVE-HANDOFF.md, then query the relevant task with tools/brief.py. Compare actual Git and remote before edits; preserve untracked `.claude/`.

Verified on 10 December: main `84d25dfd5e52d8c24f7c68df26e27e7c94ec60c9`; active proposal branch `codex/claude-gemini-adapter-proposal-2026-12-09`, starting HEAD `8fd52dd2f2cc38b7579cbe0c2b2a18a9f9254a4b`.

Read section 4 of development/claude-gemini-adapter-proposal-2026-12-09.md for corrected implementation boundaries. Implementation/live evaluation remain separate decisions. No budget, keys, provider data-training permission or API call is authorized yet. Existing scripted alpha remains the runtime.

Local model experiment is closed; evidence is on main, model/runtime directories deleted. Do not reinstall or run a model. Keep held infrastructure untouched; no force-push, direct main push, merge or deployment. Follow the handover-first protocol and preserve historical evidence.
