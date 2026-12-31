"""Set up uptime and failure emails. Previews unless told to apply. Never prints addresses."""

import argparse
import re

import google.auth
from google.auth.transport.requests import AuthorizedSession

PROJECT = "asyncclinicehr"
HOST = "healthcare.asyncbros.in"
API = f"https://monitoring.googleapis.com/v3/projects/{PROJECT}/"
MARK = {"managed": "asyncehr"}
GUIDE = (
    "Open system design/31-stabilisation.md for checks and rollback, and "
    "32-security.md for an access incident. Do not reply with patient details."
)


def log_match(name, query):
    """One email an hour at most, however many entries match."""
    return dict(
        displayName=name,
        conditions=[dict(displayName=name, conditionMatchedLog=dict(filter=query))],
        alertStrategy=dict(
            notificationRateLimit=dict(period="3600s"), autoClose="86400s"
        ),
    )


def uptime():
    # Three locations every 15 minutes. This route reads no clinic records.
    return dict(
        displayName="AsyncEHR site",
        monitoredResource=dict(
            type="uptime_url", labels=dict(project_id=PROJECT, host=HOST)
        ),
        httpCheck=dict(
            path="/api/access",
            port=443,
            useSsl=True,
            validateSsl=True,
            acceptedResponseStatusCodes=[dict(statusValue=200)],
        ),
        contentMatchers=[dict(content='"staff_mfa":true', matcher="CONTAINS_STRING")],
        selectedRegions=["ASIA_PACIFIC", "EUROPE", "USA_OREGON"],
        period="900s",
        timeout="60s",
        userLabels=MARK,
    )


def policies(check_id):
    down = dict(
        displayName="AsyncEHR is not responding",
        conditions=[
            dict(
                displayName="Two or more locations cannot open the site",
                conditionThreshold=dict(
                    filter='resource.type="uptime_url" AND metric.type='
                    '"monitoring.googleapis.com/uptime_check/check_passed" AND '
                    f'metric.labels.check_id="{check_id}"',
                    aggregations=[
                        dict(
                            alignmentPeriod="1200s",
                            perSeriesAligner="ALIGN_NEXT_OLDER",
                            crossSeriesReducer="REDUCE_COUNT_FALSE",
                            groupByFields=["resource.label.host"],
                        )
                    ],
                    comparison="COMPARISON_GT",
                    thresholdValue=1,
                    duration="0s",
                    trigger=dict(count=1),
                ),
            )
        ],
        alertStrategy=dict(autoClose="86400s"),
    )
    service = 'resource.type="cloud_run_revision" AND '
    rows = [
        down,
        log_match(
            "AsyncEHR server error",
            service + 'resource.labels.service_name=("asyncclinic" OR '
            '"asyncclinic-phones") AND httpRequest.status>=500',
        ),
        log_match(
            "AsyncEHR reminder job failed",
            'resource.type="cloud_scheduler_job" AND '
            'resource.labels.job_id="asyncclinic-reminders" AND severity>=ERROR',
        ),
        log_match(
            "AsyncEHR request limit reached",
            service + 'resource.labels.service_name="asyncclinic-phones" AND '
            "httpRequest.status=429",
        ),
    ]
    return [
        dict(
            row,
            combiner="OR",
            enabled=True,
            userLabels=MARK,
            documentation=dict(content=GUIDE, mimeType="text/markdown"),
        )
        for row in rows
    ]


class Console:
    def __init__(self, http):
        self.http = http

    def call(self, method, path, **options):
        response = self.http.request(method, API + path, timeout=30, **options)
        if not response.ok:
            # Error bodies can repeat the submitted address.
            raise SystemExit(f"{path.split('/')[0]} HTTP {response.status_code}")
        return response.json()

    def rows(self, kind, field):
        """Return only what this tool created."""
        found = self.call("GET", kind, params={"pageSize": 100}).get(field, [])
        return {
            r["displayName"]: r
            for r in found
            if r.get("userLabels", {}).get("managed") == MARK["managed"]
        }

    def save(self, kind, field, body):
        old = self.rows(kind, field).get(body["displayName"])
        if not old:
            return self.call("POST", kind, json=body)
        path = kind + "/" + old["name"].rsplit("/", 1)[1]
        return self.call("PATCH", path, json=dict(body, name=old["name"]))


def apply(console, email):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit("Enter one email address.")
    channel = console.save(
        "notificationChannels",
        "notificationChannels",
        dict(
            type="email",
            displayName="AsyncEHR alerts",
            labels=dict(email_address=email),
            enabled=True,
            userLabels=MARK,
        ),
    )
    check = console.save("uptimeCheckConfigs", "uptimeCheckConfigs", uptime())
    for policy in policies(check["name"].rsplit("/", 1)[1]):
        console.save(
            "alertPolicies",
            "alertPolicies",
            dict(policy, notificationChannels=[channel["name"]]),
        )
        print("Ready:", policy["displayName"])


def status(console):
    for kind in ("notificationChannels", "uptimeCheckConfigs", "alertPolicies"):
        rows = console.rows(kind, kind)
        print(kind, len(rows))
        for name, row in rows.items():
            print("  " + name, "" if row.get("enabled", True) else "OFF")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["preview", "status", "apply"])
    parser.add_argument("--email", help="Where alerts go. Needed for apply.")
    args = parser.parse_args()
    if args.action == "preview":
        print("Uptime:", HOST + "/api/access", "every 15 minutes from 3 locations")
        for policy in policies("preview"):
            print("Email:", policy["displayName"])
        return
    if args.action == "apply" and not args.email:
        parser.error("apply needs --email")
    scope = "cloud-platform" + ("" if args.action == "apply" else ".read-only")
    auth, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/" + scope])
    console = Console(AuthorizedSession(auth))
    if args.action == "apply":
        apply(console, args.email)
    status(console)


if __name__ == "__main__":
    main()
