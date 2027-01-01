"""Directory access is separate from existing outpatient privileges."""

from fastapi import HTTPException

OPERATIONS = (
    "Lab operator",
    "Imaging operator",
    "Result verifier",
    "Cashier",
    "Finance supervisor",
)
HOUSEKEEPING = "Housekeeping"
STAFF_ROLES = (
    "Dentist",
    "Reception",
    "Doctor",
    "Facility admin",
    "Nurse",
    "Pharmacist",
    HOUSEKEEPING,
    *OPERATIONS,
)


def workspace(role):
    if role in OPERATIONS:
        return "billing" if role in ("Cashier", "Finance supervisor") else "diagnostics"
    if role == "Pharmacist":
        return "pharmacy"
    if role == HOUSEKEEPING:
        return "housekeeping"
    if role == "Nurse":
        return "nursing"
    return None


CLINICIANS = ("Dentist", "Doctor")
LEGACY = ("Dentist", "Reception")


def allow(actor, capability, facility=None):
    role = actor.get("role")
    if role not in STAFF_ROLES:
        return False
    if capability == "legacy":
        return role in LEGACY
    scope = actor.get("directoryScope")
    if capability == "directory.read":
        return bool(scope) or role in CLINICIANS or role == "Reception"
    if capability == "directory.manage":
        return scope == "*" or (bool(facility) and scope == facility)
    return False


def require_access(actor, capability, facility=None):
    if not allow(actor, capability, facility):
        raise HTTPException(403, "You do not have access to these settings.")
