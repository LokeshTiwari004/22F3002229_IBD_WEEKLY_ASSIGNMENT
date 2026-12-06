#!/bin/bash
source .env
set -euo pipefail

gcloud config set project $PROJECT_ID
gcloud config set billing/quota_project $PROJECT_ID
gcloud auth application-default set-quota-project $PROJECT_ID

gcloud config set compute/region $LOCATION
gcloud config set storage/region $LOCATION

if ! gcloud storage buckets list | grep -q $BUCKET_NAME; then
    gcloud storage buckets create gs://$BUCKET_NAME --location=$LOCATION --uniform-bucket-level-access --storage-class=STANDARD
fi
