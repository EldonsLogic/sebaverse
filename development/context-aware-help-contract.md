# Context-aware local help

Authority: founder requested continued work on the tutoring prototype toward a functional MVP on 17 December. This extends the bounded local synthetic prototype; no provider activation/spending, accounts, persistence, uploads, real users, deployment, merge or phase pass is included. Requirements: R068 quality-first help routing and R069 deterministic context use; existing access, source and assistance rules remain.

Threat and budget: a generic question form hides hint exhaustion and misrepresents what help is available. One backend/frontend/test/review unit; authored lesson content, grading and model-evaluation artifacts stay unchanged.

Every teaching view carries server-derived help metadata. Explanation mode offers two original, version-matched question suggestions; choosing one fills the labelled input and focuses it, with no dispatch until the user submits. During a guided item the panel describes question help and the shared hint limit. Remaining count comes from the current server state. Exhausted/unavailable states explain the boundary and disable further form submissions; answering and existing reply/source access remain available.

Metadata must expose neither answer keys nor unrevealed hint text. Suggestions appear only in explanation views and must yield supported source-grounded scripted replies. Feedback, later independent items and summaries expose no question suggestions. Existing scope/source checks run before rendering metadata. API remains authoritative if a client bypasses disabled controls.

Acceptance: actual stage/permission/budget tests; strict client metadata validation; suggestion selection is keyboard accessible and does not auto-send; exact shared quota reflected after Ask/Hint; stale/replayed requests preserve prior guarantees; original lessons complete; browser checks at360/390/768/1440 and inspected mobile/desktop screenshots; build/typecheck and appropriate backend checks. New copy uses messages.ts, layout uses existing tokens. No new dependencies or design system.

Independent AI review remains demonstration review, not educator/native-speaker approval. This is a clearer existing help flow, not a claim to general AI tutoring or educational efficacy.
