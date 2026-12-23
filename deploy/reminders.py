"""Enable opt-in messaging on the existing private service. Use ADC and a public VAPID key."""

import json
import os
import re
import secrets
import subprocess
import tempfile
from pathlib import Path

import google.auth
from google.auth.transport.requests import AuthorizedSession

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "asyncclinicehr"
REGION = "asia-south1"
SERVICE = "asyncclinic"
ACCOUNT = "clinic-scheduler@asyncclinicehr.iam.gserviceaccount.com"
PARENT = f"projects/{PROJECT}/locations/{REGION}"
BUNDLED = ROOT / ".tools/google-cloud-sdk/bin/gcloud.cmd"


def cli(*args):
    cmd = str(BUNDLED) if BUNDLED.exists() else "gcloud"
    return subprocess.check_output(
        [cmd, *args, f"--project={PROJECT}", "--quiet", "--format=json"], text=True
    )


def activate(key):
    if not re.fullmatch("B[A-Za-z0-9_-]{86}", key):
        raise SystemExit("Expected the 87-character public Web Push certificate key.")
    app = json.loads((ROOT / ".env.firebase.json").read_text(encoding="utf-8-sig"))
    if app["projectId"] != PROJECT or set(app) != {
        "projectId",
        "appId",
        "apiKey",
        "messagingSenderId",
    }:
        raise SystemExit("Check Firebase client settings.")
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    http = AuthorizedSession(credentials)

    def request(method, url, **kw):
        response = http.request(method, url, timeout=45, **kw)
        if not response.ok:
            raise SystemExit(
                f"{method} {url} returned {response.status_code}. Check project permissions."
            )
        return response.json()

    svc = json.loads(cli("run", "services", "describe", SERVICE, "--region=" + REGION))
    url = svc["status"]["url"]
    if not url.startswith("https://asyncclinic-") or not url.endswith(".run.app"):
        raise SystemExit("Unexpected service URL.")
    policy = json.loads(
        cli("run", "services", "get-iam-policy", SERVICE, "--region=" + REGION)
    )
    if any(
        member in ("allUsers", "allAuthenticatedUsers")
        for b in policy.get("bindings", [])
        for member in b["members"]
    ):
        raise SystemExit("Expected a private service.")
    names = [i["email"] for i in json.loads(cli("iam", "service-accounts", "list"))]
    if ACCOUNT not in names:
        cli("iam", "service-accounts", "create", "clinic-scheduler")
    cli(
        "run",
        "services",
        "add-iam-policy-binding",
        SERVICE,
        "--region=" + REGION,
        "--member=serviceAccount:" + ACCOUNT,
        "--role=roles/run.invoker",
    )
    variables = {}
    for row in svc["spec"]["template"]["spec"]["containers"][0].get("env", []):
        if "value" not in row:
            raise SystemExit(
                "Preserve secret references with a manual Cloud Run update."
            )
        variables[row["name"]] = row["value"]
    secret = variables.get("SCHEDULER_SECRET") or secrets.token_urlsafe(40)
    variables.update(
        FCM_WEB_CONFIG=json.dumps(app),
        FCM_VAPID_PUBLIC_KEY=key,
        SCHEDULER_SECRET=secret,
    )
    with tempfile.TemporaryDirectory() as folder:
        env = Path(folder) / "env.yaml"
        env.write_text(json.dumps(variables), encoding="utf8")
        cli(
            "run",
            "services",
            "update",
            SERVICE,
            "--region=" + REGION,
            "--env-vars-file=" + str(env),
        )
    jobs = f"https://cloudscheduler.googleapis.com/v1/{PARENT}/jobs"
    name = "asyncclinic-reminders"
    job = {
        "name": PARENT + "/jobs/" + name,
        "schedule": "*/5 * * * *",
        "timeZone": "Asia/Kolkata",
        "attemptDeadline": "90s",
        "httpTarget": {
            "uri": url + "/internal/reminders",
            "httpMethod": "POST",
            "oidcToken": {"serviceAccountEmail": ACCOUNT, "audience": url},
            "headers": {"X-Clinic": "1", "X-Job-Secret": secret},
        },
    }
    check = http.get(jobs + "/" + name, timeout=30)
    if check.status_code == 404:
        request("POST", jobs, json=job)
    elif check.ok:
        request(
            "PATCH",
            jobs + "/" + name,
            params={"updateMask": "schedule,timeZone,attemptDeadline,httpTarget"},
            json=job,
        )
    else:
        raise SystemExit("Could not check the existing job.")
    print(
        "Configured private scheduler. Verify job history and opt in on a trusted browser."
    )


if __name__ == "__main__":
    if BUNDLED.exists() and os.name == "nt":
        adc = (
            Path(os.environ["APPDATA"]) / "gcloud/application_default_credentials.json"
        )
        if adc.exists():
            os.environ.setdefault("CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE", str(adc))
    activate(input("Public Web Push certificate key: ").strip())
