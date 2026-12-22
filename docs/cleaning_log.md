# Cleaning Log

Blueprint for the production pipeline: every transformation applied, every
row dropped and why, every value treated as null. Regenerate the counts below
by running `python scripts/run_all.py` — they should match exactly.

## Salesforce Contacts (`scripts/clean_salesforce.py`)

| step | count |
|---|---|
| rows in | 2,500 |
| exact full-row duplicates dropped | 0 |
| rows with no email/phone/first/last name dropped | 0 |
| routed to `salesforce_organizations.csv` | 223 |
| rows written to `salesforce_people.csv` | 2,277 |

Transformations:
1. Loaded all columns as `str` (no type inference) to avoid pandas mangling
   IDs/phone numbers as numbers.
2. Kept only identity/matching-relevant columns (see `KEEP_COLUMNS` in the
   script) — dropped the Conversica/Ava marketing-automation columns
   (conversation status, cadence, discovered emails, etc.), which describe
   outreach activity, not the person's identity, and are irrelevant to
   entity resolution.
3. Applied `blank_to_null` to every kept column — collapses empty strings and
   literal `"nan"`/`"none"`/`"null"` text to a real null. (Salesforce itself
   had none of these literal-null strings; this is a defensive, reusable
   step, not something this source specifically needed.)
4. Dropped exact full-row duplicates (0 found).
5. Dropped rows with no usable matching key at all — no email AND no phone
   AND no first/last name. **Finding: 0 rows hit this in Salesforce** — every
   row has at least one identity-relevant field. Kept as a safety net for
   future loads, not because it filtered anything today.
6. **Flagged organizational contacts** (223 rows): first name blank AND last
   name contains a marker like "pack ", "troop ", "company", "association",
   "club", "office", "team" (Boy/Girl Scout troops, businesses, etc., that
   were entered as CRM contacts). Routed to a separate file so they don't
   pollute person-level entity resolution; not deleted.
7. Did **not** deduplicate across rows by email/phone — cross-record
   deduplication is Entity Resolution's job (tomorrow), not cleaning's job.
8. Kept secondary matching fields rather than dropping them:
   `secondary_email_c` (1,171/2,500 populated), `home_phone` / `other_phone`
   / `cell_phone_c` (up to 704/2,500 populated), and `su_id_c` (Stanford ID —
   only 16/2,500 populated, but a strong deterministic key when present).

## Vivenu Customers (`scripts/clean_vivenu.py`)

| step | count |
|---|---|
| rows in | 1,669 |
| exact full-row duplicates dropped | 0 |
| rows with no email/phone/first/last name dropped | 0 |
| routed to `vivenu_organizations.csv` | 3 |
| rows written to `vivenu_people.csv` | 1,666 |

Transformations:
1. Loaded all columns as `str`.
2. **Data quality finding — asterisk placeholders**: `location`'s parsed
   street/city/state/postal fields use `"*"` or `"**"` as a redacted/unknown
   placeholder in a meaningful fraction of rows (e.g. 70/1,666 for
   `address_street`, plus another 123 truly empty) — not a blank string.
   `blank_to_null` (in `scripts/common/cleaning_utils.py`) now treats any
   string made entirely of asterisks as null, in addition to empty strings
   and literal `"nan"`/`"none"`/`"null"` text.
3. Parsed the `location` and `extrafields` JSON-string columns into
   structured `address_street/city/state/postal/country` and `paciolan_id`.
   `paciolan_id` is a strong deterministic cross-system key when present and
   is carried through as a supplementary matching attribute.
4. Dropped exact full-row duplicates (0 found).
5. Dropped rows with no usable matching key (0 found — Vivenu has 100% email
   coverage).
6. **Flagged organizational contacts** (3 rows): `name` contains a marker
   like "ticket office", "athletics", "company", "association", "club",
   "office", "team" — e.g. "Stanford Athletics Ticket Office",
   "Example Towing Company". Routed to `vivenu_organizations.csv`.
