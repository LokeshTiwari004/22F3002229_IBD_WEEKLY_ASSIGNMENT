#!/bin/bash
source .env
set -euo pipefail

# gcloud auth login
# gcloud auth application-default login
gcloud config set project $PROJECT_ID
gcloud auth application-default set-quota-project $PROJECT_ID
gcloud config set billing/quota_project $PROJECT_ID
gcloud config set compute/region $LOCATION


if ! gcloud storage buckets list | grep -q ${BUCKET_NAME}; then
    gcloud storage buckets create gs://${BUCKET_NAME} --location=${LOCATION} --default-storage-class=${STORAGE_CLASS}
fi

# Grant Eventarc and Pub/Sub service accounts the necessary roles to allow Eventarc to trigger Cloud Functions and publish messages to Pub/Sub.
PROJECT_NUMBER=$(gcloud projects describe ibd-3t26-22f3002229 --format="value(projectNumber)")

gcloud projects add-iam-policy-binding ibd-3t26-22f3002229 \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-eventarc.iam.gserviceaccount.com" \
  --role="roles/eventarc.serviceAgent"


gcloud projects add-iam-policy-binding ibd-3t26-22f3002229 \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gs-project-accounts.iam.gserviceaccount.com" \
  --role="roles/pubsub.publisher"

echo "GCS bucket and IAM roles ready."

# Create a plain Pub/Sub topic used by the publisher Cloud Function.
# (No GCS bucket-notification based approach: uploads are handled by the
# publisher Cloud Function triggered via Eventarc.)
gcloud pubsub topics create ${GCS_PREFIX}-txt-data-notification 2>/dev/null || true

# One subscription per independent subscriber
for SUB in week-7-subscriber-cf week-7-subscriber-vm week-7-subscriber-local; do
  gcloud pubsub subscriptions create ${SUB} --topic=${GCS_PREFIX}-txt-data-notification 2>/dev/null || true
done

echo "Pub/Sub topic and subscriptions ready."
