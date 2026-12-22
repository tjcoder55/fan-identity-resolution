# Entity Resolution Proof of Concept — Progress Notes

> **Note: the examples in this document are anonymized.** Every person's name,
> email, phone number, zip code, and record ID, plus the S3 bucket name, is a
> placeholder. The same placeholder always refers to the same person across
> the repo's docs. All counts, scores, and results are the original ones.

Status update for the DAPER golden-record project. This document walks through
every step taken so far, in order, with enough detail that the same steps
could be reproduced, plus the problems hit along the way, what to watch for,
and why specific decisions (especially around test cases) were made the way
they were.

## 1. Overview

The goal of this proof of concept is to build a **golden record table for
DAPER**: one unified profile per fan/donor, resolved across the systems that
currently hold separate, disconnected records for the same person. The same
individual can show up in multiple systems under different emails, so simple
exact-match joins aren't enough — this POC is testing whether AWS Entity
Resolution can reliably find those matches, including the harder case of the
same person appearing with a completely different email in each system.

This document covers everything from raw data through two completed Entity
Resolution matching runs and their evaluation. It does not yet cover golden
record construction (merging matched duplicates into one authoritative
profile) — that's the next phase, described at the end.

## 2. Data sources

Three raw exports were used for this POC:

| Source | Raw rows | What it is |
|---|---|---|
| Salesforce | 2,500 | CRM contact records |
| Vivenu | 1,669 | Ticketing/customer records |
| Qualtrics | 1,000 | Survey question responses (response-level, not person-level — see below) |

## 3. Step 1: Cleaning

Each source was cleaned independently before anything was combined. Full
row-by-row accounting is in `docs/cleaning_log.md`; the methods and findings
worth calling out here:

**Method, applied to all three sources:**
- Loaded every column as text (`str`), never letting pandas auto-infer
  numeric types — this matters because IDs, phone numbers, and postal codes
  get silently corrupted (leading zeros dropped, scientific notation, etc.)
  if treated as numbers.
- Standardized what counts as "missing": empty strings, literal text like
  `"nan"`/`"none"`/`"null"`/`"n/a"`, and asterisk-only placeholder strings
  (`"*"`, `"**"`) were all treated as real nulls, not just true blanks.
- Dropped exact full-row duplicates (found: zero across all three sources).
- Dropped rows with no usable identity signal at all (no email, phone, or
  name).
- Routed organizational (non-person) records to their own files instead of
  deleting them or leaving them mixed into fan data — 223 from Salesforce
  (Scout troops, businesses), 3 from Vivenu (ticket-office accounts).
- **Deliberately did not deduplicate across records** by email/phone at this
  stage. Cleaning's job was to make records comparable; deciding who's the
  same person was left entirely to Entity Resolution.

**Problems found and fixed, per source:**

- **Vivenu — asterisk placeholders.** The `location` field's parsed
  street/city/state/postal values used `"*"` or `"**"` as a redacted/unknown
  placeholder in a meaningful share of rows (70/1,666 for `address_street`
  alone), not a blank string. If this had been missed, those placeholder
  strings would have been treated as real address data and could have caused
  false-positive address matches. Fixed by extending the null-detection logic
  to catch asterisk-only strings.
- **Vivenu — junk placeholder name.** The literal name `"Jk Mklkkl"` appears
  4 times across 4 unrelated customer records with 4 different emails —
  almost certainly leftover test/dummy data in the source system. Kept in
  the data rather than deleted (removing junk-looking-but-not-provably-junk
  records is a call better made with visibility into how Entity Resolution
  handles it), and used later as a deliberate non-match test case.
- **Qualtrics — mislabeled columns.** Despite the column names, the
  `sr_recipient_first_name` field actually holds the respondent's **full
  name**, while `sr_recipient_lastname` holds a **survey distribution
  segment/season label** (e.g. "Loyalty Alumni Season") — not a surname at
  all. Confirmed by checking the most frequent values in that column, which
  are unmistakably ticket/season segment names. Renamed on read so nothing
  downstream gets misled by the source's own column names. **Worth raising
  with whoever owns the Qualtrics export mapping** — this looks like a
  field-mapping bug upstream, not a one-off.