7. **Data quality finding — placeholder name**: the literal name
   `"Jk Mklkkl"` appears 4 times across 4 unrelated customer records with 4
   different emails — almost certainly leftover test/dummy data in the
   source system, not a real repeating fan. Kept in the data (not dropped)
   since removing junk-looking-but-not-provably-junk records is a decision
   better made with visibility into whether Entity Resolution treats them as
   a false-positive cluster; flagged here for the Vivenu data owner.

## Qualtrics Survey Question Responses (`scripts/clean_qualtrics.py`)

| step | count |
|---|---|
| rows in | 1,000 |
| exact full-row duplicates dropped | 0 |
| rows with no email/name dropped | 257 |
| rows remaining before collapse | 743 |
| extra question-rows collapsed (1 row / submission) | 20 |
| rows written to `qualtrics_responses.csv` | 723 |

Transformations:
1. Loaded all columns as `str`. This source is **response-level, not
   person-level** — one row per survey question, so the same respondent
   legitimately appears on many rows (repeated emails here are expected and
   are *not* duplicates to drop).
2. **Major data quality finding**: despite the column names,
   `sr_recipient_first_name` actually holds the respondent's **full name**
   (e.g. "Fan November"), while `sr_recipient_lastname` holds a **survey
   distribution segment/season label** (e.g. "Loyalty Alumni Season",
   "Football vs. Cal Poly") — not a surname at all. Confirmed by checking
   `sr_recipient_lastname`'s most frequent values, which are unmistakably
   ticket/season segment names, not surnames. Renamed on read to
   `sr_recipient_full_name` / `sr_recipient_segment_label` so no downstream
   code (or person reading the standardized output) is misled by the
   source's column names. **This must be raised with whoever owns the
   Qualtrics export mapping** — it looks like a field-mapping bug upstream of
   this data, not a one-off.
3. Applied `blank_to_null` to email/name/external-reference columns.
4. Dropped exact full-row duplicates (0 found).
5. Dropped rows with no email AND no full name — **257/1,000 rows (25.7%)**.
   Unlike Salesforce/Vivenu, this is a real, meaningful filter here: these
   are survey responses that can't be tied to any identifiable person.
6. Did not deduplicate by email — repeated emails across question rows are
   expected (one row per question per response).
7. **Collapsed to one row per survey submission** (`drop_duplicates(subset=["response_id"])`):
   `response_id` identifies a submission, not a row, and recipient
   email/name repeat identically across every question-row of the same
   submission. Left un-deduped, this would feed near-duplicate rows into
   Entity Resolution for the same person from a single source — noise, not a
   real matching signal. Collapsing here (not downstream) keeps the
   standardized output at "one row per identifiable respondent," consistent
   with Salesforce/Vivenu being one row per contact/customer.

## Fanatics (Merchandise) (`scripts/clean_fanatics.py`)

| step | count |
|---|---|
| rows in (order line items) | 504 |
| exact full-row duplicates dropped | 222 |
| rows with no email/phone/first/last name dropped | 0 |
| routed to `fanatics_organizations.csv` | 0 |
| extra line-items collapsed (1 row / customer) | 3 |
| rows written to `fanatics_people.csv` | 279 |

Transformations:
1. Loaded all columns as `str`. This source is **order-line-item-level, not
   person-level** — one row per item in an order, so the same customer
   (`Client_ID`) repeats across every item in every order they've placed.
2. Kept only identity/matching-relevant columns — dropped all
   product/pricing columns (`ProductID`, `Size`, `UnitPrice`, etc.).
   Restricting to identity columns before deduplication is what produced the
   222 "duplicate" rows dropped in step 3 below — line items that differ
   only in product details collapse to identical rows once product columns
   are gone, which is exactly what we want at this stage.
3. Dropped exact full-row duplicates (222 found — see note above; this
   collapses same-order line items automatically before the explicit
   per-customer collapse in step 6).
4. Dropped rows with no usable matching key (0 found — this source has 0%
   missing email and only 1 missing phone out of 504 raw rows).
5. **Checked for organizational contacts** using the same marker-word check
   as Salesforce/Vivenu (0 found in this export — kept as a safety net for
   future loads).
6. **Collapsed to one row per customer** (`Client_ID`), keeping the row from
   their **most recent order** (sorted by `Order Date` descending before
   deduplicating), not just the first one encountered — their shipping
   address/phone on a more recent order is more likely to still be current.
