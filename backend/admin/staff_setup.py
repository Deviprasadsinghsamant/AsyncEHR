"""Private local operator tool, never served by the web application."""

import os
import tkinter as tk
from tkinter import messagebox, ttk

from fastapi import HTTPException

from backend.auth.staff import provision
from backend.infrastructure.storage import configured_store

os.environ.update(FIRESTORE_PROJECT="asyncclinicehr", CLINIC_ID="asyncbros")
store = configured_store()
window = tk.Tk()
window.title("AsyncClinic | Set up staff")
window.resizable(False, False)
frame = ttk.Frame(window, padding=24)
frame.pack()
ttk.Label(
    frame, text="AsyncBros Sol.   •   Create staff login", font=("Segoe UI", 15, "bold")
).pack(anchor="w")
ttk.Label(frame, text="Saves to asyncclinicehr / (default) in Cloud Firestore.").pack(
    anchor="w", pady=(4, 12)
)
fields = []
for caption in (
    "Staff name",
    "Indian mobile number",
    "Role",
    "Password (15–128 characters)",
    "Confirm password",
):
    ttk.Label(frame, text=caption).pack(anchor="w")
    if caption == "Role":
        entry = ttk.Combobox(frame, state="readonly", values=["Dentist", "Reception"])
        entry.current(0)
    else:
        entry = ttk.Entry(
            frame, width=46, show="*" if "password" in caption.lower() else ""
        )
    entry.pack(fill="x", pady=(3, 12), ipady=4)
    fields.append(entry)


def save():
    name, phone, role, password, confirmation = [field.get() for field in fields]
    if password != confirmation:
        messagebox.showerror("Check password", "Passwords do not match.")
        return
    try:
        provision(store, phone, name, role, password)
    except (ValueError, HTTPException) as err:
        messagebox.showerror("Check staff details", str(err))
        return
    except Exception:
        messagebox.showerror(
            "Unable to save",
            "Check Google sign-in and Firestore access before retrying.",
        )
        return
    for i in (0, 1, 3, 4):
        fields[i].delete(0, "end")
    if not messagebox.askyesno(
        "Account saved", "Staff login created. Create another account?"
    ):
        window.destroy()


ttk.Button(frame, text="Create staff account", command=save).pack(fill="x", ipady=6)
fields[0].focus()
window.mainloop()
