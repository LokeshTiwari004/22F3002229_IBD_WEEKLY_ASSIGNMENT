"""Subscriber running on the local machine.

Identical logic to the VM subscriber, but defaults to a local-machine
subscription. Useful for development and verification. Pulls messages from a
Pub/Sub subscription, processes each referenced GCS file, acks on success, and
runs until interrupted.
"""

import argparse
import json
import os
import signal
import sys

from google.cloud import pubsub_v1, storage

PROJECT_ID = os.environ.get("PROJECT_ID", "ibd-3t26-22f3002229")
SUBSCRIPTION_ID = os.environ.get("SUBSCRIPTION_ID", "week-7-subscriber-local")
OUTPUT_PREFIX = os.environ.get("OUTPUT_PREFIX", "week-7/output")

_subscriber = pubsub_v1.SubscriberClient()
_storage_client = storage.Client()


def _process(bucket_name, object_name):
    bucket = _storage_client.bucket(bucket_name)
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

    print(output_text, flush=True)
    print(f"Uploaded output to gs://{bucket_name}/{output_name}", flush=True)
    return output_name


def _callback(message):
    try:
        payload = json.loads(message.data.decode("utf-8"))
        print(f"[local] Received message: {payload}", flush=True)
        _process(payload["bucket"], payload["name"])
        message.ack()
    except Exception as exc:  # noqa: BLE001
        print(f"[local] Error processing message: {exc}", flush=True)
        message.nack()


def run_subscription():
    subscription_path = _subscriber.subscription_path(PROJECT_ID, SUBSCRIPTION_ID)
    streaming_pull = _subscriber.subscribe(subscription_path, callback=_callback)
    print(f"[local] Listening on {subscription_path}", flush=True)

    def _stop(*_):
        streaming_pull.cancel()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    try:
        streaming_pull.result()
    except Exception as exc:  # noqa: BLE001
        print(f"[local] Subscriber stopped: {exc}", flush=True)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Local Pub/Sub subscriber")
    parser.add_argument("--process-once", action="store_true",
                        help="Process a single file directly instead of subscribing")
    parser.add_argument("--bucket", help="Bucket name for --process-once")
    parser.add_argument("--name", help="Object name for --process-once")
    args = parser.parse_args()

    if args.process_once:
        if not args.bucket or not args.name:
            parser.error("--process-once requires --bucket and --name")
        _process(args.bucket, args.name)
        return

    run_subscription()


if __name__ == "__main__":
    main()