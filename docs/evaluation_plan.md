# Evaluation Plan — "How do you know the ML model / Entity Resolution did a good job?"

This is the direct answer to that question, written to be usable both as our
internal validation checklist (Phase 5) and as a one-page explanation for a
non-technical stakeholder.

There is no single number that answers this. AWS Entity Resolution can make
two different kinds of mistakes — merging two different fans together
(false positive) and failing to merge the same fan's records (false
negative) — and they trade off against each other as the confidence
threshold moves. "Did a good job" means: we measured both, we know where the
threshold sits on that tradeoff, and we can justify why.

## 1. Labeled-pair precision/recall (the primary quantitative answer)

`test_cases/match_pairs.csv` has 11 scored pairs (`match`/`non_match`) plus 1
`review` pair, hand-picked from the real cleaned data — not synthetic. After
AWS ER runs:

- **Recall** = (labeled matches that ended up under the same Golden ID) / (all labeled matches)
- **Precision** = (labeled matches correctly merged) / (labeled matches correctly merged + labeled non-matches incorrectly merged)

This 12-pair set is a smoke test, sized to sanity-check the pipeline today —
not a statistically powered sample. Before treating precision/recall numbers
as reportable, expand it: randomly sample ~100-200 additional pairs stratified
across "exact email match," "same name only," "same phone only," and
"common name, no other overlap" buckets, and label them the same way.

## 2. Manual spot-check sampling

Pull a random sample of ~30-50 ML-matched clusters (not the easy rule-based
email matches — specifically ones the *probabilistic* matcher created) and
manually read through the source records. This is how you catch false
positives the labeled-pair set wasn't built to find, since it was targeted at
known interesting cases rather than a random slice of what AWS ER actually
produced.

## 3. Orphan / singleton rate

What fraction of source records ended up in a cluster of size 1 (matched to
nothing)? A high orphan rate is a signal of false negatives — specifically,
it's where the "same fan, different email" cases we can't see without ML
would show up if the ML layer isn't catching them. Cross-reference orphaned
records against the `match_pairs.csv` "hard" cases (Fan Foxtrot, Fan Golf,
Fan Hotel) — if any of those didn't merge, that's a concrete,
diagnosable recall failure, not just an abstract number.

## 4. Cluster size distribution

Plot a histogram of golden-profile cluster sizes (how many source records
merged into each Golden ID). A small number of clusters that are
implausibly large — say, one Golden ID absorbing dozens of source
records — is a red flag for over-merging, often caused by a low-quality
shared attribute acting as an accidental join key (a household email, a
default/placeholder value like Vivenu's "Jk Mklkkl", or a shared
organizational address).

## 5. Confidence threshold sensitivity

Re-run matching at a few different confidence thresholds (e.g. the AWS ER
default, and one step more/less conservative each direction) and recompute
precision/recall from #1 at each. Show the tradeoff curve. This is what
justifies *why* we picked the threshold we did, rather than just asserting
it "seemed fine" — and it directly uses the labeled test cases to make the
choice defensible.

## 6. Business-metric framing (for the non-technical stakeholder)

Translate the above into: "we started with N raw records across 3 systems
and ended with M golden fan profiles" (today's counts: 2,277 Salesforce +
1,666 Vivenu + 723 Qualtrics survey submissions in scope for matching). Frame the
dedup rate, and pair it with one or two concrete before/after examples from
`match_pairs.csv` — e.g. "Fan Foxtrot was showing up as two separate
contacts because of two different email addresses; after entity resolution
they're one fan profile" is a much more convincing answer to "did it work?"
than a precision number alone.

## What "good" looks like before going live

- Recall on the labeled match pairs should be 100% on the "easy" rule-based
  cases (exact email) — if those miss, something is wrong with the S3/Glue
  load or schema mapping, not the ML.
- The "hard" cases (same name, different email, corroborated by phone/address
  or a near-identical email)
  are the real test of the ML layer — track these separately from the easy
  ones so a good aggregate score doesn't hide a weak ML layer.
- Zero of the labeled non-match pairs should merge. Any merge here is a
  concrete, explainable false positive to investigate before trusting the
  threshold.
- The `review` pair (shared household email) should be surfaced for a human
  decision, not silently merged or silently ignored by whatever threshold is
  chosen.
