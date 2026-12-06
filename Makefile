#  simple makefile

APP := "IBD week 9 assignment"

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:
-include .env
export

.PHONY: spwan-resources train upload-train upload-input smoke-train upload-inference sample-test demo-inference

spwan-resources:
	gcloud dataproc clusters import ${DP_CLUSTER} \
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
	gcloud dataproc clusters delete ${DP_CLUSTER} \
    	--project=${PROJECT_ID} \
    	--region=${LOCATION} \
    	--quiet

	gcloud functions delete ${GCF} \
	  --no-gen2 \
	  --region ${LOCATION} \
	  --quiet

# --- training pipeline ---
GCS_BASE := gs://${BUCKET_NAME}/${GCS_PREFIX}
TRAIN_SCRIPT := scripts/train.py
TRAIN_SCRIPT_URI := ${GCS_BASE}/scripts/train.py
MODEL_OUTPUT := ${GCS_BASE}/models/decision_tree_mnist

upload-input:
	gcloud storage cp input/mnist.bz2 input/mnist.t.bz2 ${GCS_BASE}/input/

upload-train:
	gcloud storage cp ${TRAIN_SCRIPT} ${TRAIN_SCRIPT_URI}

train: upload-input upload-train
	gcloud dataproc jobs submit pyspark ${TRAIN_SCRIPT_URI} \
		--cluster=${DP_CLUSTER} \
		--project=${PROJECT_ID} \
		--region=${LOCATION} \
		-- \
		--train-path ${GCS_BASE}/input/mnist.bz2 \
		--test-path ${GCS_BASE}/input/mnist.t.bz2 \
		--model-output ${MODEL_OUTPUT} \
		--cv-folds 5 --parallelism 3

smoke-train:
	PATH="${CURDIR}/.venv/bin:$$PATH" spark-submit --master 'local[2]' ${TRAIN_SCRIPT} \
		--train-path input/mnist.bz2 \
		--test-path input/mnist.t.bz2 \
		--model-output /tmp/opencode/decision_tree_mnist \
		--cv-folds 2 --parallelism 2

# --- inference demo ---
INFERENCE_SCRIPT := scripts/inference.py
INFERENCE_SCRIPT_URI := ${GCS_BASE}/scripts/inference.py
SAMPLE_INPUT := input/mnist.t.bz2
SAMPLE_CSV := build/mnist_test_10.csv
TEST_CSV_URI := ${GCS_BASE}/test/mnist_test_10.csv

upload-inference:
	gcloud storage cp ${INFERENCE_SCRIPT} ${INFERENCE_SCRIPT_URI}

sample-test:
	python3 scripts/sample_csv.py --input ${SAMPLE_INPUT} --output ${SAMPLE_CSV} --rows 10

demo-inference: upload-inference sample-test
	gcloud storage cp ${SAMPLE_CSV} ${TEST_CSV_URI}
