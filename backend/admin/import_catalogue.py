"""Add only pending, non-prescribable medicines to this clinic. No patient access."""

import argparse
import csv
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from backend.clinical.records import Batch, catalogue, store_catalogue
from backend.infrastructure.storage import CloudStore

SOURCE = "NHSBSA FOI-03775"
FILE = Path(__file__).resolve().parents[2] / "catalogue" / "review.csv"


def entries():
    with FILE.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 200 or len({r["presentation"].casefold() for r in rows}) != 200:
        raise ValueError("Expected 200 unique presentations")
    for i, row in enumerate(rows, 1):
        name = row["presentation"]
        if not (
            name and name[0].isalnum() and len(name) <= 100 and i == int(row["rank"])
        ):
            raise ValueError("Invalid review entry")
        yield dict(
            id=uuid5(NAMESPACE_URL, SOURCE + "/" + name).hex,
            name=name,
            form="",
            strength="",
            ingredient="",
            alias="",
            route="",
            author="reference-import",
            active=False,
            pending=True,
            source=SOURCE,
            rank=i,
            items=int(row["estimated_items"]),
        )


def import_pending(store, commit=False):
    incoming = list(entries())

    def update(get, put):
        tx = Batch(get)
        catalog = catalogue(tx)
        ids = {x["id"] for x in catalog["medicines"]}
        names = {x["name"].casefold() for x in catalog["medicines"]}
        add = [
            x
            for x in incoming
            if x["id"] not in ids and x["name"].casefold() not in names
        ]
        if add and commit:
            catalog["medicines"].extend(add)
            catalog["version"] += 1
            store_catalogue(tx, catalog)
            tx.put(
                "audit-" + uuid5(NAMESPACE_URL, SOURCE + str(catalog["version"])).hex,
                dict(
                    action="import-pending",
                    source=SOURCE,
                    count=len(add),
                    version=catalog["version"],
                ),
            )
            tx.flush(put)
        return len(add)

    count = store.run(update)
    summary = store.run(lambda get, put: catalogue(Batch(get))["medicines"])
    return dict(
        added=count if commit else 0,
        would_add=0 if commit else count,
        pending=sum(
            bool(x.get("pending") and not x["active"] and x.get("source") == SOURCE)
            for x in summary
        ),
        active_from_source=sum(
            bool(x.get("source") == SOURCE and x["active"]) for x in summary
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit", action="store_true")
    args = parser.parse_args()
    print(import_pending(CloudStore("asyncclinicehr", "asyncbros"), args.commit))
