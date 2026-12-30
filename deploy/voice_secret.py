"""Private operator command. Never run under a saved terminal transcript."""

import argparse
import json
import subprocess
import sys
from getpass import getpass

if __package__:
    from .phones import GCLOUD, PHONE, PRIVATE, PROJECT, REGION, ROOT, run
else:
    from phones import GCLOUD, PHONE, PRIVATE, PROJECT, REGION, ROOT, run

if not __package__:
    sys.path.insert(0,str(ROOT))
from backend.clinical.ai_config import HOST, LEGACY

NAME = "asyncclinic-" + LEGACY
PREFIX = LEGACY.upper()
RUNTIME = "clinic-runtime@asyncclinicehr.iam.gserviceaccount.com"


def provision(from_env_file=False):
    if from_env_file:
        if not __package__:
            raise SystemExit("Use python -m deploy.voice_secret store --from-env-file")
        from backend.clinical.dictation import read_key

        value = read_key(ROOT / ".env")
    else:
        if not sys.stdin.isatty():
            raise SystemExit(
                "Enter the replacement key in a trusted interactive terminal."
            )
        value = getpass("New AI API key (hidden): ").strip()
    if not value or len(value) < 24 or any(c.isspace() for c in value):
        raise SystemExit("Invalid key format.")
    run("services", "enable", "secretmanager.googleapis.com")
    names = json.loads(run("secrets", "list", "--format=json"))
    if not any(item["name"].endswith("/" + NAME) for item in names):
        run("secrets", "create", NAME, "--replication-policy=automatic")
    command = [
        GCLOUD,
        "secrets",
        "versions",
        "add",
        NAME,
        "--data-file=-",
        "--format=json",
        "--quiet",
        "--project=" + PROJECT,
    ]
    result = subprocess.run(command, input=value.encode(), capture_output=True)
    if result.returncode:
        raise SystemExit("Secret update failed. Verify operator permissions.")
    revision = json.loads(result.stdout)["name"].split("/")[-1]
    run(
        "secrets",
        "add-iam-policy-binding",
        NAME,
        "--member=serviceAccount:" + RUNTIME,
        "--role=roles/secretmanager.secretAccessor",
    )
    print("Secret version", revision, "saved. Enable only after approval.")


def main():
    args = argparse.ArgumentParser()
    args.add_argument("action", choices=["store", "enable", "disable"])
    args.add_argument("--service", choices=[PRIVATE, PHONE], default=PRIVATE)
    args.add_argument("--version", type=int)
    args.add_argument(
        "--from-env-file",
        action="store_true",
        help="Store only the project .env AI key via stdin.",
    )
    args.add_argument("--data-review-complete", action="store_true")
    args.add_argument(
        "--chart-review",
        action="store_true",
        help="Include permissioned clinical history for clinician-reviewed options",
    )
    options = args.parse_args()
    if not HOST: raise SystemExit("Set AI_SERVICE_HOST or configure .env.ai first.")
    if options.action == "store":
        provision(options.from_env_file)
        return
    flags = [
        f"--remove-env-vars={PREFIX}_APPROVED,{PREFIX}_CHART_REVIEW,AI_APPROVED,AI_CHART_REVIEW",
        f"--remove-secrets={PREFIX}_API_KEY,AI_API_KEY",
    ]
    if options.action == "enable":
        if (
            not options.data_review_complete
            or not options.version
            or options.version < 1
        ):
            raise SystemExit(
                "Confirm data review and select an approved secret version first."
            )
        flags = [
            f"--update-env-vars=AI_SERVICE_HOST={HOST},{PREFIX}_APPROVED=yes,{PREFIX}_CHART_REVIEW="
            + ("yes" if options.chart_review else "no"),
            f"--update-secrets={PREFIX}_API_KEY={NAME}:{options.version}",
        ]
    run("run", "services", "update", options.service, "--region=" + REGION, *flags)
    print("Voice configuration updated on", options.service)


if __name__ == "__main__":
    main()
