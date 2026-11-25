"""Subscriber Cloud Function.

Triggered by a Pub/Sub message published by the publisher Cloud Function.
Reads the referenced file from GCS, determines the longest line(s) by
character length (handling ties), writes an output file to GCS, and logs the
result to the console.
"""

import base64
import json
import os

import functions_framework
from google.cloud import storage

OUTPUT_PREFIX = os.environ.get("OUTPUT_PREFIX", "week-7/output")


def _process(bucket_name, object_name):
    """Shared processing logic used by every subscriber."""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(object_name)
    content = blob.download_as_text()
    lines = content.splitlines()

    if lines:
        max_len = max(len(line) for line in lines)
        longest = [line for line in lines if len(line) == max_len]
    else:
        max_len = 0
        longest = []

    output_name = f"{OUTPUT_PREFIX}/{os.path.basename(object_name)}.longest.txt"
    output_text = (
        f"Input file name: {object_name}\n"
        f"Maximum line length: {max_len}\n"
        f"Longest line contents:\n" + "\n".join(longest) + "\n"
    )

    out_blob = bucket.blob(output_name)
    out_blob.upload_from_string(output_text, content_type="text/plain")

    print(output_text)
    print(f"Uploaded output to gs://{bucket_name}/{output_name}")
    return output_name


@functions_framework.cloud_event
def process_file(cloud_event):
    """Entry point for the Pub/Sub-triggered subscriber Cloud Function."""
    data = cloud_event.data or {}
    message = data.get("message", {})
    raw = message.get("data")
    if raw is None:
        print("Pub/Sub message has no data payload")
        return

    decoded = base64.b64decode(raw).decode("utf-8")
    payload = json.loads(decoded)
    bucket = payload["bucket"]
    name = payload["name"]
    print(f"Received message for gs://{bucket}/{name}")
    return _process(bucket, name)