- **Qualtrics — response-vs-row granularity.** This source is one row per
  survey *question*, not one row per *person* — `response_id` identifies a
  submission, and the same respondent's email/name repeats identically
  across every question-row of that submission. This was caught late: an
  early version of the pipeline left this un-deduped, and it surfaced as 20
  duplicate `global_record_id` values when preparing data for AWS (see
  Step 2). Fixed by collapsing to one row per submission
  (`drop_duplicates(subset=["response_id"])`) at the cleaning stage — 743 →
  723 rows. **Watch for this if a new response-level export source is added
  later** — check whether the natural "ID" column identifies a row or a
  submission before assuming it's unique per record.
- **Qualtrics — unrecoverable rows.** 257 of 1,000 rows (25.7%) had no email
  and no name at all — real survey responses with no identifiable person
  attached. Dropped; no reliable fallback identifier existed (IP address was
  considered and ruled out — not stable or comparable across sources).

**Normalization** (applied uniformly after cleaning, in
`scripts/common/cleaning_utils.py`):
- Email: lowercased, validated against a basic format check; invalid values
  become null rather than kept as-is.
- Phone: converted to `+1XXXXXXXXXX` format, but *only* if it cleanly fits a
  10- or 11-digit US pattern — anything ambiguous is left null rather than
  guessed at, since a wrong area-code assumption is worse than a missing
  phone.
- Name: whitespace collapsed, title-cased (respecting hyphens/apostrophes).
  **No nickname resolution or fuzzy correction** — "Alex" stays "Alex," it
  doesn't become "Alexander." This matters later: name-based matching has to
  rely on Entity Resolution's own fuzzy logic, not on anything cleaning did.

## 4. Step 2: Normalization (canonical schema)

All three cleaned sources were mapped onto one shared canonical schema (18
fields — email, phone, name, address, birthdate, etc.), documented in
`docs/canonical_schema.md`, so Entity Resolution could compare records from
different systems on equal footing.

**Problem found while integrating with AWS**: AWS Entity Resolution requires
exactly one field per schema mapping to be marked `UNIQUE_ID`, and it must be
unique across *every* record from *every* source combined — not just unique
within one source. The canonical schema didn't have this originally (`source_id`
was only unique within its own source). Added a new `global_record_id` field,
computed as `{source_system}_{source_id}` (e.g.
`salesforce_003EXAMPLE00000001`). **Worth flagging for any future schema
work**: this kind of cross-source unique key needs to be part of the design
from the start if AWS Entity Resolution is the intended destination, not
bolted on afterward.

**Data completeness gap identified**: Vivenu is missing phone on 932/1,666
records (55.9%) and address on roughly half. Both email and name are close to
100% complete for Vivenu. This turns out to matter a lot for matching
quality — see Step 8.

Final standardized record counts: **2,277 Salesforce + 1,666 Vivenu + 723
Qualtrics = 4,666 total records** fed into matching.

## 5. Step 3: AWS infrastructure

The pipeline follows: **S3 → Glue Crawler → Glue Data Catalog → Entity
Resolution → S3**, built under a personal subfolder (`toby/`) inside the
shared bucket `your-s3-bucket-name`, per team convention (an
existing setup in the same bucket confirmed the pattern before building
this one).

**S3 layout:**
```
s3://your-s3-bucket-name/toby/
  raw/
    salesforce/salesforce_standardized.parquet
    vivenu/vivenu_standardized.parquet
    qualtrics/qualtrics_standardized.parquet
  result/            <- Entity Resolution output only
```
Each source got its own subfolder under `raw/` rather than all three files
loose in one folder — this makes the Glue crawler unambiguously create three
separate tables instead of guessing whether same-shaped files should merge
into one. The crawler is never pointed at `result/`, so match output can
never accidentally get re-cataloged as if it were new input data.

