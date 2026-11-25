"""Publisher Cloud Function.

Triggered by a Google Cloud Storage (GCS) object-finalize event when a new
.txt file is uploaded. Publishes the file's bucket/name metadata to a common
Pub/Sub topic so that all independent subscribers can process it.
"""

import json
import os

import functions_framework
from google.cloud import pubsub_v1

PROJECT_ID = os.environ.get("PROJECT_ID", "ibd-3t26-22f3002229")
TOPIC_ID = os.environ.get("TOPIC_ID", "week-7-txt-data-notification")
GCS_PREFIX = os.environ.get("GCS_PREFIX", "week-7")

_publisher = pubsub_v1.PublisherClient()


@functions_framework.cloud_event
def publish_file_metadata(cloud_event):
    """Entry point for the GCS-triggered publisher Cloud Function."""
    data = cloud_event.data or {}
    bucket = data.get("bucket")
    name = data.get("name")

    if not bucket or not name:
        print(f"Missing bucket/name in event: {data}")
        return

    if not name.lower().endswith(".txt"):
        print(f"Skipping non-text file: {name}")
        return

    if not name.startswith(f"{GCS_PREFIX}/data/"):
        print(f"Skipping file outside {GCS_PREFIX}/data/: {name}")
        return

    payload = {"bucket": bucket, "name": name}
    topic_path = _publisher.topic_path(PROJECT_ID, TOPIC_ID)
    future = _publisher.publish(topic_path, json.dumps(payload).encode("utf-8"))
    message_id = future.result()
    print(f"Published file metadata to Pub/Sub: {payload} (message_id={message_id})")
    return message_id