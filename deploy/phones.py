"""Stage or publish a separate phone entry point. The scheduler service stays private."""

import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import google.auth
import requests
from google.auth.transport.requests import AuthorizedSession

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "asyncclinicehr"
REGION = "asia-south1"
PHONE = "asyncclinic-phones"
PRIVATE = "asyncclinic"
PUBLIC_URL = "https://healthcare.asyncbros.in"
BUNDLED = ROOT / ".tools/google-cloud-sdk/bin/gcloud.cmd"
GCLOUD = str(BUNDLED) if BUNDLED.exists() else "gcloud"
if os.name == "nt" and BUNDLED.exists():
    adc = Path(os.environ["APPDATA"]) / "gcloud/application_default_credentials.json"
    if adc.exists():
        os.environ.setdefault("CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE", str(adc))


def run(*args):
    return subprocess.check_output(
        [GCLOUD, *args, "--quiet", "--project=" + PROJECT], text=True
    ).strip()


def cloud(*args):
    return json.loads(run("run", *args, "--region=" + REGION, "--format=json") or "{}")


def ensure(ok, reason):
    if not ok:
        raise SystemExit(reason)


def confirm_rules():
    auth, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    http = AuthorizedSession(auth)
    root = "https://firebaserules.googleapis.com/v1/"
    release = http.get(
        root + "projects/" + PROJECT + "/releases/cloud.firestore", timeout=20
    )
    release.raise_for_status()
    data = http.get(root + release.json()["rulesetName"], timeout=20)
    data.raise_for_status()
    files = data.json()["source"]["files"]
    statements = re.findall(
        r"\ballow\s+[^;]*;", re.sub(r"//[^\n]*", "", files[0]["content"])
    )
    ensure(
        len(files) == 1
        and len(statements) == 1
        and re.fullmatch(
            r"allow\s+read\s*,\s*write\s*:\s*if\s+false\s*;", statements[0]
        ),
        "Review Firestore rules first. Expected the default deny-all policy.",
    )


def private_only(name):
    policy = cloud("services", "get-iam-policy", name)
    ensure(
        not any(
            m in ("allUsers", "allAuthenticatedUsers")
            for b in policy.get("bindings", [])
            for m in b["members"]
        ),
        "Expected a private service.",
    )
    service = cloud("services", "describe", name)
    ensure(
        service["metadata"]
        .get("annotations", {})
        .get("run.googleapis.com/invoker-iam-disabled")
        != "true",
        "Enable the IAM invoker check first.",
    )
    return service


def check_url(url, mfa):
    ensure(
        re.fullmatch(r"https://asyncclinic(?:-phones)?-[a-z0-9.-]+\.run\.app", url),
        "Unexpected target.",
    )
    token = run("auth", "print-identity-token")
    headers = {"Authorization": "Bearer " + token}

    def get(path, authenticated=True):
        return requests.get(
            url + path,
            headers=headers if authenticated else {},
            timeout=30,
            allow_redirects=False,
        )

    ensure(
        get("/", False).status_code == 403, "Expected anonymous access to be blocked."
    )
    check = get("/api/access")
    ensure(
        check.ok and check.json() == {"staff_mfa": mfa, "release": "15.5"},
        "Verify the reviewed image and authentication mode.",
    )
    ensure(get("/api/board").status_code == 401, "Staff login check failed.")


