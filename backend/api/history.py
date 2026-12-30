"""Read-only, tenant-local history. Patient identity is derived from a care assignment."""

from fastapi import Request

from backend.auth.permissions import CLINICIANS
from backend.clinical.records import check, document, record_key, ref
from backend.clinical.service import audit, visible
from backend.documents import reports
from backend.expansion import service
from backend.scheduling.roster import roster
from backend.wards import admissions, directory, rollout


def mount(router, run, mutation, store, demo, ward_gate, service_gate):
    @router.post("/history/read")
    def history(request: Request, cmd: mutation):
        def read(tx, actor, plan, now):
            d = cmd.data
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
                check(
                    ticket and ticket.get("patient"), "Visit no longer assigned.", 403
                )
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
            # Apply the clinical allowlist to dentists too. This view excludes billing.
            reader = dict(actor, role="Doctor")
            if cmd.action == "document":
                doc = document(tx, p, d.get("document"))
                check(visible(doc, reader), "Document unavailable.", 403)
                if doc["kind"] == "Report":
                    doc["pages"] = reports.pages(tx, doc)
                audit(tx, actor, "hospital-document", patient, now, doc["id"])
                return doc
            check(cmd.action == "timeline", "Unsupported history action.", 422)
            audit(tx, actor, "hospital-history", patient, now, key)
            return dict(
                id=patient,
                name=p["name"],
                profile=p.get("profile", {}),
                timeline=[m for m in p["timeline"] if visible(m, reader)],
            )

        return run(request, read)
