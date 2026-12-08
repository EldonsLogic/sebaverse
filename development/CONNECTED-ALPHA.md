# Try the connected local teaching alpha

Open http://127.0.0.1:5175/ on the same computer while its server is running. A lesson picker offers two original Arabic lessons (AUTH-056): fractions with the same denominator (one optional hint, choice answers) and "التلج لما يسيح" (science: melting ice; up to two hints, then a new-situation question about a nail rusting in a sealed jar on a scale (AUTH-058), then a typed-number prediction that accepts `50` or `٥٠`, then a reason question; AUTH-057). Each runs: explanation and source, first attempt with optional hints, a fresh unhinted question, targeted feedback and a summary. The summary labels each answer «بتلميح», «من غير تلميح، بعد شرح أو تصحيح لنفس الفكرة» or «موقف جديد بعد الشرح، من غير تلميح» from an in-memory evidence record, never from a mastery score (AUTH-058, [transfer-question-contract.md](transfer-question-contract.md)). Both lessons carry AI-only demonstration reviews; neither has an educator or native-speaker review. Picking another lesson replaces the browser's session. Python owns grading, stage transitions and assistance records. The browser cannot grade or advance when the server fails.

It is a deterministic authored demonstration, with no model calls or curriculum uploads. Synthetic sessions live only in bounded process memory and expire after 30 minutes; `POST /api/alpha/reset` clears them and their answered-items exposure history, while the interface's "start again" and "back to lessons" call `POST /api/alpha/navigate` so the visible screen and server state agree on reload while keeping the session and answered-items set until the next start, explicit reset, or expiry. A browser reload resumes the exact active or navigated screen through its HttpOnly cookie. It is not a real account, persistent learner profile, mastery measure or proof of retention.

From the existing reviewed development environment in the canonical repository:

```sh
make test-alpha
make alpha-build
make alpha-serve
```

`make test-alpha` runs the alpha backend tests (121 at AUTH-056, 248 at AUTH-058) via `backend/.venv/bin/python`. `make alpha-build` defaults to the locally qualified Node 24.22.3 in `work/demo-toolchain/24.22.3/node`, requires installed `web/node_modules`, and writes the dedicated bundle to `web/alpha-dist/` (no binary or build output is committed); on another machine, qualify the same Node pin and pass its absolute path as `ALPHA_NODE`. `make alpha-serve` uses `backend/.venv/bin/python` (Python 3.12), requires `web/alpha-dist/index.html` to exist first, explicitly enables the dedicated local settings, and binds fixed loopback address `127.0.0.1:5175` (exiting with status 2 if the build is missing or port 5175 is busy). It generates a disposable `SEBAVERSE_ALPHA_SECRET` in process environment when unset and refuses default/production startup. Stop only the process you started with Ctrl-C.

To run the browser smoke suite (the original 34 fractions checks plus the AUTH-056 melting and lesson-switching checks, AUTH-057 layout checks and AUTH-058 transfer, support-label and validator checks; 160 at AUTH-058) against an already-running `make alpha-serve` process (in a second terminal from the repository root, using installed `tools/browser/node_modules` Playwright and macOS `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`):

```sh
work/demo-toolchain/24.22.3/node tools/browser/alpha-smoke.mjs
```

The smoke script writes `work/alpha-browser/report.json` and viewport screenshots under `work/alpha-browser/` without starting or stopping the server.

No installation, model spending, public deployment, real learners, saved answers or normal app/demo integration is authorized by these commands. The original frontend-only demonstration remains on its separate port/configuration. Authority: U37/AUTH-023 and AUTH-056 ([content-driven-alpha-contract.md](content-driven-alpha-contract.md)); implementation contract and actual checks are in [connected-alpha-contract.md](connected-alpha-contract.md) and [evidence/connected-alpha-2026-11-29.md](evidence/connected-alpha-2026-11-29.md). Full F3/F4 gates remain open.
