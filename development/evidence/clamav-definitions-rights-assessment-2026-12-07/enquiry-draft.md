# Draft enquiry on official ClamAV database licensing (AUTH-054). Not sent.

**Status: HELD by founder (AUTH-055, 7 December 2026). Not sent.** Do not subscribe or send without a new decision. No message, subscription or post has been made. This enquiry addresses only
the definitions-rights rows (assessment `README.md` §7 rows 5–6, §10 Q1–Q2). Every other open row of the scanner checklist is
unchanged, and no qualification is implied.

## Proposed recipient
- **To:** `clamav-users@lists.clamav.net`, the "ClamAV users ML".
- **Source (browser-read 2026-12-07, not hashed):**
  - `https://www.clamav.net/contact`, "Mailing Lists": "For general inquiries or technical support, subscribe to the
    mailing list(s) most relevant to your question … For user support - clamav users", linking
    `https://lists.clamav.net/mailman/listinfo/clamav-users`.
  - The listinfo page gives the posting address as `clamav-users@lists.clamav.net`.
  - The documentation FAQs point to the same list for questions the FAQ does not answer (`src/faq/faq.md` l.3, docs commit
    `cf1523c0`).
- **Why this one.** The official contact page and documentation publish **no** licensing, legal or commercial contact.
  - The other channels they list don't fit a licensing question:
    - malware, false-positive and signature report forms;
    - the GitHub bug tracker;
    - Discord;
    - the announce, devel, community-sigs and virusdb lists;
    - `clamav-site@cisco.com`, which is for "trouble with clamav.net" only.
  - `clamav-users` is the documented route for general enquiries.
- **Constraints the founder should know before approving:**
  - The list is **public and archived** (`https://lists.clamav.net/pipermail/clamav-users/`). The draft therefore
    contains nothing confidential, and naming the company is optional.
  - Posting needs a subscription: an email confirmation, then moderator approval. That is account and subscription
    creation, which the founder does.
  - The list rules ask for plain-text mail, no HTML, and an archive search first.
  - A reply may come from community members rather than the ClamAV/Talos team. Only a reply that identifies itself as
    from the ClamAV team at Cisco Talos, or links to published terms, counts as vendor evidence.
- **Not chosen:** a private address guessed from list or owner metadata (for example `clamav-users-owner@…`). It is not
  published for this purpose.

## Draft (plain text)

Subject: Licence and terms for official ClamAV databases (main, daily, bytecode) in internal commercial SaaS scanning

Hello ClamAV team,

We are evaluating ClamAV for a commercial educational SaaS product and would like authoritative guidance on the terms
for the official signature databases before we use them.

Intended use:
- clamscan runs as a separate process in its own container. Our application does not link against libclamav.
- Official main, daily and bytecode databases would be used internally, only to scan files uploaded to our service.
- Databases would be obtained only with FreshClam (or cvdupdate for a private mirror). They would not be redistributed
  publicly: not in Git repositories, container images, CI artifacts or caches.

Questions:
1. Which licence and terms cover the official main, daily and bytecode databases? What does the COPYING file inside
   the CVD/CLD containers contain, and is it the authoritative statement?
2. Do those terms permit the internal commercial SaaS use described above?
3. Do any attribution, notice, source-availability or other obligations apply to this use?
4. What is the supported way to keep databases updated from cloud-hosted infrastructure (FreshClam directly, or a
   private cvdupdate mirror), and what rate limits or request patterns should we follow to avoid being blocked?
5. Are there restrictions on keeping copies in internal storage and backups, or on access to them by our
   infrastructure providers (cloud hosting, CI runners)?

Could you please link to the authoritative published terms where they exist? If any part of your answer is an informal
interpretation rather than published terms, please say so, so that we can tell the two apart.

Thank you,
[Name]
[Role, organisation (optional)]

## After a reply (for the record, not part of the message)
- Record the reply verbatim with its date and sender, label each statement as published terms ([D], with link) or
  informal interpretation ([I]), and update assessment §3–§5 and §10 by a correction note.
- A reply does not settle the other open checklist rows (embedded inventory, isolation proof, resource envelope, vendor
  EICAR, negatives, measurements, restart durability, key custody, R040) and does not authorize any download or run.
