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
		--trigger-event-filters="bucket=$(BUCKET_NAME)" \
		--trigger-location=us-east1

create-subscriber-cf:
	gcloud functions deploy subscriber-cf \
		--gen2 --runtime=python311 --region=$(LOCATION) --source=scripts \
		--entry-point=process_file \
		--trigger-topic=$(TOPIC)

start-local-subscriber:
	uv run scripts/local_subscriber.py

create-vm-subscriber:
	gcloud storage cp scripts/vm_subscriber.py requirements.txt .env gs://$(BUCKET_NAME)/vm-subscriber/
	if ! gcloud compute instances describe $(VM_NAME) --zone=$(ZONE) >/dev/null 2>&1; then \
		echo "Creating VM instance $(VM_NAME) in zone $(ZONE)..."; \
		gcloud compute instances create $(VM_NAME) \
			--zone=$(ZONE) --machine-type=e2-small \
			--image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
			--scopes=cloud-platform \
			--metadata bucket=$(BUCKET_NAME) \
			--metadata-from-file startup-script=scripts/vm_startup.sh; \
	else \
		echo "VM instance $(VM_NAME) already exists in zone $(ZONE). Restarting..."; \
		gcloud compute instances reset $(VM_NAME) --zone=$(ZONE); \
	fi

cleanup:
	-mkdir -p output
	-gcloud compute scp $(VM_NAME):/opt/vm-subscriber/vm_subscriber.log output/vm_subscriber.log --zone=$(ZONE)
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
