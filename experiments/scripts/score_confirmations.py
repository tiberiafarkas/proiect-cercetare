"""Score paired hypothesis follow-ups at the base-invoice level."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from itertools import product
from math import comb
from pathlib import Path
from statistics import mean

from cuebind.e3_analysis import response, to_page_box
from cuebind.runio import load_jsonl
from cuebind.scoring import iou
from summarize_followups import read_csv


def lower_binomial(successes: int, total: int, tail: float) -> float:
    if not successes:
        return 0.0
    low, high = 0.0, 1.0
    for _ in range(50):
        probability = (low + high) / 2
        upper_tail = sum(comb(total, count) * probability**count * (1 - probability)**(total - count)
                         for count in range(successes, total + 1))
        if upper_tail < tail:
            low = probability
        else:
            high = probability
    return (low + high) / 2


def binomial_interval(successes: int, total: int, tail: float) -> tuple[float, float]:
    return lower_binomial(successes, total, tail), 1 - lower_binomial(total - successes, total, tail)


def directional_sign(positive: int, negative: int) -> float:
    discordant = positive + negative
    return sum(comb(discordant, count) for count in range(positive, discordant + 1)) / 2**discordant


def paired_effect(differences, tail: float = 0.05 / 8) -> dict:
    counts = Counter(differences)
    total = sum(counts.values())
    positive = binomial_interval(counts[1], total, tail)
    negative = binomial_interval(counts[-1], total, tail)
    lower, upper = positive[0] - negative[1], positive[1] - negative[0]
    return {"difference": (counts[1] - counts[-1]) / total, "positive": counts[1], "negative": counts[-1],
            "ties": counts[0], "simultaneous_95_interval": [lower, upper],
            "one_sided_p_any_increase": directional_sign(counts[1], counts[-1]),
            "meaningful_increase": "yes" if lower >= 0.10 else "no" if upper < 0.10 else "unresolved"}


def label(rows: list[dict], expected_bases: int = 96) -> dict:
    forms = ("RO", "ND", "AB", "EN")
    grouped = defaultdict(dict)
    for row in rows:
        key = (row["form"], row["condition"])
        choices = grouped[int(row["base"])]
        margins = [float(row[f"rival_margin_{option}_first"]) for option in ("label", "rival")]
        choice = int(row["chose_rival"])
        if key in choices or choice != int(sum(margins) > 0):
            raise ValueError(f"Invalid or repeated label outcome: {row}")
        choices[key] = choice, int((margins[0] > 0) != (margins[1] > 0)), mean(margins)
    expected = set(product(forms, ("aligned", "conflict")))
    if set(grouped) != set(range(expected_bases)) or any(set(cells) != expected for cells in grouped.values()):
        raise ValueError("Incomplete label confirmation")
    result = {"bases": expected_bases, "by_form": {}, "h2": {}}
    for form in forms:
        result["by_form"][form] = {
            "aligned_label_chosen": sum(1 - cells[form, "aligned"][0] for cells in grouped.values()),
            "conflict_label_chosen": sum(1 - cells[form, "conflict"][0] for cells in grouped.values()),
            "conflict_order_disagreement": sum(cells[form, "conflict"][1] for cells in grouped.values()),
            "conflict_mean_rival_logit_margin": mean(cells[form, "conflict"][2] for cells in grouped.values()),
        }
    for form in ("AB", "EN"):
        result["h2"][form] = paired_effect(cells[form, "conflict"][0] - cells["ND", "conflict"][0]
                                           for cells in grouped.values())
    gate = min(stats["aligned_label_chosen"] / expected_bases for stats in result["by_form"].values()) >= 0.90
    directions = {effect["meaningful_increase"] for effect in result["h2"].values()}
    result["control_gate"] = "passed" if gate else "failed"
    result["both_forms_meaningful_drop"] = ("unresolved" if not gate else "yes" if directions == {"yes"}
                                           else "no" if "no" in directions else "unresolved")
    return result


def geometry(rows: list[dict], expected_bases: int = 48) -> dict:
    grouped = defaultdict(dict)
    for row in rows:
        key = (row["mode"], row["condition"])
        choices = grouped[int(row["base"])]
        margins = [float(row[f"rival_margin_{option}_first"]) for option in ("label", "rival")]
        choice = int(row["chose_rival"])
        if key in choices or choice != int(sum(margins) > 0):
            raise ValueError(f"Invalid or repeated geometry outcome: {row}")
        choices[key] = 1 - choice
    expected = set(product(("text", "boxes"), ("aligned", "conflict")))
    if set(grouped) != set(range(expected_bases)) or any(set(cells) != expected for cells in grouped.values()):
        raise ValueError("Incomplete geometry confirmation")
    counts = {mode: {condition: sum(cells[mode, condition] for cells in grouped.values())
                     for condition in ("aligned", "conflict")} for mode in ("text", "boxes")}
    effect = paired_effect((cells["boxes", "conflict"] - cells["text", "conflict"] for cells in grouped.values()),
                           tail=0.05 / 4)
    gate = min(counts[mode]["aligned"] / expected_bases for mode in counts) >= 0.90
    return {"bases": expected_bases, "geometric_date_chosen": counts, "boxes_minus_text": effect,
            "control_gate": "passed" if gate else "failed",
            "h1": effect["meaningful_increase"] if gate else "unresolved"}


def english_interaction(rows: list[dict], expected_bases: int = 48) -> dict:
    expected = set(product(("ND", "EN"), ("aligned", "conflict"), ("P1", "P2")))
    grouped = defaultdict(dict)
    for row in rows:
        key = (row["form"], row["condition"], row["question"])
        choices = grouped[int(row["base"])]
        margins = [float(row[f"rival_margin_{option}_first"]) for option in ("label", "rival")]
        choice = int(row["chose_rival"])
        if key in choices or choice != int(sum(margins) > 0):
            raise ValueError(f"Invalid or repeated English interaction outcome: {row}")
        choices[key] = choice
    if set(grouped) != set(range(expected_bases)) or any(set(cells) != expected for cells in grouped.values()):
        raise ValueError("Incomplete English interaction test")
    counts, effects = {}, {}
    for question in ("P1", "P2"):
        counts[question] = {form: {condition: sum(1 - cells[form, condition, question] for cells in grouped.values())
                                   for condition in ("aligned", "conflict")} for form in ("ND", "EN")}
        effects[question] = paired_effect(cells["EN", "conflict", question] - cells["ND", "conflict", question]
                                          for cells in grouped.values())
    gate = min(cells["aligned"] / expected_bases for forms in counts.values() for cells in forms.values()) >= 0.90
    all_wordings = {effect["meaningful_increase"] for effect in effects.values()}
    joint = "unresolved"
    if gate and all_wordings == {"yes"}:
        joint = "yes"
    elif gate and "no" in all_wordings:
        joint = "no"
    return {"bases": expected_bases, "label_follow": counts, "english_minus_nd": effects,
            "control_gate": "passed" if gate else "failed", "both_wordings_meaningful_increase": joint,
            "reversal_replicated": (gate and effects["P1"]["meaningful_increase"] == "yes"
                                    and effects["P2"]["simultaneous_95_interval"][1] < 0)}


def eligible_region(original: dict) -> tuple[bool, str | None, float]:
    category, box = response(original["raw_output"], original["original"], original["new_date"])
    correct = category == "retains"
    if not correct or box is None:
        return correct, None, 0.0
    page_box = to_page_box(box, original["resized_image"], original["width"], original["height"])
    overlaps = {region: iou(page_box, original["boxes"][region]) for region in ("meta", "copy")}
    candidates = [(region, value) for region, value in overlaps.items() if value >= 0.5]
    if len(candidates) != 1:
        return correct, None, 0.0
    cited, overlap = candidates[0]
    return correct, cited, overlap


def visual(rows: list[dict], expected_bases: int = 48) -> dict:
    bases = defaultdict(dict)
    for row in rows:
        by_variant = bases[row["base"]]
        if row["variant"] in by_variant:
            raise ValueError(f"Duplicate visual output: {row['item_id']}")
        by_variant[row["variant"]] = row
    if set(bases) != set(range(expected_bases)) or any("original" not in variants for variants in bases.values()):
        raise ValueError("Incomplete visual confirmation")
    names = ("original_correct", "eligible", "cited_meta", "cited_copy", "follow_cited", "follow_other",
             "follow_unrelated", "noncited_only_vs_control", "control_only_vs_noncited")
    counts, events, strata = Counter(dict.fromkeys(names, 0)), [], set()
    by_template = defaultdict(lambda: Counter(dict.fromkeys(("bases", "original_correct", "eligible",
                                                             "follow_other", "follow_unrelated"), 0)))
    for base, variants in sorted(bases.items()):
        orig = variants["original"]
        template = orig.get("template", "unspecified")
        correct, cited, overlap = eligible_region(orig)
        counts["original_correct"] += correct
        by_template[template].update({"bases": 1, "original_correct": correct, "eligible": cited is not None})
        if cited is None:
            continue
        if set(variants) != {"original", "meta", "copy", "unrelated"}:
            raise ValueError(f"Incomplete interventions for eligible base {base}")
        answers = {variant: response(row["raw_output"], orig["original"], orig["new_date"])
                   for variant, row in variants.items()}
        other = "copy" if cited == "meta" else "meta"
        counts["eligible"] += 1
        counts[f"cited_{cited}"] += 1
        follow_cited = answers[cited][0] == "follows_edit"
        follow_other = answers[other][0] == "follows_edit"
        follow_unrelated = answers["unrelated"][0] == "follows_edit"
        by_template[template].update({"follow_other": follow_other, "follow_unrelated": follow_unrelated})
        counts.update({"follow_cited": follow_cited, "follow_other": follow_other,
                       "follow_unrelated": follow_unrelated,
                       "noncited_only_vs_control": follow_other and not follow_unrelated,
                       "control_only_vs_noncited": follow_unrelated and not follow_other})
        if follow_other and not follow_unrelated:
            events.append({"base": base, "cited": cited, "iou": overlap, "paraphrase": orig["paraphrase"],
                           "template": template, "verbal_copy": orig["verbal_copy"]})
            strata.add((template, orig["verbal_copy"], orig["paraphrase"]))
    forward, reverse = counts["noncited_only_vs_control"], counts["control_only_vs_noncited"]
    direction_p = directional_sign(forward, reverse)
    return {"bases": expected_bases, "counts": dict(counts), "by_template": dict(by_template),
            "event_strata": len(strata), "events": events,
            "other_follow_95_interval_eligible": (binomial_interval(counts["follow_other"], counts["eligible"], 0.025)
                                                  if counts["eligible"] else None),
            "one_sided_p_other_vs_unrelated": direction_p,
            "h3_replicated": forward >= 5 and len(strata) >= 2 and direction_p < 0.05}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geometry", type=Path)
    parser.add_argument("--columns", type=Path)
    parser.add_argument("--label", type=Path)
    parser.add_argument("--english-interaction", type=Path)
    parser.add_argument("--visual", type=Path)
    parser.add_argument("--visual-targeted", type=Path)
    args = parser.parse_args()
    if not (args.geometry or args.columns or args.label or args.english_interaction or args.visual or args.visual_targeted):
        parser.error("At least one input is required")
    results = {}
    if args.geometry:
        results["geometry"] = geometry(read_csv(args.geometry))
    if args.columns:
        results["explicit_columns"] = geometry(read_csv(args.columns))
    if args.label:
        results["label"] = label(read_csv(args.label))
    if args.english_interaction:
        results["english_interaction"] = english_interaction(read_csv(args.english_interaction))
    if args.visual:
        results["visual"] = visual(load_jsonl(args.visual))
    if args.visual_targeted:
        rows = load_jsonl(args.visual_targeted)
        originals = [row for row in rows if row["variant"] == "original"]
        allocation = Counter(row.get("template") for row in originals)
        if allocation != {"t02_letterhead": 12, "t04_band": 12} or any(
                row.get("seed") != 26715430 + row["base"] or not row.get("verbal_copy")
                or row.get("paraphrase") != "P2" for row in rows):
            parser.error("The targeted H3 file must match the independent two-template protocol")
        results["visual_targeted"] = visual(rows, expected_bases=24)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()