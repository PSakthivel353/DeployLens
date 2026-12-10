"""CLI utility to replay signed sample GitHub webhooks against a local DeployLens backend."""

import argparse
import hashlib
import hmac
import json
import uuid
from pathlib import Path

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a sample GitHub webhook locally.")
    parser.add_argument(
        "--url",
        default="http://localhost:8000/api/v1/webhooks/github",
        help="Target webhook URL",
    )
    parser.add_argument(
        "--payload",
        default=str(
            Path(__file__).resolve().parents[3]
            / "samples"
            / "webhooks"
            / "workflow_run_completed_failure.json"
        ),
        help="Path to JSON webhook payload",
    )
    parser.add_argument("--event", default="workflow_run", help="X-GitHub-Event header")
    parser.add_argument("--secret", default="", help="Webhook HMAC secret (optional in mock mode)")
    parser.add_argument(
        "--delivery-id",
        default=str(uuid.uuid4()),
        help="X-GitHub-Delivery header (reuse to test duplicate delivery protection)",
    )
    args = parser.parse_args()

    raw_body = Path(args.payload).read_bytes()
    # Validate JSON before sending
    json.loads(raw_body.decode("utf-8"))

    headers = {
        "Content-Type": "application/json",
        "X-GitHub-Event": args.event,
        "X-GitHub-Delivery": args.delivery_id,
    }
    if args.secret:
        mac = hmac.new(args.secret.encode("utf-8"), msg=raw_body, digestmod=hashlib.sha256).hexdigest()
        headers["X-Hub-Signature-256"] = f"sha256={mac}"
    else:
        headers["X-DeployLens-Mock-Webhook"] = "true"

    resp = httpx.post(args.url, content=raw_body, headers=headers, timeout=15.0)
    print(f"Status: {resp.status_code}")
    print(resp.text)


if __name__ == "__main__":
    main()
