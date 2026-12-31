"""Keep the public app ready by opening one empty page every five minutes.

Off until someone runs `on`. Reads no clinic records and sends no secret.
"""

import argparse

import google.auth
from google.auth.transport.requests import AuthorizedSession

PARENT = "projects/asyncclinicehr/locations/asia-south1"
JOBS = f"https://cloudscheduler.googleapis.com/v1/{PARENT}/jobs"
NAME = PARENT + "/jobs/asyncclinic-awake"
# Google allows three scheduled jobs per billing account without charge.
FREE = 3
JOB = dict(
    name=NAME,
    description="Keeps the public app awake. Safe to delete.",
    schedule="*/5 * * * *",
    timeZone="Asia/Kolkata",
    attemptDeadline="60s",
    retryConfig=dict(retryCount=0),
    httpTarget=dict(
        uri="https://asyncclinic-phones-136071908493.asia-south1.run.app/api/access",
        httpMethod="GET",
    ),
)


def jobs(http):
    response = http.get(
        JOBS, params={"fields": "jobs(name,state,status(code),lastAttemptTime)"}, timeout=30
    )
    # Job definitions can hold secrets, so only these fields are requested.
    if not response.ok:
        raise SystemExit(f"Scheduler HTTP {response.status_code}")
    return {row["name"]: row for row in response.json().get("jobs", [])}


def switch(http, on):
    found = jobs(http)
    if on == (NAME in found):
        return
    if on and len(found) >= FREE:
        raise SystemExit("This project already uses every free scheduled job.")
    if on:
        response = http.post(JOBS, json=JOB, timeout=30)
    else:
        response = http.delete(
            "https://cloudscheduler.googleapis.com/v1/" + NAME, timeout=30
        )
    if not response.ok:
        raise SystemExit(f"Scheduler HTTP {response.status_code}")


def report(http):
    found = jobs(http)
    row = found.get(NAME)
    state = row["state"] if row else "OFF"
    # Google marks a new job as failed until its first visit.
    if row and not row.get("lastAttemptTime"):
        state += ", first visit within five minutes"
    elif row and row.get("status", {}).get("code"):
        state += ", last visit failed"
    print("Keep-awake:", state)
    print("Scheduled jobs in this project:", len(found), "of", FREE, "free")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status", "on", "off"])
    action = parser.parse_args().action
    scope = "cloud-platform" + (".read-only" if action == "status" else "")
    auth, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/" + scope])
    http = AuthorizedSession(auth)
    if action != "status":
        switch(http, action == "on")
    report(http)


if __name__ == "__main__":
    main()
