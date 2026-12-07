"""Invoice-level sensitivity analysis of the archived E3 substitution results."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from statistics import mean


def audit(rows: list[dict[str, str]]) -> dict:
    by_base = defaultdict(list)
    seen = set()
    for row in rows:
        key = (row["base_id"], row["paraphrase"])
        if key in seen:
            raise ValueError(f"Duplicate invoice and paraphrase: {key}")
        seen.add(key)
        by_base[row["base_id"]].append(row)

    groups = defaultdict(list)
    enrolled = defaultdict(int)
    for variants in by_base.values():
        kinds = {row["kind"] for row in variants}
        if len(kinds) != 1 or not kinds <= {"collision", "copy"}:
            raise ValueError(f"Unexpected duplicate kind: {kinds}")
        kind = kinds.pop()
        enrolled[kind] += 1
        eligible = [row for row in variants if row["original_category"] == "retains"
                    and row["cited"] in {"meta", "dup"}]
        if not eligible:
            continue
        differences = []
        for row in eligible:
            allowed = {"follows_edit", "retains", "other", "invalid"}
            if row["I1"] not in allowed or row["I2"] not in allowed:
                raise ValueError(f"Missing or invalid edit classification: {row['base_id']}")
            differences.append(int(row["I1"] == "follows_edit") - int(row["I2"] == "follows_edit"))
        groups[kind].append(mean(map(Fraction, differences)))

    collision, copy = groups["collision"], groups["copy"]
    if not collision or not copy:
        raise ValueError("Both duplicate kinds must have eligible invoices")
    observed = mean(collision) - mean(copy)
    pooled = collision + copy
    total = sum(pooled)
    contrasts = [abs(sum(group) / len(collision) - (total - sum(group)) / len(copy))
                 for group in combinations(pooled, len(collision))]
    extreme = sum(value >= abs(observed) for value in contrasts)
    return {
        "endpoint": "invoice mean of I1 minus I2 follow-edit indicators over eligible paraphrases",
        "groups": {kind: {"enrolled": enrolled[kind], "eligible": len(values),
                          "mean_delta": float(mean(values)),
                          "positive": sum(value > 0 for value in values),
                          "zero": sum(value == 0 for value in values),
                          "negative": sum(value < 0 for value in values)}
                   for kind, values in groups.items()},
        "collision_minus_copy": float(observed),
        "exchangeability_sensitivity": {"extreme": extreme, "allocations": len(contrasts),
                                        "two_sided_p": extreme / len(contrasts)},
    }


def fixed_regions(scored: list[dict], citations: list[dict]) -> dict:
    by_query = defaultdict(dict)
    for row in scored:
        key = (row["base_id"], row["paraphrase"])
        by_query[key][row["variant"]] = row["category"]

    grouped = defaultdict(lambda: defaultdict(list))
    for row in citations:
        base, paraphrase, kind = row["base_id"], row["paraphrase"], row["kind"]
        categories = by_query[base, paraphrase]
        if categories["original"] != "retains":
            continue
        outcomes = tuple(int(categories[variant] == "follows_edit") for variant in ("sub_meta", "sub_dup"))
        grouped[kind, "all_correct"][base].append(outcomes)
        if row["cited"] not in {"meta", "dup"}:
            grouped[kind, "without_citation"][base].append(outcomes)

    result = defaultdict(dict)
    for (kind, subset), bases in grouped.items():
        per_base = [tuple(map(mean, zip(*answers))) for answers in bases.values()]
        meta, duplicate = map(mean, zip(*per_base))
        result[kind][subset] = {"bases": len(bases), "queries": sum(map(len, bases.values())),
                                "metadata_follow": meta, "duplicate_follow": duplicate,
                                "metadata_minus_duplicate": mean(left - right for left, right in per_base)}
    return dict(result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    default = Path(__file__).resolve().parents[1] / "runs/pilot/analysis/e3_per_query.csv"
    parser.add_argument("input", type=Path, nargs="?", default=default)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--raw", type=Path)
    args = parser.parse_args()
    if bool(args.manifest) != bool(args.raw):
        parser.error("--manifest and --raw must be supplied together")
    with args.input.open(encoding="utf-8", newline="") as handle:
        result = audit(list(csv.DictReader(handle)))
    if args.manifest:
        from cuebind.e3_analysis import per_query, score

        scored = score(args.manifest, args.raw)
        citations = per_query(scored).to_dict("records")
        if audit(citations) != result:
            parser.error("Rescored raw predictions do not match the archived eligible audit")
        result["fixed_region_sensitivity"] = fixed_regions(scored.to_dict("records"), citations)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()