**Resources built:**
- Glue database `intern_toby`, crawler `intern_toby_crawler`, 3 cataloged
  tables (one per source, 19 columns each)
- Entity Resolution schema mapping `intern-toby-schema`
- Two Entity Resolution matching workflows (see Steps 6 and 9)

**Naming gotcha to watch for**: Glue resources (database, crawler) must start
with `intern_` — underscore. Entity Resolution resources (schema, workflow)
must start with `intern-` — hyphen. Getting this backwards results in an
`AccessDenied` error, not a helpful validation message, so it's easy to lose
time here if the two conventions get mixed up.

**Access-scoping surprise**: none of these AWS resources are browsable via
the Console's search bar or the general resource-list views — an intern IAM
role has permission to access specific named resources, not to list
everything in the account (e.g. no `s3:ListAllMyBuckets`). Direct links by
exact resource name work; searching does not. Worth knowing before assuming
something's missing when it's actually just not listed.

## 6. Step 4: Entity Resolution matching configuration

AWS Entity Resolution requires picking exactly one `resolutionType` per
matching workflow — it's not possible to layer rule-based and ML matching
together within a single workflow. The three choices are `RULE_MATCHING`
(explicit rules you write), `ML_MATCHING` (AWS's trained matching model), and
`PROVIDER` (third-party identity providers — not used here). The original
intent going in was to combine deterministic rules (email, phone) with ML
inference for everything else — in practice, that combination isn't
something you configure directly; `ML_MATCHING` on its own already behaves
like a blend of exact and fuzzy comparison across every attribute you map,
which is what the results in Step 8 actually show.

**Schema mapping** (`intern-toby-schema`) fields and match keys:
- `global_record_id` → `UNIQUE_ID`
- `email_norm`, `email_secondary_norm` → `EMAIL_ADDRESS`, `matchKey=email`
- `phone_norm`, `phone_secondary_norm` → `PHONE_NUMBER`, `matchKey=phone`
- `first_name_norm` → `NAME_FIRST`, `last_name_norm` → `NAME_LAST`, both
  grouped under `groupName=NAME`, `matchKey=name`
- `address_street/city/state/postal/country` → the corresponding `ADDRESS_*`
  types, grouped under `groupName=ADDRESS`, `matchKey=address`
- `birthdate` → `DATE`
- Everything else (`source_system`, `source_id`, `full_name_norm`,
  `deterministic_id`, `created_at`, `raw_source_ref`) → `STRING`, carried
  through as informational output but not used for matching

`ML_MATCHING` was run first, since that's the strategy capable of catching
the "same fan, different email" scenario that motivated this whole project —
a pure rule-based pass would only catch exact-field matches by design.

## 7. Test cases — what, why, and where they came from

**Where they came from**: all 11 test pairs in `test_cases/match_pairs.csv`
were hand-picked by inspecting the actual standardized output for real
examples of each scenario worth testing — none are synthetic or made up.
This matters because it means the test set reflects the data-quality
conditions that actually exist in this data (a real typo'd email domain, a
real junk placeholder name, a real common-name collision) rather than
hypothetical edge cases that might not occur in practice.

**Why built this way**: a matcher can look accurate on easy cases (exact
email matches) while still failing on the harder ones, or worse, creating
false positives that look fine until someone checks. The test set was
deliberately built to cover a spread of difficulty, not just the easy cases:

- **4 easy exact-email matches** across Salesforce/Vivenu — baseline sanity
  check that the pipeline works at all.
- **1 exact-email match with a name variant** (nickname "Alex" vs. full
  "Alexander") — checks that name normalization differences don't break an
  otherwise-solid match.
- **3 "same fan, different email" cases with corroborating evidence** —
  two have a matching phone and/or address despite different emails; the
  third (Fan Hotel) has the same name and a near-identical email (same
  username, one-typo domain), with no phone or address match. This is the
  specific scenario that motivated using Entity Resolution in the first
  place, so it needed direct test coverage, not just an assumption it would
  work.
- **2 deliberate false-positive traps** — the Vivenu junk name repeating
  across unrelated people, and a genuine common-name collision ("Jane
  Doe") with zero other overlap. These exist specifically to catch a
  matcher that's too eager to merge on name alone.
- **1 ambiguous "review" case** — a shared email between two different first
  names ("Pat Sample" / "Lee Sample"), likely a shared household email.
  Not scored as pass/fail since the correct answer depends on a business
  policy decision (merge at household level or not), not a pure matching
  call — included so that decision doesn't get made silently by whatever the
  algorithm happens to do.

**A case we removed from the set**: an earlier version of this test set
included a 12th pair — "John Doe," same full name across Salesforce and
Vivenu, no phone/address/birthdate/ID overlap on either side — labeled
`match` on the assumption that a shared full name meant the same person.
That assumption doesn't hold up: "John Doe" is a common name in this
population, the Jane Doe non-match case in this same set proves two
different people can share a full name with zero other overlap, and unlike
every other `match` label here, there was no independent evidence for this
pair beyond the name string. Scoring a matcher against an unverified label
isn't a fair test, so this pair was removed rather than kept or relabeled —
see `test_cases/test_cases_README.md` for the full reasoning. **Every
remaining `match` label in this set rests on real corroborating evidence.**

## 8. Results: ML matching

Workflow `intern-toby-workflow`, `resolutionType=ML_MATCHING`. Job succeeded:
**4,666 records in → 4,596 identities out.**

- **65 merge groups total**: 15 cross-source (same fan found in 2+ systems),
  50 same-source (duplicate records within a single system — mostly
  Salesforce/Vivenu having their own internal duplicate-contact issues,
  independent of the cross-system question).
- **135 individual records** were consolidated into those 65 groups.

**Scored against the 10 test cases: 10/10 correct.**

For context, even though it's no longer part of the scored set (see Section
7), it's worth noting what happened to the removed John Doe pair: it did
not merge under `ML_MATCHING`, and received **no confidence score at all** in
the output, meaning it was never treated as a serious match candidate —
consistent with there genuinely being no corroborating evidence to work with
beyond the shared name.

**Two real examples of the ML layer catching things a pure rules pass would
miss:**
- **Fan India** (Vivenu ↔ Salesforce): completely different emails
  (`fanindia123@example.com` vs. `findia01@example.edu`), but the **same
  phone number** — correctly merged.
- **Fan Juliett** (Qualtrics ↔ Vivenu): different email domains but the
  **same username** (`fjuliett@example.edu` vs. `fjuliett@example.com`), no
  phone on either side — correctly merged. This wasn't an email-only match;
  it was the matching name *combined with* a fuzzy-similar email that tipped
  it. The same pattern shows up in a third case, Fan Hotel, where a
  matching name plus a near-identical email (same username, one-typo domain)
  was still caught, with no phone or address match.

**Confidence scores**: `ML_MATCHING` has no configurable confidence
threshold — AWS decides internally where the cutoff sits, there's no setting
to tune. However, every merged record does get a `ConfidenceLevel` value in
the output (blank for anything not merged). Across this run, scores on actual
merges ranged from **0.596 to 0.994** (median ~0.90) — notably, the Fan
India/Fan Juliett/Fan Hotel matches above landed at the *lowest*
scores in the whole run (0.596–0.607), consistent with those being read as
weaker evidence than an exact match, but still enough to merge. **This is
useful for next steps**: since the confidence value is right there in the
output, a downstream script could filter/unmatch anything below a chosen
threshold without needing AWS to expose a native setting for it.

## 9. Results: rule-based comparison

To test the original "explicit rules + inference" idea directly rather than
just reasoning about it, a second workflow (`intern-toby-rules-workflow`,
`resolutionType=RULE_MATCHING`) was built and run against the same input,
same schema mapping. Three rules, using `attributeMatchingModel=MANY_TO_MANY`
(a pair merges if it satisfies *any* rule):

1. Exact email match
2. Exact phone match
3. Name **and** address matching together

**Result: 4,666 → 4,573 identities (70 merge groups: 15 cross-source, 55
same-source). Scored 9/10 against the test cases — worse than ML matching's
10/10.**

The one miss: **Fan Hotel** (a case ML caught) — one record had no
phone on file, and the emails differed by a one-character typo.
`RULE_MATCHING` has no fuzzy tolerance at all, so neither the email rule (not
a literal exact match) nor the phone rule (nothing to compare on one side)
could fire.

Separately, digging into why rule-based had *more* raw merges than ML
despite scoring lower surfaced a real false-positive bug, unrelated to the
scored test cases:
- The standalone exact
  phone rule merged **9 completely unrelated Stanford students** — Fan
  Kilo, Fan Lima, Fan Mike, and 6 others — into a single identity,
  purely because they share one phone number (`+15555550103`). The address
  field on these records (`"generaldelivery"`, 00004) makes clear this is a
  shared dorm or front-desk line, not a personal number. Two more groups (7
  people, 6 people) showed the identical pattern on other shared numbers.
  **ML Matching correctly kept all of these people separate**, apparently
  weighing the completely mismatched names against the shared phone.

**Root cause**: the phone rule was configured to fire on phone alone,
without requiring a matching name alongside it — unlike the address rule,
which was already written to require name+address together. This is a
fixable rule-design mistake, not a fundamental limitation of rule-based
matching as an approach. **It has not yet been corrected and re-run** — the
comparison above reflects the current, still-buggy rule configuration.

## 10. Problems encountered and workarounds (recap)

- **CSV parsing bug in the test cases file**: several `reason` fields in
  `match_pairs.csv` contained unquoted commas, silently breaking `pandas`'
  CSV parser. Fixed by quoting every `reason` field.
- **Qualtrics response-vs-row granularity**: covered in Step 3 — caught via
  a `global_record_id` uniqueness check before uploading to AWS, fixed at
  the cleaning stage.
- **`global_record_id` requirement**: covered in Step 4 — discovered only
  once integrating with AWS's schema mapping requirements, not something the
  original canonical schema anticipated.
- **AWS naming convention / IAM scoping gotchas**: covered in Step 5.
- **Rule-based false positive**: covered in Step 9 — found by digging into
  *why* rule-based had more raw merges than ML despite a lower test score,
  rather than accepting the aggregate numbers at face value.

## 11. Current status

| Phase | Status |
|---|---|
| 1. Data Discovery & Profiling | Done |
| 2. Normalization & S3 Staging | Done |
| 3. Entity Resolution Matching | Done — both ML and rule-based workflows run and scored |
| 4. Golden Record Construction | Not started |
| 5. Validation at Scale | Partial — 11 hand-verified test cases only, not yet a statistically sized sample |

## 12. Next steps

- **Fix the rule-based phone rule** (require name corroboration, matching
  the address rule's pattern) and re-run for a fair ML-vs-rules comparison.
- **Build a downstream confidence-filtering script** against the
  `ConfidenceLevel` output column, so matches below a chosen threshold can
  be reviewed or unmatched even though AWS doesn't expose that setting
  natively.
- **Begin Golden Record construction**: once matches are trusted, decide
  survivorship rules — which source's value wins per field when matched
  records disagree.
- **Scale up validation** beyond the current 10 scored hand-picked pairs to a
  larger, more statistically defensible labeled sample, per
  `docs/evaluation_plan.md`.
- **Decide on a matching strategy**: adopt `ML_MATCHING` as primary, keep a
  corrected rule-based pass as a secondary safety net, or some combination —
  informed by the comparison above once the rule-based bug is fixed.
- **Timeline**: no target dates have been set yet for Phase 4 or 5 — still
  to be discussed.
