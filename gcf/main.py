"""Cloud Function that submits a PySpark inference job to Dataproc.

Trigger: Cloud Storage event (object finalized) on the bucket that receives
the test CSV. The function:

1. Ignores anything that is not a CSV under ``TEST_PREFIX``.
2. Submits a PySpark job to the existing Dataproc cluster, passing:
   - the GCS path of the saved Spark ML model,
   - the GCS path of the uploaded test CSV,
   - a GCS output path for the predictions.

Deployment (2nd gen, Cloud Storage trigger)::

    gcloud functions deploy submit-dataproc-inference \
        --gen2 --runtime=python312 --region=us-central1 \
        --source=gcf --entry-point=on_test_csv_upload \
        --trigger-event-filters="type=google.cloud.storage.object.v1.finalized" \
        --trigger-event-filters="bucket=ibd-3t26-22f3002229" \
        --set-env-vars=PROJECT_ID=ibd-3t26-22f3002229,LOCATION=us-central1,DP_CLUSTER=ibd-week-7,BUCKET_NAME=ibd-3t26-22f3002229,GCS_PREFIX=week-9
"""

import logging
import os
import re

import functions_framework
from google.cloud import dataproc_v1

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration (defaults match the values in the repo's .env).
PROJECT_ID = os.environ.get("PROJECT_ID", "ibd-3t26-22f3002229")
REGION = os.environ.get("LOCATION", os.environ.get("REGION", "us-central1"))
CLUSTER_NAME = os.environ.get("DP_CLUSTER", "ibd-week-7")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "ibd-3t26-22f3002229")
GCS_PREFIX = os.environ.get("GCS_PREFIX", "week-9").strip("/")

# Only CSVs uploaded under this prefix are treated as inference requests.
TEST_PREFIX = os.environ.get("TEST_PREFIX", f"{GCS_PREFIX}/test").strip("/")

MODEL_GCS_PATH = os.environ.get(
    "MODEL_GCS_PATH", f"gs://{BUCKET_NAME}/{GCS_PREFIX}/models/decision_tree_mnist"
)
INFERENCE_SCRIPT_URI = os.environ.get(
    "INFERENCE_SCRIPT_URI", f"gs://{BUCKET_NAME}/{GCS_PREFIX}/scripts/inference.py"
)
PREDICTIONS_PREFIX = os.environ.get(
    "PREDICTIONS_PREFIX", f"gs://{BUCKET_NAME}/{GCS_PREFIX}/predictions"
)

# Optionally block until Dataproc reports the job state (useful for GCF logs).
WAIT_FOR_JOB = os.environ.get("WAIT_FOR_JOB", "false").lower() == "true"
WAIT_TIMEOUT_SECONDS = int(os.environ.get("WAIT_TIMEOUT_SECONDS", "900"))

# Reuse the client across invocations of the same function instance.
_job_client = None


def _get_job_client() -> dataproc_v1.JobControllerClient:
    global _job_client
    if _job_client is None:
        _job_client = dataproc_v1.JobControllerClient(
            client_options={"api_endpoint": f"{REGION}-dataproc.googleapis.com:443"}
        )
    return _job_client


def _sanitize_label(value: str, limit: int = 63) -> str:
    """Dataproc labels must be lowercase alphanumeric / '-' / '_'."""
    value = re.sub(r"[^a-z0-9_-]", "-", value.lower())
    return value[:limit].strip("-") or "object"


@functions_framework.cloud_event
def on_test_csv_upload(cloud_event) -> None:
    """Handle an object-finalized event from the test-CSV bucket."""
    data = cloud_event.data or {}
    bucket = data.get("bucket", "")
    name = data.get("name", "")

    logger.info("Received GCS event: gs://%s/%s", bucket, name)

    if bucket != BUCKET_NAME:
        logger.info("Ignoring object from unexpected bucket %s", bucket)
        return
    if not name.lower().endswith(".csv"):
        logger.info("Ignoring non-CSV object %s", name)
        return
    if TEST_PREFIX and not name.startswith(f"{TEST_PREFIX}/") and name != TEST_PREFIX:
        logger.info("Ignoring object outside %s/", TEST_PREFIX)
        return

    test_csv_uri = f"gs://{bucket}/{name}"
    output_uri = f"{PREDICTIONS_PREFIX}/{_sanitize_label(name.rsplit('/', 1)[-1])}"

    job = {
        "placement": {"cluster_name": CLUSTER_NAME},
        "labels": {"source": "gcf", "trigger-object": _sanitize_label(name)},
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

    logger.info(
        "Submitting Dataproc job to cluster %s: model=%s test_csv=%s output=%s",
        CLUSTER_NAME,
        MODEL_GCS_PATH,
        test_csv_uri,
        output_uri,
    )

    operation = _get_job_client().submit_job_as_operation(
        request={"project_id": PROJECT_ID, "region": REGION, "job": job}
    )
    logger.info("Dataproc job submitted: %s", operation.metadata)

    if WAIT_FOR_JOB:
        job_result = operation.result(timeout=WAIT_TIMEOUT_SECONDS)
        logger.info(
            "Dataproc job %s finished with state %s",
            job_result.reference.job_id,
            job_result.status.state,
        )
