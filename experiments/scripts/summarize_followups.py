"""Summarize paired pilot checks and the crossed wording probe."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from itertools import product
from math import comb
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1] / "runs"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def sign_summary(differences) -> dict:
    differences = list(differences)
    positive = sum(delta > 0 for delta in differences)
    negative = sum(delta < 0 for delta in differences)
    nonzero = positive + negative
    tail = sum(comb(nonzero, count) for count in range(min(positive, negative) + 1))
    return {"mean_difference": mean(differences), "positive": positive, "negative": negative,
            "ties": len(differences) - nonzero, "two_sided_sign_p": min(1.0, 2 * tail / 2**nonzero)}


def c2(rows: list[dict[str, str]]) -> dict:
    grouped = defaultdict(dict)
    for row in rows:
        if row["conflict"] == "C2" and row["condition_model"] in {"F1", "F2", "F4"}:
            key = tuple(row[field] for field in ("condition", "base_id", "label_form", "paraphrase"))
            model = row["condition_model"]
            if model in grouped[key]:
                raise ValueError(f"Duplicate C2 prediction: {key}, {model}")
            grouped[key][model] = row
    per_base = defaultdict(list)
    for (condition, base, _, _), model_rows in grouped.items():
        if condition == "conflict":
            per_base[base].append(tuple(int(model_rows[model]["category"] == "A")
                                        for model in ("F1", "F2", "F4")))
    if len(per_base) != 5 or {len(pairs) for pairs in per_base.values()} != {8}:
        raise ValueError("Expected five C2 bases with eight paired conflict queries each")
    effects = [tuple(map(mean, zip(*pairs))) for pairs in per_base.values()]
    return {"bases": len(effects), "cue_a_over_all": dict(zip(("F1", "F2", "F4"), map(mean, zip(*effects)))),
            "F2_minus_F1": sign_summary(f2 - f1 for f1, f2, _ in effects),
            "F4_minus_F1": sign_summary(f4 - f1 for f1, _, f4 in effects)}


def label_forms(rows: list[dict[str, str]]) -> dict:
    forms = ("RO", "ND", "AB", "EN")
    result = {}
    for model in ("F1", "F2", "F4"):
        bases = defaultdict(dict)
        for row in rows:
            if (row["condition_model"] == model and row["condition"] == "conflict"
                    and row["conflict"] in {"C1", "C4"}):
                key = (row["label_form"], row["paraphrase"])
                outputs = bases[row["base_id"]]
                if key in outputs:
                    raise ValueError(f"Duplicate label form prediction: {row['base_id']}, {key}")
                outputs[key] = row["category"]
        expected = set(product(forms, ("P1", "P2")))
        if len(bases) != 10 or any(outputs.keys() != expected for outputs in bases.values()):
            raise ValueError("Expected ten C1/C4 bases per model with all forms and paraphrases")
        counts = {form: [sum(outputs[form, question] == "A" for question in ("P1", "P2"))
                         for outputs in bases.values()] for form in forms}
        result[model] = {"bases": len(bases), "queries_per_form": len(bases) * 2,
                         "a_counts": {form: sum(values) for form, values in counts.items()},
                         "decisive_counts": {form: sum(outputs[form, question] in {"A", "B"}
                                                       for outputs in bases.values() for question in ("P1", "P2"))
                                             for form in forms},
                         "ND_minus_AB": sign_summary((nd - ab) / 2 for nd, ab in zip(counts["ND"], counts["AB"])),
                         "ND_minus_EN": sign_summary((nd - en) / 2 for nd, en in zip(counts["ND"], counts["EN"]))}
    return result


def sroie(rows: list[dict[str, str]]) -> dict:
    eligible = [row for row in rows if row["original_correct"] == "True"
                and row["cited"].startswith("i") and row["cited"][1:].isdigit()]
    keys = ("mask_cited", "mask_all", "mask_random")
    if any(row[key] not in {"True", "False"} for row in eligible for key in keys):
        raise ValueError("Missing paired SROIE outcome")
    counts = {key: sum(row[key] == "True" for row in eligible) for key in keys}
    return {"receipts": len(eligible), "retained": counts,
            "cited_minus_all": sign_summary(int(row["mask_cited"] == "True") - int(row["mask_all"] == "True")
                                            for row in eligible)}


def wording(rows: list[dict[str, str]]) -> dict:
    duplicates = ("nominal", "verbal", "collision")
    questions = ("nominal", "verbal")
    variants = ("original", "sub_meta", "sub_duplicate")
    expected = set(product(duplicates, questions, variants))
    bases = defaultdict(dict)
    disagreements = 0
    for row in rows:
        key = (row["duplicate"], row["question"], row["variant"])
        values = bases[row["base"]]
        chosen = int(row["chose_replacement"])
        margins = [float(row[f"edit_margin_{order}_first"]) for order in ("original", "replacement")]
        if key in values or chosen != int(sum(margins) > 0):
            raise ValueError(f"Duplicate or inconsistent wording prediction: {row}")
        disagreements += (margins[0] > 0) != (margins[1] > 0)
        values[key] = chosen
    if not bases or any(values.keys() != expected for values in bases.values()):
        raise ValueError("Incomplete crossed design")

    def duplicate_choice(values, duplicate, question):
        return (1 - values[duplicate, question, "sub_meta"] + values[duplicate, question, "sub_duplicate"]) / 2

    effects = [{(duplicate, question): duplicate_choice(values, duplicate, question)
                for duplicate, question in product(duplicates, questions)} for values in bases.values()]
    interactions = [(effect["nominal", "nominal"] + effect["verbal", "verbal"]
                     - effect["nominal", "verbal"] - effect["verbal", "nominal"]) / 2 for effect in effects]
    competent = [interaction for values, interaction in zip(bases.values(), interactions)
                 if all(values[duplicate, question, "original"] == 0
                        for duplicate, question in product(("nominal", "verbal"), questions))]
    return {"bases": len(bases), "original_correct": sum(1 - values[duplicate, question, "original"]
                                                         for values in bases.values()
                                                         for duplicate, question in product(duplicates, questions)),
            "original_trials": len(bases) * len(duplicates) * len(questions),
            "order_disagreements": disagreements, "order_pairs": len(rows),
            "duplicate_follow": {duplicate: {question: mean(effect[duplicate, question] for effect in effects)
                                             for question in questions} for duplicate in duplicates},
            "matched_minus_unmatched_copy": sign_summary(interactions),
            "copy_controls_correct_bases": len(competent),
            "matched_minus_unmatched_copy_controls_correct": sign_summary(competent) if competent else None}


def main() -> None:
    followups = ROOT / "lab9_12"
    pilot = read_csv(ROOT / "pilot/analysis/e2_scored.csv")
    result = {"c2": c2(pilot), "label_forms_c1_c4": label_forms(pilot),
              "sroie_paired": sroie(read_csv(ROOT / "sroie/analysis/removal_scored.csv")),
              "wording": {model: wording(read_csv(followups / f"wording_{model}.csv"))
                          for model in ("qwen", "smollm2")}}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()