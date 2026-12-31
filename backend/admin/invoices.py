"""Subscription invoice details. Nothing here collects money or files a tax return."""

import re

from backend.clinical.records import integer, require, string
from backend.infrastructure.tenants import OWNERS, key

PROFILE = key(OWNERS, "business-profile-v1")
STATES = {
    "01": "Jammu and Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman and Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
}
DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def valid_gstin(value):
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value):
        return False
    total = 0
    for i, letter in enumerate(value[:14]):
        part = DIGITS.index(letter) * (1 + i % 2)
        total += part // 36 + part % 36
    return value[14] == DIGITS[-total % 36]


def party(data):
    """The name, address and tax identity printed for either side."""
    state = data.get("state")
    require(state in STATES, "Choose a state.")
    gstin = string(data.get("gstin", ""), 15, True).upper()
    require(not gstin or valid_gstin(gstin), "Check the GSTIN.")
    require(not gstin or gstin[:2] == state, "The GSTIN belongs to another state.")
    return dict(
        name=string(data.get("name"), 120),
        address=string(data.get("address"), 300),
        state=state,
        stateName=STATES[state],
        gstin=gstin,
    )


def seller(data):
    result = party(data)
    upi = string(data.get("upi", ""), 100, True)
    require(
        not upi or re.fullmatch(r"[\w.-]{2,64}@[A-Za-z][A-Za-z0-9]{1,30}", upi, re.A),
        "Check the UPI ID.",
    )
    result.update(upi=upi, service=string(data.get("service"), 120), sac="", rate=0)
    if result["gstin"]:
        sac = string(data.get("sac", ""), 8, True)
        require(bool(re.fullmatch(r"\d{4,8}", sac)), "Enter the service code (SAC).")
        result.update(sac=sac, rate=integer(data.get("rate"), 40, 0))
    return result


def financial_year(day):
    start = day.year if day.month > 3 else day.year - 1
    return f"{start % 100:02}-{(start + 1) % 100:02}"


def serial(tx, day):
    """The next number in one unbroken series for the April to March year."""
    year = financial_year(day)
    counter = key(OWNERS, "business-serial-" + year)
    number = tx.get(counter, {"last": 0})["last"] + 1
    tx.put(counter, {"last": number})
    return f"AE/{year}/{number:04}"


def charges(price, profile, customer):
    """Split a price before tax. Half a paisa rounds up."""
    result = dict(price=price, rate=0, cgst=0, sgst=0, igst=0)
    if profile and profile["gstin"]:
        require(customer, "Add this clinic's billing details first.")
        rate = result["rate"] = profile["rate"]
        if profile["state"] == customer["state"]:
            result["cgst"] = result["sgst"] = (price * rate + 100) // 200
        else:
            result["igst"] = (price * rate + 50) // 100
    total = price + result["cgst"] + result["sgst"] + result["igst"]
    return total, result
