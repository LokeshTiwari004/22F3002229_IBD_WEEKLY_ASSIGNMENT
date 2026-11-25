# IBD Week 7 – Event-Driven Pub/Sub Pipeline

## Introduction

This project demonstrates an event-driven workflow on Google Cloud Platform. When a `.txt` file is uploaded to a Cloud Storage bucket, a publisher Cloud Function publishes its metadata to a Pub/Sub topic. Three independent subscribers (Cloud Function, Compute Engine VM, and local machine) each consume that message, read the file from GCS, find the longest line(s) by character length (including ties), and write a per-subscriber output file back to GCS.

## Approach

- **Fan-out via Pub/Sub**: one topic with three separate subscriptions so every subscriber receives every message independently.
- **No bucket notifications**: uploads are handled by an Eventarc-triggered publisher Cloud Function.
- **Shared logic**: all subscribers run identical processing and produce `<basename>.<subscriber>.txt` outputs.
- **Automation**: `bootstrap.sh` provisions bucket/topic/subscriptions and IAM; `Makefile` drives deployment and cleanup.

## File Index

| File | Purpose |
|---|---|
| `scripts/bootstrap.sh` | Creates bucket, topic, subscriptions, and IAM bindings |
| `scripts/publisher_cloud_function.py` | GCS-triggered publisher; publishes file metadata to Pub/Sub |
| `scripts/subscriber_cloud_function.py` | Pub/Sub-triggered subscriber Cloud Function |
| `scripts/vm_subscriber.py` | Pull subscriber for the Compute Engine VM |
| `scripts/local_subscriber.py` | Pull subscriber for the local machine |
| `scripts/vm_startup.sh` | VM startup script (venv + dependency install + run subscriber) |
| `scripts/main.py` | Cloud Functions entry-point shim |
| `scripts/requirements.txt` | Python dependencies for Cloud Functions |
| `Makefile` | Recipes for bootstrap, deploy, run, and cleanup |
| `input/sample_input.txt` | Sample input with tied longest lines |
| `.env` | Project/bucket/location configuration |

## Setup Guide

1. Configure `.env` with `PROJECT_ID`, `BUCKET_NAME`, `GCS_PREFIX`, `LOCATION`, `STORAGE_CLASS`.
2. Run `bash scripts/bootstrap.sh`.
3. Deploy functions: `make create-publisher-cf` and `make create-subscriber-cf`.
4. Start local subscriber: `make start-local-subscriber`.
5. Create/start VM subscriber: `make create-vm-subscriber`.
6. Upload input: `gcloud storage cp input/sample_input.txt gs://$BUCKET_NAME/$GCS_PREFIX/data/sample_input.txt`.
7. Verify outputs in `gs://$BUCKET_NAME/$GCS_PREFIX/output/`.
8. Cleanup: `make cleanup`.

## Issues Faced and Solutions

1. **Eventarc bucket validation permission denied** – The Eventarc service account lacked `storage.buckets.get`. Solution: grant `roles/storage.admin` (and related roles) to the Eventarc/Pub/Sub/compute service accounts in `bootstrap.sh`.
2. **Cloud Functions source layout** – Gen2 Python requires `main.py` and `requirements.txt` in the source directory. Solution: added `scripts/main.py` re-exporting entry points and copied `requirements.txt` into `scripts/`.