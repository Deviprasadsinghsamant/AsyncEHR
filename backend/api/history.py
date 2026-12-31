"""Read-only, tenant-local history. Patient identity is derived from a care assignment."""

from fastapi import Request

from backend.auth.permissions import CLINICIANS
from backend.clinical import private
from backend.clinical.records import check, document, record_key, ref
from backend.clinical.service import audit, visible
from backend.documents import reports
from backend.expansion import service
from backend.scheduling.roster import roster
from backend.wards import admissions, directory, rollout


def mount(router, run, mutation, store, demo, ward_gate, service_gate):
    def assigned(tx, actor, plan, now, d):
        """The chart behind a visit, ward stay or hospital case this clinician holds."""
        check(actor["role"] in CLINICIANS, "Treating clinician required.", 403)
        source = d.get("source")
        key = ref(d.get("id"))
        if source == "queue":
            lane = ref(d.get("lane"))
            duty = roster(tx, now.date(), actor).get(lane)
            check(duty and duty["state"] == "Active", "Duty unavailable.", 403)
            ticket = next(
                (
                    x
                    for x in tx.get("lane-" + lane, {}).get("active", [])
                    if x["id"] == key
                ),
                None,
            )
            check(ticket and ticket.get("patient"), "Visit no longer assigned.", 403)
            patient = ticket["patient"]
        elif source == "ward":
            rollout.boundary(store, demo())
            book = ward_gate(tx, plan, actor, now)
            ward = ref(d.get("ward"))
            check(
                directory.access(tx, book, actor, ward, now),
                "Ward unavailable.",
                403,
            )
            stay = admissions.get(tx, book, actor, ward, key, now)
            patient = stay["patient"]
        elif source == "hospital":
            rollout.boundary(store, demo())
            config = service_gate(tx, plan, actor, now)
            module = service.permit(config, actor, "detail", d)
            case = service.get_case(tx, module, d, actor, now)
            patient = case.get("patient")
        else:
            check(False, "Choose an assigned visit.", 422)
        check(
            patient and d.get("patient", patient) == patient,
            "Patient mismatch.",
            403,
        )
        p = tx.get(record_key(patient))
        check(p and p["id"] == patient, "Chart unavailable.", 404)
        return p, key

    @router.post("/history")
    def restricted(request: Request, cmd: mutation):
        def save(tx, actor, plan, now):
            if cmd.action == "private-reviewed":
                check(actor["role"] in CLINICIANS, "Clinician required.", 403)
                return private.reviewed(tx, actor, cmd.data.get("key"))
            check(cmd.action in private.ACTIONS, "Unsupported action.", 422)
            p, _ = assigned(tx, actor, plan, now, cmd.data)
            result = private.change(
                tx, p, actor, cmd.action, dict(cmd.data, id=cmd.data.get("note")), now
            )
            p["version"] += 1
            tx.put(record_key(p["id"]), p)
            audit(tx, actor, cmd.action, p["id"], now, result["id"])
            return result

        return run(request, save, cmd)

    @router.post("/history/read")
    def history(request: Request, cmd: mutation):
        def read(tx, actor, plan, now):
            d = cmd.data
            p, key = assigned(tx, actor, plan, now, d)
            patient = p["id"]
            # Apply the clinical allowlist to dentists too. This view excludes billing.
            reader = dict(actor, role="Doctor")
            if cmd.action == "document":
                doc = document(tx, p, d.get("document"))
                check(visible(doc, reader), "Document unavailable.", 403)
                if doc["kind"] == "Report":
                    doc["pages"] = reports.pages(tx, doc)
                if doc["kind"] == private.KIND and doc["authorOnly"] == actor["id"]:
                    doc["colleagues"] = private.colleagues(tx, actor)
                audit(tx, actor, "hospital-document", patient, now, doc["id"])
                return private.present(doc, actor)
            check(cmd.action == "timeline", "Unsupported history action.", 422)
            audit(tx, actor, "hospital-history", patient, now, key)
            return dict(
                id=patient,
                name=p["name"],
                profile=p.get("profile", {}),
                timeline=private.timeline(p["timeline"], reader, visible),
            )

        return run(request, read)
