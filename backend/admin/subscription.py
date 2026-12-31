"""Owner-only provisioning for isolated, single-chair clinic workspaces."""

import argparse
import os
from datetime import date, timedelta
from uuid import uuid4

from backend.infrastructure.storage import CloudStore
from backend.scheduling.queue import check, empty_live, today

PLANS = ("trial", "active", "past_due", "grace", "restricted", "closed")


def policy(live, day):
    settings = live.get("subscription")
    if not settings:
        return {"state": "pilot", "name": os.getenv("CLINIC_NAME", "AsyncBros Sol.")}
    effective = dict(settings)
    if effective["state"] in ("trial", "active", "past_due", "grace"):
        until = date.fromisoformat(settings["through"])
        if day > until + timedelta(days=settings["grace"]):
            effective["state"] = "restricted"
        elif day > until:
            effective["state"] = "grace"
    return effective


def notice(live, day, always=False):
    """What the clinic's managers should know about their plan, or None."""
    plan = policy(live, day)
    if not plan.get("through"):
        return None
    left = (date.fromisoformat(plan["through"]) - day).days
    if not always and plan["state"] == "active" and left > 7:
        return None
    if not always and plan["state"] == "trial" and left > 14:
        return None
    # The last day on which new intake still works.
    ends = date.fromisoformat(plan["through"]) + timedelta(days=plan["grace"])
    return dict(
        state=plan["state"], through=plan["through"], days=left, pauses=str(ends)
    )


def check_intake(live, day):
    check(
        policy(live, day)["state"] not in ("restricted", "closed"),
        "Intake restricted. Contact the owner. Existing care and records access remain available.",
        403,
    )


def configure(store, name, state, through, grace, reference):
    if (
        not name.strip()
        or state not in PLANS
        or not 0 <= grace <= 90
        or not reference.strip()
    ):
        raise ValueError(
            "Provide a clinic name, lifecycle state, grace period and change reference."
        )

    def change(get, put):
        live = get("live") or empty_live()
        previous = live.get("subscription", {})
        settings = dict(
            name=name.strip(),
            state=state,
            through=str(through),
            grace=grace,
            revision=previous.get("revision", 0) + 1,
        )
        live.update(subscription=settings, version=live["version"] + 1)
        hub = get("display-devices-v1")
        if hub:
            from backend.features.policy import display_policy

            put("display-devices-v1", dict(hub, access=display_policy(live)))
        put("live", live)
        put(
            "subscription-" + uuid4().hex,
            dict(
                before=previous,
                after=settings,
                reference=reference,
                at=today().isoformat(),
            ),
        )
        return settings

    return store.run(change)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Configure a clinic subscription. Does not charge a payment method."
    )
    parser.add_argument("--project", required=True)
    parser.add_argument("--clinic", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--state", choices=PLANS, required=True)
    parser.add_argument("--through", type=date.fromisoformat, required=True)
    parser.add_argument("--grace", type=int, default=7)
    parser.add_argument("--reference", required=True)
    args = parser.parse_args()
    print(
        configure(
            CloudStore(args.project, args.clinic),
            args.name,
            args.state,
            args.through,
            args.grace,
            args.reference,
        )
    )
