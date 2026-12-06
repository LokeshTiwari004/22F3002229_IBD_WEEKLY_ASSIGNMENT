"""Cloud Function: on a test CSV upload, submit a PySpark inference job to Dataproc."""

import logging
import os

import functions_framework
from google.cloud import dataproc_v1

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

PROJECT_ID = os.environ["PROJECT_ID"]
REGION = os.environ["LOCATION"]
CLUSTER_NAME = os.environ["DP_CLUSTER"]
BUCKET_NAME = os.environ["BUCKET_NAME"]
GCS_PREFIX = os.environ.get("GCS_PREFIX", "week-9").strip("/")

TEST_PREFIX = f"{GCS_PREFIX}/test"
MODEL_GCS_PATH = f"gs://{BUCKET_NAME}/{GCS_PREFIX}/models/decision_tree_mnist"
INFERENCE_SCRIPT_URI = f"gs://{BUCKET_NAME}/{GCS_PREFIX}/scripts/inference.py"
PREDICTIONS_PREFIX = f"gs://{BUCKET_NAME}/{GCS_PREFIX}/predictions"

_job_client = None


def _get_job_client() -> dataproc_v1.JobControllerClient:
    global _job_client
    if _job_client is None:
        _job_client = dataproc_v1.JobControllerClient(
            client_options={"api_endpoint": f"{REGION}-dataproc.googleapis.com:443"}
        )
    return _job_client


@functions_framework.cloud_event
def on_test_csv_upload(cloud_event) -> None:
    data = cloud_event.data or {}
    bucket, name = data.get("bucket", ""), data.get("name", "")

    if bucket != BUCKET_NAME or not name.lower().endswith((".csv", ".bz2")):
        return
    if not name.startswith(f"{TEST_PREFIX}/"):
        logger.info("Ignoring %s (outside %s/)", name, TEST_PREFIX)
        return

    test_csv_uri = f"gs://{bucket}/{name}"
    output_uri = f"{PREDICTIONS_PREFIX}/{name.rsplit('/', 1)[-1]}"

    job = {
        "placement": {"cluster_name": CLUSTER_NAME},
        "pyspark_job": {
            "main_python_file_uri": INFERENCE_SCRIPT_URI,
            "args": [
                "--model-path",
                MODEL_GCS_PATH,
                "--test-csv",
                test_csv_uri,
                "--output-path",
                output_uri,
            ],
        },
    }

    operation = _get_job_client().submit_job_as_operation(
        request={"project_id": PROJECT_ID, "region": REGION, "job": job}
    )
    logger.info("Submitted Dataproc job for %s: %s", test_csv_uri, operation.metadata)
