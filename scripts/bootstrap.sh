#!/bin/bash
source .env
set -euo pipefail

# gcloud auth login
# gcloud auth application-default login
gcloud config set project $PROJECT_ID
gcloud auth application-default set-quota-project $PROJECT_ID
gcloud config set billing/quota_project $PROJECT_ID
gcloud config set compute/region $COMPUTE_REGION


if ! gcloud storage buckets list | grep -q ${BUCKET_NAME}; then
    gcloud storage buckets create gs://${BUCKET_NAME} --location=${LOCATION} --default-storage-class=${STORAGE_CLASS}
fi

# Create a plain Pub/Sub topic used by the publisher Cloud Function.
# (No GCS bucket-notification based approach: uploads are handled by the
# publisher Cloud Function triggered via Eventarc.)
gcloud pubsub topics create ${GCS_PREFIX}-txt-data-notification 2>/dev/null || true

# One subscription per independent subscriber
for SUB in week-7-subscriber-cf week-7-subscriber-vm week-7-subscriber-local; do
  gcloud pubsub subscriptions create ${SUB} --topic=${GCS_PREFIX}-txt-data-notification 2>/dev/null || true
done

echo "Pub/Sub topic and subscriptions ready."

# setting a virtual environment and installing dependencies for local subscriber
uv venv
uv pip install -r requirements.txt
