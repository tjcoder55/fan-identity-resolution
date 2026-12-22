# Fan Identity Resolution Pipeline

An automated pipeline that combines fan records from 6 disconnected systems into one identity per person. I built it during my software engineering internship at Stanford (June to September 2026).

The same fan can appear in a CRM, a ticketing system, a survey tool, and a merchandise store, often with a different email in each. Exact-match joins miss those cases, so this pipeline cleans every source into one shared format and uses machine learning to decide which records belong to the same person.

> **About the data:** no real data is included in this repo. All names, contact details, and record IDs in the docs and test cases are placeholders.

## Results

| Metric | Result |
|---|---|
| Sources combined | 6 |
| Records in | 8,647 |
| Identities out | 6,979 |
| Manual audit | About 40 of the highest-risk matches, with zero confirmed false positives |
| Full run time | About 31 minutes from a single trigger |

I also compared the machine learning matches against a rule-based workflow.

## How it works

```mermaid
flowchart LR
    A[6 raw exports] --> B[Clean]
    B --> C[Standardize]
    C --> D[(S3)]
    D --> E[Glue crawler]
    E --> F[Entity Resolution]
    F --> G[Results crawler]
    G --> H[Query in Athena]
```

1. **Clean:** remove duplicates and unusable rows, treat placeholder values as missing, and move organizations into their own file.
2. **Standardize:** map every source to one shared schema with consistent emails, phone numbers, and names.
3. **Load:** upload the results to S3 as Parquet and catalog them with AWS Glue.
4. **Match:** run AWS Entity Resolution's machine learning matching across all sources.
5. **Query:** catalog the matched output so it can be queried in Athena.

Airflow runs all of these steps as one DAG.

### Sources

| Source | What it holds | Records sent to matching |
|---|---|---|
| Eloqua | Email marketing contacts | 3,198 |
| Salesforce | CRM contacts | 2,277 |
| Vivenu | Ticketing customers | 1,666 |
| Qualtrics | Survey submissions | 723 |
| Comcast | Wi-Fi sign-ins | 504 |
| Fanatics | Merchandise customers | 279 |
| **Total** | | **8,647** |

## Design decisions

- **Config instead of one-off scripts.** Each source is described in `scripts/common/source_configs.py` as an ordered list of cleaning steps. Logic that only one source needs goes in `scripts/common/quirks/`.
- **The DAG builds its cleaning tasks from that config.** Every cleaning step becomes its own task that can be retried separately. Changing a source's steps doesn't require editing the DAG.
- **Cleaning never decides who is the same person.** It only makes records comparable. Matching is left to Entity Resolution.
- **Unclear values are left blank, not guessed.** For example, a phone number that doesn't fit a US format becomes empty, because a wrong number is worse than a missing one.

## Repo layout

```text
airflow/dags/       Airflow DAG that runs the full pipeline
aws_integration/    AWS settings and Entity Resolution job helpers
scripts/            Cleaning and standardizing code
  common/           Shared steps, source configs, and per-source quirks
docs/               Schema, cleaning log, evaluation plan, progress notes
test_cases/         11 anonymized record pairs used to check matching
```

The original per-source scripts (`scripts/clean_*.py`, apart from `clean_pipeline.py`) are kept for reference. The Airflow pipeline uses `clean_pipeline.py`.

## Running it

The raw exports are private, so this won't run without your own data. File names and columns need to match `scripts/common/source_configs.py`.

**Clean and standardize locally**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Put the raw CSV exports in Raw_Data/, then for each source:
python scripts/clean_pipeline.py --source salesforce
python scripts/standardize.py --source salesforce
```

**Run the full pipeline on AWS**

1. Set up the S3 bucket, Glue crawlers, IAM roles, and Entity Resolution workflow first. This repo doesn't create them.
2. Install `airflow/requirements-airflow.txt` in a separate virtual environment. The DAG runs the cleaning code from `.venv`, so keep that one too.
3. Copy `.env.example` to `.env` and fill in your AWS values.
4. From the repo root, load the values in the same terminal you start Airflow from:

   ```bash
   set -a; source .env; set +a
   ```

5. Start Airflow with `airflow/dags/` as its DAGs folder and trigger `daper_pipeline`. It has no schedule and always runs against real AWS resources.

## Docs

- [Canonical schema](docs/canonical_schema.md): the shared format and what each field means
- [Cleaning log](docs/cleaning_log.md): what was changed or dropped in each source, and why
- [Evaluation plan](docs/evaluation_plan.md): how to judge match quality
- [Progress notes](docs/entity_resolution_progress_notes.md): the first proof of concept

The progress notes cover an **earlier 3-source run** (4,666 records into 4,596 identities). The results at the top of this page are from the later 6-source pipeline.

## Limitations

- The manual audit focused on the highest-risk matches. It wasn't a random sample, so it doesn't measure overall accuracy.
- The 11 test pairs are a quick check, not a full benchmark.
- The pipeline groups records by person. Merging each group into one final profile, including which source wins when values disagree, isn't part of this repo.

## Built with

Python, pandas, PyArrow, Apache Airflow, boto3, and AWS (S3, Glue, Entity Resolution, Athena)
