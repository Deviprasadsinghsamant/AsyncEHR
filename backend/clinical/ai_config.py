"""Server-only connection settings. Read no credentials or client-provided URLs here."""

import os
import re
from pathlib import Path


def endpoint():
    host = os.getenv("AI_SERVICE_HOST", "")
    if not host and not os.getenv("K_SERVICE"):
        path = Path(__file__).resolve().parents[2] / ".env.ai"
        if path.is_file():
            host = path.read_text(encoding="utf-8-sig").strip()
    if host and not re.fullmatch(r"api[.][a-z][a-z0-9-]{1,50}[.][a-z]{2,12}", host):
        raise ValueError("Invalid AI service host configuration.")
    return host


HOST = endpoint()
# Preserve the original deployment's private bindings and consent field names.
LEGACY = HOST.split(".")[1] if HOST else ""
PERMISSION = LEGACY + "Permission" if LEGACY else "aiPermission"
