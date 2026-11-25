#!/bin/bash
set -eu

apt-get update -y
apt-get install -y python3-venv

BUCKET=$(curl -fsS -H "Metadata-Flavor: Google" \
  http://metadata.google.internal/computeMetadata/v1/instance/attributes/bucket)

mkdir -p /opt/vm-subscriber
cd /opt/vm-subscriber

gcloud storage cp "gs://${BUCKET}/vm-subscriber/"* .

python3 -m venv venv
venv/bin/pip install -r requirements.txt

set -a
source .env
set +a

nohup venv/bin/python -u vm_subscriber.py </dev/null > vm_subscriber.log 2>&1 &
