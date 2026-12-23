"""Data-only Firebase messages. No patient information enters the payload."""

import json
import os
from functools import lru_cache

import google.auth
from google.auth.transport.requests import AuthorizedSession
from requests import RequestException


def config():
    public = os.getenv("FCM_VAPID_PUBLIC_KEY")
    settings = os.getenv("FCM_WEB_CONFIG")
    if not public or not settings:
        return {}
    return {"app": json.loads(settings), "key": public}


@lru_cache
def client():
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/firebase.messaging"]
    )
    return AuthorizedSession(credentials)


def send(token, area, kind):
    project = os.environ["FIRESTORE_PROJECT"]
    try:
        r = client().post(
            f"https://fcm.googleapis.com/v1/projects/{project}/messages:send",
            json={
                "message": {
                    "token": token,
                    "data": {"area": area, "kind": kind},
                    "webpush": {"headers": {"TTL": "600", "Urgency": "normal"}},
                }
            },
            timeout=6,
        )
        if r.ok:
            return "sent"
        if r.status_code in (400, 404) and any(
            item.get("errorCode") in ("UNREGISTERED", "INVALID_ARGUMENT")
            for item in r.json().get("error", {}).get("details", [])
        ):
            return "invalid"
    except (RequestException, ValueError):
        pass
    return "retry"
