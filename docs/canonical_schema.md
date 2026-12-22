# Canonical Standardized Schema

Scoped to what Salesforce, Vivenu, Qualtrics, Fanatics, Eloqua, and Comcast
actually contain today. Extend this file (and `scripts/standardize.py`) when
new sources arrive — don't add placeholder fields for sources we don't have
yet.

## Fields

| field | type | meaning | notes |
|---|---|---|---|
| `global_record_id` | string | `{source_system}_{source_id}` | globally unique across all sources combined — required as the `UNIQUE_ID` field for AWS Entity Resolution's schema mapping, since `source_id` alone is only unique within one source |
| `source_system` | string | `salesforce` \| `vivenu` \| `qualtrics` \| `fanatics` \| `eloqua` \| `comcast` | |
| `source_id` | string | original primary key in the source system | Salesforce `id`, Vivenu `_id`, Qualtrics `response_id`, Fanatics `Client_ID`, Eloqua `ContactID`, Comcast `ID` |
| `email_norm` | string | lowercased, trimmed, format-validated primary email | null if missing or malformed |
| `email_secondary_norm` | string | secondary email, same normalization | Salesforce `secondary_email_c` only; null elsewhere |
| `phone_norm` | string | E.164-style `+1XXXXXXXXXX` for 10 or 11-digit (leading 1) US numbers | null if missing or not a recognizable US number — no guessing at malformed numbers |
| `phone_secondary_norm` | string | first non-null of Salesforce `cell_phone_c` / `home_phone` / `other_phone`, same normalization | Salesforce only; null elsewhere |
| `first_name_norm` | string | title-cased, whitespace-collapsed | for Qualtrics, derived by splitting `full_name_norm` on the first space (best-effort only) |
| `last_name_norm` | string | title-cased, whitespace-collapsed | see Qualtrics caveat above |
| `full_name_norm` | string | title-cased, whitespace-collapsed full name | primary name field to trust; for Salesforce, prefers `preferred_name_c` over `name` when present |
| `address_street` / `address_city` / `address_state` / `address_postal` / `address_country` | string | mailing address components | Qualtrics has no address data (all null) |
| `birthdate` | string (date) | | Salesforce only; null elsewhere |
| `deterministic_id` | string | a strong, source-specific person identifier | Salesforce `su_id_c` (Stanford ID), Vivenu `paciolan_id`, Eloqua `SFDC Contact ID`. **Eloqua's is the strongest of these — it's a direct pointer to a specific Salesforce contact record, not just a fuzzy signal, populated on 64% of Eloqua rows.** These are different ID namespaces per source — this field is a supplementary per-source matching signal, not a key that's directly comparable across all sources at once. |
| `created_at` | timestamp (UTC) | record/response creation time | |
| `raw_source_ref` | string | `{interim_filename}#{row_index}` | traceability pointer back to the interim CSV for debugging |
| `device_mac_address` | string | Wi-Fi device MAC address | Comcast only; null elsewhere. Not currently used as an Entity Resolution match key — no other source has comparable device data to match against yet. |

## Source-column mapping

### Salesforce (`salesforce_people.csv` → canonical)
`id`→`source_id`, `email`→`email_norm`, `secondary_email_c`→`email_secondary_norm`,
`phone`→`phone_norm`, `cell_phone_c`/`home_phone`/`other_phone` (first non-null)→`phone_secondary_norm`,
`first_name`→`first_name_norm`, `last_name`→`last_name_norm`,
`preferred_name_c` or `name`→`full_name_norm`, `mailing_*`→`address_*`,
`birthdate`→`birthdate`, `su_id_c`→`deterministic_id`, `created_date`→`created_at`

### Vivenu (`vivenu_people.csv` → canonical)
`_id`→`source_id`, `primaryemail`→`email_norm`, `phone`→`phone_norm`,
`prename`→`first_name_norm`, `lastname`→`last_name_norm`, `name`→`full_name_norm`,
parsed `location.*`→`address_*`, parsed `extrafields.paciolan_id`→`deterministic_id`,
`createdat`→`created_at`

### Qualtrics (`qualtrics_responses.csv` → canonical)
`response_id`→`source_id`, `sr_recipient_email`→`email_norm`,
`sr_recipient_full_name` (renamed from the source's mislabeled
`sr_recipient_first_name`, see `docs/cleaning_log.md`)→`full_name_norm`
(then split into `first_name_norm`/`last_name_norm`),
`sr_external_reference`→`deterministic_id`, `sr_start_date`→`created_at`

### Fanatics (`fanatics_people.csv` → canonical)
`Client_ID`→`source_id`, `Client_Email`→`email_norm`, `ShipAddressTel`→`phone_norm`,
`Client_First_Name`→`first_name_norm`, `Client_Last_Name`→`last_name_norm`,
combined first+last→`full_name_norm`, `ShipAddress1`→`address_street` (**not**
`ShipAddress0`, which is actually the recipient's name, not a street line —
see `docs/cleaning_log.md`), `ShipAddressCity/State/Zip/Country`→`address_*`,
`Order Date`→`created_at`. This source is one row per order *line item*, not
per customer — collapsed to one row per `Client_ID` (most recent order) in
`clean_fanatics.py` before this mapping runs.

### Eloqua (`eloqua_people.csv` → canonical)
`ContactID`→`source_id`, `Email Address`→`email_norm`, `Business Phone`→`phone_norm`,
`Mobile Phone`→`phone_secondary_norm`, `First Name`→`first_name_norm`,
`Last Name`→`last_name_norm`, combined first+last (falling back to `Full Name`
when both are blank)→`full_name_norm`, `Address 1`/`City`/`State or Province`/
`Zip or Postal Code`/`Country`→`address_*`, `Birthday`→`birthdate`,
`SFDC Contact ID`→`deterministic_id`, `Date Created`→`created_at`.

### Comcast (`comcast_devices.csv` → canonical)
`ID`→`source_id`, `Registered Email`→`email_norm`, `Registered Phone`→`phone_norm`
(always null — 0% populated in this export), `MAC Address`→`device_mac_address`,
`First Seen`→`created_at` (**Excel serial date number, not a date string** —
requires explicit `unit="D", origin="1899-12-30"` conversion, see
`docs/cleaning_log.md`). No name fields exist in this source at all.

## Fields intentionally not carried into the canonical schema

- Salesforce: Conversica/Ava marketing-automation columns (conversation
  status, cadence, hot-lead flags, etc.) — outreach metadata, not identity.
- Vivenu: `transactions`, `tags`, `notes`, `blocked`, `verified` — transaction
  and account-status metadata, not identity. (These may matter for the
  golden *profile* later, just not for matching.)
- Qualtrics: survey question/response content (`question`, `response_text`,
  `response_label`, `survey_name`) — kept in the interim file for reference,
  not part of the identity-matching schema.
- Fanatics: all order/product/pricing columns (`ProductID`, `QtySold`,
  `UnitPrice`, `OrderNetTotal`, etc.) — transaction detail, not identity.
  Could matter for a future "lifetime value" enrichment field, not for
  matching.
- Eloqua: lead-scoring, campaign, and marketing-engagement columns (`Lead
  Score - *`, `Lead Rating - *`, hashed email/phone fields, `PURL Name`,
  `Survey URL`, etc.) — marketing-automation metadata, not identity. `Job
  Role` and `Company` are in the raw export but 0%/64% populated respectively
  and not currently mapped — worth revisiting if a future load actually
  populates `Job Role`.
- Comcast: all network/session metadata (`Switch IP`, `AP Name`, `SSID`,
  RADIUS/certificate fields, risk scores, etc.) — infrastructure logging, not
  identity.
