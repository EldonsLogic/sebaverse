# Try the connected local teaching alpha

Open http://127.0.0.1:5175/ on the same computer while its server is running. This is one original Arabic fractions lesson: explanation and source, first attempt with an optional hint, a fresh unhinted question, targeted feedback and a summary. Python owns grading, stage transitions and assistance records. The browser cannot grade or advance when the server fails.

It is a deterministic authored demonstration, with no model calls or curriculum uploads. Synthetic sessions live only in bounded process memory and expire after 30 minutes; restart/reset clears them. A browser reload may resume the same active memory session through its HttpOnly cookie. It is not a real account, persistent learner profile, mastery measure or proof of retention.

From the existing reviewed development environment in the canonical repository:

```sh
make alpha-build
make alpha-serve
```

The build target defaults to the locally qualified Node 24.22.3 in work/demo-toolchain/24.22.3/node; on another machine, qualify the same pin and pass its absolute path as ALPHA_NODE. No binary or build output is committed. The serve target uses the project Python 3.12 environment, explicitly enables the dedicated local settings and binds only 127.0.0.1:5175. It generates a disposable secret in process environment. It refuses default/production startup. Stop only the process you started with Ctrl-C.

No installation, model spending, public deployment, real learners, saved answers or normal app/demo integration is authorized by these commands. The original frontend-only demonstration remains on its separate port/configuration. Authority: U37/AUTH-023; implementation contract and actual checks are in connected-alpha-contract.md and evidence/connected-alpha-2026-11-29.md. Full F3/F4 gates remain open.
