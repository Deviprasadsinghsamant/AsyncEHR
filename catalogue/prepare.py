"""Build a local review snapshot using aggregate NHSBSA FOI-03775 data."""

import csv
import sys
from collections import Counter
from decimal import Decimal, DecimalException
from pathlib import Path


def aggregate(path):
    counts = Counter()
    excluded = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            try:
                count = Decimal(row["QUANTITY_X_ITEMS"]) / Decimal(
                    row["PRESCRIBED_QUANTITY"]
                )
                if count <= 0 or count != int(count):
                    excluded += 1
                    continue
            except DecimalException:
                excluded += 1
                continue
            name = row["BNF_PRESENTATION"].strip()
            if name and len(name) <= 100 and name[0].isalnum():
                counts[name] += int(count)
    print("Excluded unusable item ratios:", excluded)
    return sorted(counts.items(), key=lambda row: (-row[1], row[0]))[:200]


if __name__ == "__main__":
    entries = aggregate(Path(sys.argv[1]))
    assert len(entries) == 200 and len({x[0].casefold() for x in entries}) == 200
    with (
        Path(__file__)
        .with_name("review.csv")
        .open("w", newline="", encoding="utf8") as out
    ):
        writer = csv.writer(out)
        writer.writerow(["rank", "presentation", "estimated_items"])
        writer.writerows((i, name, total) for i, (name, total) in enumerate(entries, 1))
