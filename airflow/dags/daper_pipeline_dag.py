"""Fan identity resolution pipeline, automated end to end.

For every configured source (scripts/common/source_configs.py): clean it one
step at a time (each cleaning step is its own task -- e.g. "drop exact
duplicates" and "route organizations" run as separate, independently
retryable/swappable tasks), standardize it into the canonical schema, and
upload the result to S3. Once every source has landed in S3, run the shared
Glue crawler, kick off the Entity Resolution matching job, wait for it, then
re-crawl the results so they're queryable in Athena.

Adding a data-quality fix to a source, or a brand-new source, means editing
scripts/common/source_configs.py (and scripts/common/cleaning_steps.py or
scripts/common/quirks/<source>.py for the underlying logic) -- this DAG walks
that config at parse time and grows/shrinks its task chain automatically, no
edits needed here.

Manually triggered only (schedule=None) -- see the project plan for why.
Runs against real AWS every time; there is no local/test-mode switch.
"""

import sys
from pathlib import Path

import pendulum
from airflow.decorators import dag, task, task_group
from airflow.providers.amazon.aws.operators.glue_crawler import GlueCrawlerOperator
from airflow.providers.amazon.aws.sensors.glue_crawler import GlueCrawlerSensor
from airflow.providers.amazon.aws.transfers.local_to_s3 import LocalFilesystemToS3Operator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from aws_integration import config as aws_config  # noqa: E402
from aws_integration import entity_resolution as er  # noqa: E402
from scripts.common.source_configs import SOURCE_CONFIGS  # noqa: E402

VENV_PYTHON = str(PROJECT_ROOT / ".venv" / "bin" / "python")
CLEAN_PIPELINE_SCRIPT = str(PROJECT_ROOT / "scripts" / "clean_pipeline.py")
STANDARDIZE_SCRIPT = str(PROJECT_ROOT / "scripts" / "standardize.py")
INTERIM_DIR = PROJECT_ROOT / "data" / "interim"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

# Toggle to skip re-crawling the ER results at the end of a run, e.g. while
# iterating on the upstream steps and not yet ready to make new output
# queryable in Athena.
RUN_RESULTS_CRAWLER = True


def _run_subprocess(args: list[str]) -> None:
    """Run a command in the pandas-side venv, raising if it fails."""
    import subprocess

    result = subprocess.run(args, cwd=str(PROJECT_ROOT), capture_output=True, text=True)
    print(result.stdout)
    if result.returncode != 0:
        print(result.stderr)
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(args)}")


def _scratch_dir(run_id: str, source: str) -> Path:
    safe_run_id = run_id.replace(":", "-")
    path = INTERIM_DIR / "_work" / safe_run_id / source
    path.mkdir(parents=True, exist_ok=True)
    return path


@dag(
    dag_id="daper_pipeline",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    tags=["daper", "entity-resolution"],
)
def daper_pipeline():
    upload_tasks = []

    for source_name, source_config in SOURCE_CONFIGS.items():

        @task_group(group_id=source_name)
        def source_group(source_name=source_name, source_config=source_config):

            @task(task_id="prepare")
            def prepare(**context) -> str:
                scratch = _scratch_dir(context["run_id"], source_name)
                out_path = scratch / "step_00_prepare.csv"
                _run_subprocess(
                    [VENV_PYTHON, CLEAN_PIPELINE_SCRIPT, "--source", source_name, "--prepare", "--out", str(out_path)]
                )
                return str(out_path)

            prev_path = prepare()

            for step_index, (step_name, _params) in enumerate(source_config.steps):
                is_last_step = step_index == len(source_config.steps) - 1
                is_org_split = step_name == "route_organizations"

                @task(task_id=f"step_{step_index:02d}_{step_name}")
                def run_step(
                    in_path: str,
                    step_index=step_index,
                    is_last_step=is_last_step,
                    is_org_split=is_org_split,
                    source_name=source_name,
                    source_config=source_config,
                    **context,
                ) -> str:
                    scratch = _scratch_dir(context["run_id"], source_name)

                    if is_last_step:
                        out_path = INTERIM_DIR / source_config.people_output_filename
                    else:
                        out_path = scratch / f"step_{step_index + 1:02d}_out.csv"

                    args = [
                        VENV_PYTHON,
                        CLEAN_PIPELINE_SCRIPT,
                        "--source",
                        source_name,
                        "--step-index",
                        str(step_index),
                        "--in",
                        in_path,
                        "--out",
                        str(out_path),
                    ]
                    if is_org_split:
                        assert source_config.organizations_output_filename
                        out_org_path = INTERIM_DIR / source_config.organizations_output_filename
                        args += ["--out-organizations", str(out_org_path)]

                    _run_subprocess(args)
                    return str(out_path)

                prev_path = run_step(prev_path)

            @task(task_id="standardize")
            def standardize(_people_csv_path: str, source_name=source_name):
                _run_subprocess([VENV_PYTHON, STANDARDIZE_SCRIPT, "--source", source_name])

            standardize_task = standardize(prev_path)

            @task(task_id="upload_marker")
            def upload_marker(source_name=source_name) -> str:
                # LocalFilesystemToS3Operator needs a concrete local path known
                # at DAG-parse time; the standardized parquet's filename is
                # deterministic per source, so just hand that path back.
                return str(PROCESSED_DIR / f"{source_name}_standardized.parquet")

            local_parquet_path = upload_marker()
            standardize_task >> local_parquet_path

            upload = LocalFilesystemToS3Operator(
                task_id="upload_to_s3",
                filename=str(PROCESSED_DIR / f"{source_name}_standardized.parquet"),
                dest_key=aws_config.s3_raw_key(source_name),
                dest_bucket=aws_config.S3_BUCKET,
                replace=True,
            )
            local_parquet_path >> upload
            return upload

        upload_tasks.append(source_group())

    run_input_crawler = GlueCrawlerOperator(
        task_id="run_input_crawler",
        config={"Name": aws_config.GLUE_INPUT_CRAWLER},
    )

    wait_for_input_crawler = GlueCrawlerSensor(
        task_id="wait_for_input_crawler",
        crawler_name=aws_config.GLUE_INPUT_CRAWLER,
    )

    @task(task_id="start_entity_resolution_job")
    def start_entity_resolution_job() -> str:
        return er.start_matching_job(aws_config.ER_MATCHING_WORKFLOW_NAME)

    @task(task_id="wait_for_entity_resolution_job")
    def wait_for_entity_resolution_job(job_id: str) -> dict:
        response = er.wait_for_matching_job(job_id, aws_config.ER_MATCHING_WORKFLOW_NAME)
        print(f"Entity Resolution job {job_id} succeeded: {response['metrics']}")
        return response

    job_id = start_entity_resolution_job()
    er_result = wait_for_entity_resolution_job(job_id)

    upload_tasks >> run_input_crawler >> wait_for_input_crawler >> job_id

    if RUN_RESULTS_CRAWLER:
        run_results_crawler = GlueCrawlerOperator(
            task_id="run_results_crawler",
            config={"Name": aws_config.GLUE_RESULTS_CRAWLER},
        )
        wait_for_results_crawler = GlueCrawlerSensor(
            task_id="wait_for_results_crawler",
            crawler_name=aws_config.GLUE_RESULTS_CRAWLER,
        )
        er_result >> run_results_crawler >> wait_for_results_crawler


daper_pipeline()
