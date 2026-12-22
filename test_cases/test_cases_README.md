# Test Cases — `match_pairs.csv`

> **Note: these examples are anonymized.** The pairs were chosen from real
> records, but every name, email, phone number, address, zip code, employer
> domain, and record ID shown here and in `match_pairs.csv` is a placeholder.
> The same placeholder always refers to the same person across the repo's
> docs. The scenarios, labels, and results are unchanged. Because the IDs are
> placeholders, they will not join to the standardized Parquet files or to
> AWS ER output; scoring a run needs a private copy with the original IDs.

## How these pairs were chosen

All 11 pairs are real record pairs found in the actual standardized data
(`data/processed/*_standardized.parquet`), not synthetic examples. They were
found by three targeted queries against the standardized output:

1. **Exact `email_norm` join** across Salesforce/Vivenu/Qualtrics → the "easy"
   rule-based matches (4 pairs) plus one nickname-variant case (Alex / Alexander).
2. **Exact `phone_norm` + same `full_name_norm`, different email** → the
   "hard" cases that mirror the boss's scenario (same fan, different email),
   caught here because phone or mailing address corroborates the name match
   (Fan Foxtrot, Fan Golf). Fan Hotel is a third "hard" case with different
   evidence: the same name plus a near-identical email (same username, domain
   differing by one typo), with no phone or address match.
3. **Same `full_name_norm`, no phone/address corroboration available** →
   the clearest **false-positive traps**: names that repeat across genuinely
   different people (Jane Doe — different phone/address; "Jk Mklkkl" — a
   keyboard-mash placeholder value that happens to repeat 4x in Vivenu with 4
   unrelated emails).

**A case we deliberately removed from this set**: this same query (#3) also
turned up a "John Doe" pair across Salesforce and Vivenu — same full
name, completely different emails, no phone/address on either side, and no
shared `deterministic_id`/birthdate either. It was initially labeled `match`
on the assumption that a shared full name implied the same person. On review,
that assumption isn't defensible: "John Doe" is a common name in this
population, there's a real non-match case in this same set (Jane Doe)
proving two different people can share a full name with zero other overlap,
and unlike every other `match` label here, there was no independent
corroborating evidence for this pair — just the name string. Rather than
score a matcher against a label we couldn't actually justify, this pair was
removed rather than relabeled `non_match` (we don't have evidence it's
*not* the same person either — the honest answer is "unknown," which isn't
a fair test case for scoring precision/recall). **Every remaining `match`
label in this set rests on real corroborating evidence** (exact email; or,
alongside the name, a matching phone/address or a near-identical email with
the same username and a one-typo domain) — that's the labeling standard
going forward.

One pair is labeled `review` rather than `match`/`non_match`: "Pat Sample" /
"Lee Sample" share an email but have different first names — most likely a
shared household email. Whether that should merge into one golden profile or
stay as two is a business-policy call (household vs. individual identity),
not something the ML model can decide on its own — flag it for a human rather
than scoring it as right or wrong.

## Column definitions

| column | meaning |
|---|---|
| `source_a` / `id_a`, `source_b` / `id_b` | the two records being compared, referencing `source_id` in the standardized Parquet files |
| `label` | `match`, `non_match`, or `review` (ambiguous, needs a policy decision) |
| `reason` | why this pair was selected and what corroborating evidence (if any) supports the label |

## How to use this against AWS Entity Resolution tomorrow

1. Run AWS ER over the loaded S3/Glue data and get back its matched-cluster
   (Golden ID) output.
2. For every `match` pair here: confirm both source records ended up under
   the **same** Golden ID. If not, that's a false negative — note it and
   check whether the matching rules/ML need adjustment (e.g. does the
   probabilistic workflow actually use phone as a matching attribute?).
3. For every `non_match` pair: confirm the two records ended up under
   **different** Golden IDs. If they were merged, that's a false positive —
   the single strongest signal here (a shared literal name with no other
   corroborating attribute) is exactly the kind of case that indicates the
   confidence threshold needs tightening.
4. Precision = (labeled matches correctly merged) / (labeled matches
   correctly merged + labeled non-matches incorrectly merged). Recall =
   (labeled matches correctly merged) / (all labeled matches). This 11-pair
   set is a smoke test, not a statistically sized sample — see
   `docs/evaluation_plan.md` for how to scale this up with a proper random
   sample once AWS ER is running.
5. Leave the `review` pair out of the precision/recall math — it doesn't
   have a ground-truth label, it's flagged for manual policy decision.

## Known data-quality finding surfaced while building this set

Vivenu has at least one literal placeholder name, "Jk Mklkkl", that appears
across 4 unrelated customer records. This is very likely leftover test/dummy
data in the source system rather than a real fan name. It's kept in the
cleaned data (not dropped) since dropping is a data-modeling decision better
made once entity resolution results are visible, but it's worth flagging to
the Vivenu data owner.
