include .env

LOCATION ?= us-central1
ZONE ?= $(LOCATION)-a
TOPIC ?= $(GCS_PREFIX)-txt-data-notification
VM_NAME ?= week-7-vm-subscriber

.PHONY: all bootstrap create-publisher-cf create-subscriber-cf start-local-subscriber create-vm-subscriber cleanup
all: bootstrap create-publisher-cf create-subscriber-cf start-local-subscriber create-vm-subscriber


bootstrap:
	bash scripts/bootstrap.sh

create-publisher-cf:
	gcloud functions deploy publisher-cf \
		--gen2 --runtime=python311 --region=$(LOCATION) --source=scripts \
		--entry-point=publish_file_metadata \
		--trigger-event-filters="type=google.cloud.storage.object.v1.finalized" \
		--trigger-event-filters="bucket=$(BUCKET_NAME)"

create-subscriber-cf:
	gcloud functions deploy subscriber-cf \
		--gen2 --runtime=python311 --region=$(LOCATION) --source=scripts \
		--entry-point=process_file \
		--trigger-topic=$(TOPIC)

start-local-subscriber:
	uv run scripts/local_subscriber.py

create-vm-subscriber:
	gcloud compute instances create $(VM_NAME) \
		--zone=$(ZONE) --machine-type=e2-micro \
		--image-family=debian-12 --image-project=debian-cloud
	gcloud compute scp scripts/vm_subscriber.py requirements.txt .env $(VM_NAME):~/ --zone=$(ZONE)
	gcloud compute ssh $(VM_NAME) --zone=$(ZONE) --command="sudo apt-get update -y && sudo apt-get install -y python3-pip && pip3 install -r requirements.txt && export \$$(cat .env | xargs) && nohup python3 vm_subscriber.py > vm_subscriber.log 2>&1 &"

cleanup:
	-mkdir -p output
	-gcloud compute scp $(VM_NAME):~/vm_subscriber.log output/vm_subscriber.log --zone=$(ZONE)
	-gcloud storage cp "gs://$(BUCKET_NAME)/$(GCS_PREFIX)/output/*" output/ 2>/dev/null || true
	-pkill -f local_subscriber.py
	-gcloud functions delete publisher-cf --gen2 --region=$(LOCATION) --quiet
	-gcloud functions delete subscriber-cf --gen2 --region=$(LOCATION) --quiet
	-gcloud compute instances delete $(VM_NAME) --zone=$(ZONE) --quiet
	-gcloud pubsub subscriptions delete week-7-subscriber-cf --quiet
	-gcloud pubsub subscriptions delete week-7-subscriber-vm --quiet
	-gcloud pubsub subscriptions delete week-7-subscriber-local --quiet
	-gcloud pubsub topics delete $(TOPIC) --quiet
	echo "Cleanup complete."