#!/bin/bash
source .env
set -euo pipefail

gcloud config set project $PROJECT_ID
gcloud config set billing/quota_project $PROJECT_ID
gcloud auth application-default set-quota-project $PROJECT_ID

gcloud config set compute/region $REGION
gcloud config set storage/region $REGION
