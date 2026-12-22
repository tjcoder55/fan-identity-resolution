"""Central place for the AWS resource names/ARNs this pipeline depends on.

These were previously only typed by hand into ad hoc AWS CLI commands during
manual pipeline setup -- collecting them here means the Airflow DAG (and any
other future automation) has one source of truth instead of copy-pasted
literals.

The account ID, bucket name, and IAM role names come from environment
variables (see .env.example) so they never live in git. Importing this module
fails with a clear error if one is missing.
"""

import os


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(
            f"Environment variable {name} is not set. Copy .env.example to .env, fill in the "
            "real values, and load it (set -a; source .env; set +a) before starting Airflow."
        )
    return value


REGION = "us-west-2"
ACCOUNT_ID = _require_env("DAPER_AWS_ACCOUNT_ID")

S3_BUCKET = _require_env("DAPER_S3_BUCKET")
S3_PREFIX_ROOT = "toby"  # personal subfolder convention -- other interns use their own name

SOURCES = ["salesforce", "vivenu", "qualtrics", "fanatics", "eloqua", "comcast"]


def s3_raw_key(source: str) -> str:
    return f"{S3_PREFIX_ROOT}/raw/{source}/{source}_standardized.parquet"


def s3_result_prefix(workflow_name: str, job_id: str) -> str:
    return f"{S3_PREFIX_ROOT}/result/{workflow_name}/{job_id}/success/"


GLUE_DATABASE = "intern_toby"
GLUE_INPUT_CRAWLER = "intern_toby_crawler"
GLUE_RESULTS_CRAWLER = "intern_toby_results_crawler"

GLUE_SERVICE_ROLE_ARN = f"arn:aws:iam::{ACCOUNT_ID}:role/{_require_env('DAPER_GLUE_SERVICE_ROLE_NAME')}"
ENTITY_RESOLUTION_ROLE_ARN = f"arn:aws:iam::{ACCOUNT_ID}:role/{_require_env('DAPER_ENTITY_RESOLUTION_ROLE_NAME')}"

ER_SCHEMA_MAPPING_NAME = "intern-toby-schema-v2"
ER_MATCHING_WORKFLOW_NAME = "intern-toby-workflow"  # ML_MATCHING, the production workflow

ATHENA_WORKGROUP = "intern-workgroup"
