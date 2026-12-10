"""Count repeated annotated total strings on the official CORD v2 test split."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

TOTAL = "total.total_price"
REVISION = "7f0115a4b758a71d6473b8d085751692da2fef98"
TEST_SHA256 = "51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7"


def printed_amount(text: str) -> str | None:
    text = "".join(unicodedata.normalize("NFKC", text).casefold().split())
    text = re.sub(r"^rp\.?", "", text)
    return text if re.fullmatch(r"[0-9]+(?:[.,][0-9]+)*", text) else None


def audit_receipt(annotation: dict) -> tuple[str, set[str], bool, bool]:
    totals = annotation["gt_parse"].get("total", {})
    gold = printed_amount(totals.get("total_price", "")) if isinstance(totals, dict) else None
    if gold is None:
        return "missing_or_unparseable_gold", set(), False, False

    occurrences = defaultdict(set)
    for line in annotation["valid_line"]:
        words = [word for word in line["words"] if not word["is_key"]]
        if printed_amount(" ".join(word["text"] for word in words)) == gold:
            location = tuple(sorted(tuple(sorted(word["quad"].items())) for word in words))
            occurrences[location].add(line["category"])

    total_locations = [labels for labels in occurrences.values() if TOTAL in labels]
    if not total_locations:
        return "no_matching_total_annotation", set(), False, False
    other = {label for labels in occurrences.values() if TOTAL not in labels for label in labels}
    return "eligible", other, len(total_locations) > 1, len(occurrences) > 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--rows", type=Path, help="Optional anonymized per-receipt outcomes")
    args = parser.parse_args()
    with args.input.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != TEST_SHA256:
            parser.error("Input does not match the pinned CORD v2 test Parquet SHA-256")
    ground_truth = pq.read_table(args.input, columns=["ground_truth"])["ground_truth"]
    counts = Counter()
    categories = Counter()
    rows = []
    for index, value in enumerate(ground_truth):
        status, other, same, repeated = audit_receipt(json.loads(value.as_py()))
        counts[status] += 1
        counts["repeated"] += repeated
        counts["other_field"] += bool(other)
        counts["same_category"] += same
        counts["both"] += same and bool(other)
        categories.update(other)
        rows.append((index, status, int(repeated), int(same), ";".join(sorted(other))))
    if args.rows:
        with args.rows.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(("test_row", "status", "repeated", "same_category_repeat", "other_field_categories"))
            writer.writerows(rows)
    print(json.dumps({"revision": REVISION, "sha256": TEST_SHA256, "receipts": len(rows),
                      "counts": dict(sorted(counts.items())),
                      "other_categories_by_receipt": dict(sorted(categories.items()))}, indent=2))


if __name__ == "__main__":
    main()