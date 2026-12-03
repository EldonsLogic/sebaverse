# U44 — Bounded implementation preparation for database pre-use hold remediation (no execution)

3 December 2026, current project chat. Founder instructed:

> Proceed with bounded implementation preparation for the proposed database remediation on a separate branch. Record this authorization, maintain handover logs, and use parallel implementation/testing agents with independent review.
>
> Do not execute the new RUN layer or activate candidate CI yet.
>
> Before execution approval, resolve these points in the actual implementation:
>
> 1. Bootstrap safety: the proposed apk command executes inside the currently blocked parent image. Explain how that complies with pre-use policy. Do not silently treat build-time execution as exempt.
> 2. Package provenance: bind the exact package artifacts, signatures, hashes and dependency closure. Verify package scripts/triggers and every changed file; do not assume five requested packages mean only five packages change.
> 3. Network restrictions: implement the claimed repository-only build access. Docker’s default build network does not enforce that restriction.
> 4. Policy preservation: keep standard scope unchanged. Do not retire AUTH-007 before fresh evidence establishes it is unused. Preserve AUTH-022’s existing scope and expiry semantics without renewing or extending them.
> 5. Review bindings: enumerate exactly which bindings must change and why. Do not re-date or rebind existing reviews during preparation.
>
> Implement the recipe, inspection-contract changes and meaningful negative tests without running the candidate image. Run permitted portable/foundation checks, obtain independent review, and commit/push the preparation.
>
> Finish with one concrete execution request identifying the exact reviewed commit, bootstrap privileges, network access, affected bindings, build/scan sequence and rollback. If the existing pre-use policy prevents the proposed bootstrap, state that explicitly and present a bounded alternative; do not weaken the gate.
>
> Preserve consumed experiment refs, held PRs and original evidence. No production deployment, real data, paid services or automatic retries.

Recorded as `AUTH-028` (bounded preparation only; no candidate build execution, no CI activation, no review re-dating/rebinding, no gate weakening, no held-PR merges).