def checked_image():
    confirm_rules()
    service = private_only(PRIVATE)
    check_url(service["status"]["url"], False)
    revision = service["status"]["latestReadyRevisionName"]
    traffic = service["status"]["traffic"]
    ensure(
        len(traffic) == 1 and traffic[0].get("percent") == 100
        and traffic[0]["revisionName"] == revision,
        "Promote the reviewed private revision first.",
    )
    image = cloud("revisions", "describe", revision)["status"]["imageDigest"]
    ensure(
        image.startswith(REGION + "-docker.pkg.dev/" + PROJECT + "/")
        and "@sha256:" in image,
        "Expected a pinned regional image.",
    )
    print("Reviewed source revision:", revision)
    values = {
        row["name"]: row.get("value")
        for row in service["spec"]["template"]["spec"]["containers"][0].get("env", [])
    }
    env = {
        k: values[k]
        for k in (
            "FCM_WEB_CONFIG",
            "FCM_VAPID_PUBLIC_KEY",
            "CLINIC_NAME",
            "CLINIC_ID",
            "FIRESTORE_PROJECT",
        )
    }
    ensure(
        env["FIRESTORE_PROJECT"] == PROJECT and env["CLINIC_ID"] == "asyncbros",
        "Unexpected clinic",
    )
    return image, dict(env, PHONE_ACCESS="1", CLINIC_PUBLIC_URL=PUBLIC_URL)


def stage(image, env):
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "public-config.yaml"
        file.write_text(json.dumps(env), encoding="utf8")
        cloud(
            "deploy",
            PHONE,
            "--image=" + image,
            "--no-allow-unauthenticated",
            "--invoker-iam-check",
            "--service-account=clinic-runtime@" + PROJECT + ".iam.gserviceaccount.com",
            "--env-vars-file=" + str(file),
            "--cpu=1",
            "--memory=512Mi",
            "--min-instances=0",
            "--max-instances=1",
            "--concurrency=8",
            "--cpu-throttling",
            "--timeout=90s",
        )
    cloud("services", "update-traffic", PHONE, "--to-latest")


def verify_phone(image):
    phone = private_only(PHONE)
    status = phone["status"]
    rev = status["latestReadyRevisionName"]
    ensure(
        cloud("revisions", "describe", rev)["status"]["imageDigest"] == image,
        "Image mismatch. Stage the current release first.",
    )
    ensure(
        len(status["traffic"]) == 1
        and status["traffic"][0].get("percent") == 100
        and status["traffic"][0].get("revisionName") == rev,
        "Check revision traffic and remove any tagged paths first.",
    )
    url = status["url"]
    check_url(url, True)
    return url


def access(public):
    verb = "add" if public else "remove"
    cloud(
        "services",
        verb + "-iam-policy-binding",
        PHONE,
        "--member=allUsers",
        "--role=roles/run.invoker",
    )