7. **Data quality finding — misleading column name**: `ShipAddress0` is
   actually the shipping recipient's **name** (e.g. "Fan Oscar"), not a
   street address — the real street line is `ShipAddress1`. Easy to map
   backwards from the column name alone; caught during profiling before any
   code was written against it.

## Eloqua (Email Marketing) (`scripts/clean_eloqua.py`)

| step | count |
|---|---|
| rows in | 3,201 |
| exact full-row duplicates dropped | 0 |
| rows with no email/phone/first/last name dropped | 0 |
| routed to `eloqua_organizations.csv` | 3 |
| rows written to `eloqua_people.csv` | 3,198 |

Transformations:
1. Loaded all columns as `str`. One row per contact — no granularity issue
   like Qualtrics/Fanatics.
2. Kept identity-relevant columns plus `SFDC Contact ID` — a genuine
   cross-system key, not a fuzzy signal: when populated (64% of rows), it's
   a direct pointer to a specific Salesforce contact record.
3. **Data quality finding — asterisk placeholders**: same issue as Vivenu.
   Address fields use `"*"` as a placeholder in a meaningful share of rows
   (265/3,201 for city/postal code) — already handled for free by the
   existing `blank_to_null` logic, no new code needed.
4. Dropped exact full-row duplicates (0 found) and no-key rows (0 found —
   email is 100% populated in this export).
5. **Flagged organizational contacts** (3 rows: "Stanford Athletics Ticket
   Office", "TCU Tickets", "DeMarini/Wilson Company"). **Different detection
   logic than Salesforce/Vivenu/Fanatics**: those sources flag a blank first
   name + an org-marker last name. Eloqua's org accounts have the org's name
   split across *both* First Name and Last Name (e.g. "Stanford Athletics" /
   "Ticket Office"), with neither field blank — so this checks both fields
   for org markers instead. Checking the `Company` field would have been
   wrong: it would have wrongly flagged real people who work at a club or
   academy (e.g. a youth soccer club employee) as an organization.
6. 264 rows are missing both First Name and Last Name; 53 of those have a
   `Full Name` field usable as a fallback (mapped in `standardize.py`'s
   `full_name_norm`, not split into first/last — a low-value edge case
   affecting under 2% of rows, not worth the added complexity of a
   Qualtrics-style name-splitting fallback).

## Comcast (WiFi Captive Portal) (`scripts/clean_comcast.py`)

| step | count |
|---|---|
| rows in | 504 |
| exact full-row duplicates dropped | 0 |
| rows with no registered email dropped | 0 |
| rows written to `comcast_devices.csv` | 504 |

Transformations:
1. Loaded all columns as `str`. This source is **device-level, not
   person-level** — one row per device connection event, identified by
   `MAC Address` (100% unique, no duplicates found). There is **no name
   field in this source at all** — Wi-Fi registration only collects an
   email. `Registered Phone` exists in the schema but is 0% populated in
   this export.
2. Uppercased `MAC Address` for consistent formatting.
3. Dropped exact full-row duplicates (0 found) and rows with no registered
   email (0 found — 100% coverage in this export). `Registered Email` is the
   only person-identifying field this source has, so a row with no email is
   just anonymous network traffic, not a fan record.
4. **Data quality finding — Excel serial dates**: `First Seen`/`Last Seen`
   are Excel serial date numbers (e.g. `"46163.47083"`), not date strings.
   `pd.to_datetime` on these directly would silently return null for every
   row — caught during profiling, fixed in `standardize.py` with explicit
   `unit="D", origin="1899-12-30"` conversion.

## Cross-cutting rules (apply to every source)

- Treat as null: empty string, literal `"nan"`/`"none"`/`"null"`/`"n/a"`/`"na"`
  (case-insensitive), and strings made entirely of asterisks.
- Load everything as `str` first — never let pandas auto-infer numeric types
  for IDs, phone numbers, or postal codes.
- Only drop exact full-row duplicates and rows with zero usable identity
  signal at the cleaning stage. Cross-record/cross-source deduplication is
  Entity Resolution's job, not cleaning's.
- Route organizational (non-person) records to a separate file per source
  instead of deleting or mixing them with person records.
