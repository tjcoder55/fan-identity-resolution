"""Thin boto3 wrapper around AWS Entity Resolution matching jobs.

No Airflow provider operator exists for this service, so this is invoked
directly from plain @task functions in the DAG. Mirrors the manual
start-job / poll-until-done loop used during manual pipeline runs this
project -- CLI equivalents: `start-matching-job`, `get-matching-job`.
"""

import time

import boto3

from . import config

TERMINAL_STATUSES = {"SUCCEEDED", "FAILED"}


def _client():
    return boto3.client("entityresolution", region_name=config.REGION)


def start_matching_job(workflow_name: str = config.ER_MATCHING_WORKFLOW_NAME) -> str:
    """Kick off a matching job on the given workflow. Returns the job ID."""
    response = _client().start_matching_job(workflowName=workflow_name)
    return response["jobId"]


def get_matching_job(job_id: str, workflow_name: str = config.ER_MATCHING_WORKFLOW_NAME) -> dict:
    """Return the raw get_matching_job response (has status, metrics, errorDetails)."""
    return _client().get_matching_job(workflowName=workflow_name, jobId=job_id)


def wait_for_matching_job(
    job_id: str,
    workflow_name: str = config.ER_MATCHING_WORKFLOW_NAME,
    poll_seconds: int = 30,
    timeout_seconds: int = 3600,
) -> dict:
    """Poll get_matching_job until it reaches a terminal status.

    Returns the final response. Raises RuntimeError if the job fails or the
    poll loop times out before reaching a terminal status.
    """
    elapsed = 0
    while True:
        response = get_matching_job(job_id, workflow_name)
        status = response["status"]
        if status in TERMINAL_STATUSES:
            if status == "FAILED":
                raise RuntimeError(f"Entity Resolution job {job_id} failed: {response.get('errorDetails')}")
            return response

        if elapsed >= timeout_seconds:
            raise RuntimeError(
                f"Entity Resolution job {job_id} did not finish within {timeout_seconds}s "
                f"(last status: {status})"
            )

        time.sleep(poll_seconds)
        elapsed += poll_seconds