def update_public():
    """Keep current phone IAM, environment and origin. Only update the image and admin gate."""
    image, _ = checked_image()
    phone = cloud("services", "describe", PHONE)
    old = phone["status"]["latestReadyRevisionName"]
    env = {
        v["name"]: v.get("value")
        for v in phone["spec"]["template"]["spec"]["containers"][0]["env"]
    }
    ensure(
        env.get("PHONE_ACCESS") == "1"
        and env.get("FIRESTORE_PROJECT") == PROJECT
        and env.get("CLINIC_ID") == "asyncbros"
        and "SCHEDULER_SECRET" not in env,
        "Unexpected phone configuration.",
    )
    traffic = phone["status"]["traffic"]
    ensure(
        len(traffic) == 1
        and traffic[0]["revisionName"] == old
        and traffic[0].get("percent") == 100,
        "Review existing phone traffic.",
    )
    url = "https://asyncclinic-phones-136071908493.asia-south1.run.app"
    ensure(
        requests.get(url + "/api/access", timeout=25).json().get("staff_mfa") is True,
        "Expected an existing live phone service.",
    )
    # Keep existing secret bindings. Pass only the trusted server hostname.
    flags = "--update-env-vars=ADMIN_LOGIN=1,CLINIC_PUBLIC_URL=" + PUBLIC_URL
    if os.getenv("AI_SERVICE_HOST"):
        host=os.environ["AI_SERVICE_HOST"]
        ensure(re.fullmatch(r"api[.][a-z][a-z0-9-]{1,50}[.][a-z]{2,12}",host),"Check the AI service hostname.")
        flags+=",AI_SERVICE_HOST="+host
    print("Previous revision", old, flush=True)
    result = cloud(
        "services",
        "update",
        PHONE,
        "--image=" + image,
        "--concurrency=8",
        flags,
    )
    latest = result["status"]["latestReadyRevisionName"]
    try:
        if result["status"]["traffic"][0].get("revisionName") != latest:
            cloud(
                "services", "update-traffic", PHONE, "--to-revisions=" + latest + "=100"
            )
        ensure(latest != old, "Expected new revision.")
        for p in (
            "/",
            "/desk",
            "/desk/settings",
            "/registration",
            "/care",
            "/portal",
            "/display",
            "/nursing",
            "/diagnostics",
            "/bookings",
            "/transfers",
            "/safety",
            "/billing",
            "/admin",
            "/activate",
        ):
            r = requests.get(url + p, timeout=30, allow_redirects=False)
            ensure(
                r.status_code == 200
                and ("/static/home.js" if p == "/" else "/static/display.js" if p=="/display" else "/static/app.js") in r.text,
                p + " did not load",
            )
        for origin in (url, PUBLIC_URL):
            status = requests.get(
                origin + "/api/access", timeout=30, allow_redirects=False
            )
            ensure(
                status.json() == {"staff_mfa": True, "release": "15.5"},
                "Unexpected public release or MFA mode.",
            )
            ensure(
                requests.get(origin + "/api/board", timeout=30, allow_redirects=False).status_code == 401,
                "Check clinic login protection.",
            )
            asset = requests.get(origin + "/static/registration-tools.js", timeout=30)
            ensure(
                asset.ok and "javascript" in asset.headers.get("content-type", ""),
                "Missing registration tools.",
            )
        ensure(
            requests.get(url + "/api/board", timeout=25).status_code == 401,
            "Unprotected clinic board",
        )
        ensure(
            requests.post(url + "/internal/reminders", timeout=25).status_code == 404,
            "Internal route exposed",
        )
        headers = {"Origin": url, "X-Clinic": "1", "X-Clinic-Protocol": "2"}
        ensure(
            requests.post(
                url + "/api/admin", json={"action": "list"}, headers=headers, timeout=25
            ).status_code
            == 401,
            "Check administrator session protection",
        )
        ensure(
            requests.post(
                url + "/api/admin", json={"action": "list"}, timeout=25
            ).status_code
            == 403,
            "Origin check failed",
        )
    except BaseException:
        cloud("services", "update-traffic", PHONE, "--to-revisions=" + old + "=100")
        raise
    print("Verified live revision", latest, url + "/admin")
    print("Next: firebase deploy --only hosting --project " + PROJECT)


def launch():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["check", "stage", "publish", "close", "update-public"],
        default="check",
        nargs="?",
    )
    args = parser.parse_args()
    if args.action == "update-public":
        return update_public()
    if args.action == "close":
        access(False)
        private_only(PHONE)
        print("Phone access closed.")
        return
    image, env = checked_image()
    if args.action == "check":
        print("Private release and Firestore checks passed. No changes.")
        return
    if args.action == "stage":
        stage(image, env)
        print("Phone service remains private:", verify_phone(image))
        return
    url = verify_phone(image)
    access(True)
    try:
        import time

        for _ in range(12):
            r = requests.get(url + "/api/access", timeout=15, allow_redirects=False)
            if r.status_code == 200:
                break
            time.sleep(3)
        ensure(
            r.ok and r.json().get("staff_mfa") is True, "Phone sign-in check failed."
        )
        ensure(
            requests.get(url + "/api/board", timeout=15).status_code == 401,
            "Board protection check failed.",
        )
        ensure(
            requests.post(url + "/internal/reminders", timeout=15).status_code == 404,
            "Internal route check failed.",
        )
    except BaseException:
        access(False)
        raise
    print("Homepage:", url, "Staff:", url + "/desk", "Patients:", url + "/portal")


if __name__ == "__main__":
    launch()
