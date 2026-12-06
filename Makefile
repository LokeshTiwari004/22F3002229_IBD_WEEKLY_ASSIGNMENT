#  simple makefile

APP := "IBD week 9 assignment"

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:
-include .env
export

.PHONY: spwan-resources

spwan-resources:
	gcloud dataproc clusters import ${CLUSTER_NAME} \
        --project=${PROJECT_ID} \
        --region=${LOCATION} \
        --source=cluster-config.yaml

	gcloud functions deploy ${GCF} \
        --gen2 --runtime=python312 --region=${LOCATION} \
        --source=gcf --entry-point=on_test_csv_upload \
        --trigger-event-filters="type=google.cloud.storage.object.v1.finalized" \
        --trigger-event-filters="bucket=${BUCKET_NAME}" \
        --set-env-vars=PROJECT_ID=${PROJECT_ID},LOCATION=${LOCATION},DP_CLUSTER=${DP_CLUSTER},BUCKET_NAME=${BUCKET_NAME},GCS_PREFIX=week-9

destroy-resources:
	gcloud dataproc clusters delete ${CLUSTER_NAME} \
    	--project=${PROJECT_ID} \
    	--region=${LOCATION} \
    	--quiet

	gcloud functions delete ${GCF} \
	  --no-gen2 \
	  --region ${LOCATION} \
	  --quiet
