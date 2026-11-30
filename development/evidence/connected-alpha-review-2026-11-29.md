# Independent review of the connected local teaching alpha

30 November 2026 · DEV-013/014 bounded increment · AUTH-023/U37 · `/root/launcher_review`. **Accepted** for the original fraction lesson and ephemeral loopback session. The final review found no remaining blocker within that scope. [Scope](../connected-alpha-contract.md) · [Approval](../APPROVALS.md#auth-023--connected-local-teaching-alpha-29-november-2026)

## Findings and correction evidence

- A delayed action from an earlier tab could have matched a replacement session if both started at the same revision and the browser supplied its newest cookie. The reviewed backend allocates disjoint, JavaScript-safe revision ranges from a randomized process seed and counts accepted actions separately. The HTTP harness retains the old action, starts a replacement using the same browser cookie jar, then requires a 409 with the replacement's state unchanged.
- Early screenshots exposed possible wrapping between terms on a narrow source card. The frontend groups the operands and symbols into an atomic RTL expression with LTR fractions. The updated harness checks the actual location of terms on one line and their right-to-left order, rather than relying on markup alone.
- On the first corrected-browser rerun, the 360 px journey and its math checks passed. At 390 px, Skip and Start worked with the keyboard, but focus returned to the document body after transition. An independent Chrome focus trace reproduced it. The stage effect referenced a heading ref that was missing from the rendered heading. Preserved the failed report under `work/alpha-browser/focus-correction-failed.json` (SHA-256 `b33377cb7f1bd3bf002d484cb8a2cf0ec7ff21774d24aadb94725d5e590f10fd`). The second correction attached the ref. The final keyboard-only journey passed with focus on each new stage heading.

## Independently run checks

- `make test-alpha` returned exit code 0 with 15 passed in 0.48 seconds. Tests exercise middleware denials, fixture provenance, live synthetic scope and source expiry, session replacement and expiration, evidence and replay, safe static delivery and dedicated settings refusal. A separate isolated inline Python 3.12 service probe filled the 20-session cap, verified replacement and reset at capacity, and lowered the action cap only inside the probe to verify it denies a new command while allowing exact replay. That probe returned exit code 0.
- Invoking `backend/.venv/bin/python tools/run_teaching_alpha.py` with the enable flags removed, then with `SEBAVERSE_ENV=production SEBAVERSE_ENABLE_TEACHING_ALPHA=1`, independently returned exit code 2 in both cases. `lsof -nP -iTCP:5175 -sTCP:LISTEN` showed the dedicated process listening on `127.0.0.1:5175` only.
- `work/demo-toolchain/24.22.3/node tools/browser/alpha-smoke.mjs` returned exit code 0 with 34 checks against the released backend and final built assets on the verified loopback listener. The first restricted attempt could not launch the installed browser; the approved browser run used the same command. The final report is `work/alpha-browser/report.json` (SHA-256 `4647810a432dcc877c62ec63176126445ef57dafee8429f026e809a0814f16e8`). It covers real HTTP authority, stale cookie-generation requests, replay including a lost acknowledgment, source access and practice denial, correct/incorrect feedback, hint/no-hint evidence, reload/reset, targeted contrast/44 px controls, no horizontal overflow, equation direction and placement, keyboard/focus, and labelled fraction choices. The harness saw only approved local routes and found neither Web Storage nor IndexedDB writes. The checked JavaScript and CSS total 75,261 bytes with per-file gzip compression.
- Captured 28 final screenshots at 360, 390, 768 and 1440 px. Inspected `360-practice-feedback.png`, `390-guided-hint.png`, `768-source.png` and `1440-summary.png` under `work/alpha-browser/`. The tablet source keeps the equation together, the phone hint stays visibly distinct, and the summary reports both attempts and their different assistance. The browser checks and screenshots are targeted accessibility evidence. Full screen-reader and learner assessment remain outside this run.
- Reviewed the local launcher, dedicated Django settings and routes, narrow request parsing and dedicated static asset handling. The browser takes its stage, choices, feedback and summary from validated replies. Source retrieval, citation resolution, grading and evidence use existing scoped contracts. Session records are process memory, authenticated only by synthetic opaque fixture cookies, with no app database or real identity asserted.

## Verified snapshot

Working tree based on `825752f9014c4e1b476edfe9348b9c2094a61275` with final released sources and compiled files below. The browser used the installed Chrome and Node 24.22.3. `git diff --check` returned exit code 0.

| File | SHA-256 |
| --- | --- |
| `backend/teaching_alpha/content.py` | `2be633317aab2ee24a0030bada619d95dd06aa64d309f68c1cbe51e4e3e00f8b` |
| `backend/teaching_alpha/service.py` | `1d1656f19c41fe94c1c492c1f590dabf5d9d8be4120609f95b998265efc0760b` |
| `backend/teaching_alpha/views.py` | `edf213d0463b61a2278b8cf89494945306b073d0c81f0bec52e1da1da2bad135` |
| `backend/teaching_alpha/settings.py` | `588b55b9018d9dc3f160be4e3fb19055d43038cc6539ffb4d44fa4eb714a068b` |
| `backend/teaching_alpha/urls.py` | `67ed49c4021822f04b6a24d513dfa46b71ad6323035e1d81cc1d291dc5f24718` |
| `backend/tests/teaching_alpha/test_api.py` | `73082f5a0e8053d70c5df203ed677564d0937381b506e2738591ad973eec0a19` |
| `web/alpha/index.html` | `1f4b8550b2913f1518b7aeb80aaef547e6b9b79236ab8c45889bee7d47132487` |
| `web/vite.alpha.config.mjs` | `4d80b90e7cae13cd6540f3f9de2e0b75df8f3d64ec77a97e03af4d98f3667680` |
| `web/src/teaching_alpha/TeachingAlpha.tsx` | `352e7b431dedc9f8dada4aa34de8bf2a0b36bb818d321960a3f584fcd59875b6` |
| `web/src/teaching_alpha/alpha.css` | `68c4628561c16b205845ff78bbe39a285fc3673dde32d8c2627d0ce9ac2a1e12` |
| `web/src/teaching_alpha/api.ts` | `72c31079044d6e14300d250e4b31820b9d19bf5343457cf3004a7c8ad3b5ab31` |
| `web/src/teaching_alpha/main.tsx` | `0970bdbf24e20698ea940386a88efc3ffc967dc5a1a43af26394e4e7b3ecc531` |
| `web/src/teaching_alpha/messages.ts` | `fe44df36c67e4a105d9b1ada923d186031f3280f9f94ca903f6e8697d060a136` |
| `tools/run_teaching_alpha.py` | `a83503a8427b9e4df2970530443b43f8168ea44341512e250ebcf834b41c6df0` |
| `tools/browser/alpha-smoke.mjs` | `7f7f412e7cdfd12292d284b05fbb638f0cb812828bc77bd3d70cfd63f7277f5b` |
| `web/alpha-dist/assets/index-27QZX7kf.js` | `16f4285dd67df87c038c988a3b39bb5621ecbc296c7d0c3f76bf339cf236b49b` |
| `web/alpha-dist/assets/index-qi2kEo7i.css` | `475178e57164ff99fca943314875327964d29fcc20e5c5dbf64239494a6dc92e` |

The result establishes authored loopback behavior. Real learners, accounts, production privacy, learning outcomes, native worker/scanner qualification, persistent progress and F3/F4 acceptance remain outside the review.
