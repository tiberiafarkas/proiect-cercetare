import json
from importlib import import_module
from itertools import product
from pathlib import Path

import pytest


@pytest.fixture
def research_module(monkeypatch):
    monkeypatch.syspath_prepend(Path(__file__).resolve().parents[1] / "scripts")
    return import_module


def test_cord_distinguishes_other_fields_and_regions(research_module):
    cord = research_module("audit_cord_totals")

    def line(category, x, value):
        return {"category": category, "words": [
            {"text": "label", "quad": {"x1": 0}, "is_key": 1},
            {"text": value, "quad": {"x1": x}, "is_key": 0},
        ]}

    annotation = {"gt_parse": {"total": {"total_price": "Rp 1.200"}}, "valid_line": [
        line(cord.TOTAL, 20, "1.200"),
        line(cord.TOTAL, 20, "1.200"),
        line("total.cashprice", 40, "Rp. 1.200"),
        line("menu.price", 60, "1,200"),
    ]}
    assert cord.audit_receipt(annotation) == ("eligible", {"total.cashprice"}, False, True)
    annotation["valid_line"].append(line(cord.TOTAL, 80, "1.200"))
    assert cord.audit_receipt(annotation) == ("eligible", {"total.cashprice"}, True, True)


def test_e3_averages_within_invoice_before_group_means(research_module):
    audit = research_module("audit_e3_pairs").audit

    def prediction(base, kind, paraphrase, first, second, cited="meta"):
        return {"base_id": base, "kind": kind, "paraphrase": paraphrase, "original_category": "retains",
                "cited": cited, "I1": first, "I2": second}

    rows = [prediction("collision", "collision", "P1", "follows_edit", "retains"),
            prediction("collision", "collision", "P2", "retains", "retains"),
            prediction("copy1", "copy", "P1", "retains", "follows_edit"),
            prediction("copy2", "copy", "P1", "retains", "retains"),
            prediction("copy3", "copy", "P1", "", "", cited="none")]
    result = audit(rows)
    assert result["groups"]["copy"]["enrolled"] == 3
    assert result["groups"]["copy"]["eligible"] == 2
    assert result["groups"]["collision"]["mean_delta"] == 0.5
    assert result["collision_minus_copy"] == 1.0
    assert result["exchangeability_sensitivity"]["two_sided_p"] == 2 / 3
    with pytest.raises(ValueError, match="Duplicate invoice"):
        audit(rows + rows[:1])


def test_wording_uses_counterbalanced_choice_and_requires_complete_cells(research_module):
    summaries = research_module("summarize_followups")
    rows = []
    for duplicate, question, variant in product(("nominal", "verbal", "collision"),
                                                ("nominal", "verbal"),
                                                ("original", "sub_meta", "sub_duplicate")):
        follow = duplicate == question
        choose = variant == ("sub_duplicate" if follow else "sub_meta")
        rows.append({"base": "0", "duplicate": duplicate, "question": question, "variant": variant,
                     "edit_margin_original_first": "-2", "edit_margin_replacement_first": "3" if choose else "1",
                     "chose_replacement": str(int(choose))})
    result = summaries.wording(rows)
    assert result["original_correct"] == 6
    assert result["order_disagreements"] == 18
    assert result["duplicate_follow"]["collision"]["verbal"] == 0
    assert result["matched_minus_unmatched_copy"]["mean_difference"] == 1
    assert result["copy_controls_correct_bases"] == 1
    with pytest.raises(ValueError, match="Incomplete crossed design"):
        summaries.wording(rows[:-1])


def test_fixed_regions_use_queries_without_a_valid_citation(research_module):
    fixed_regions = research_module("audit_e3_pairs").fixed_regions
    citations = [{"base_id": "base", "kind": "copy", "paraphrase": question, "cited": citation}
                 for question, citation in (("P1", "meta"), ("P2", "none"))]
    scored = [{"base_id": "base", "paraphrase": question, "variant": variant,
               "category": "follows_edit" if (question, variant) == ("P2", "sub_dup") else "retains"}
              for question, variant in product(("P1", "P2"), ("original", "sub_meta", "sub_dup"))]
    result = fixed_regions(scored, citations)["copy"]
    assert result["all_correct"]["metadata_minus_duplicate"] == -0.5
    assert result["without_citation"]["metadata_minus_duplicate"] == -1


def test_confirmation_decision_separates_equivalence_from_low_power(research_module):
    paired_effect = research_module("score_confirmations").paired_effect
    assert paired_effect([0] * 96)["meaningful_increase"] == "no"
    assert paired_effect([1] * 60 + [0] * 36)["meaningful_increase"] == "yes"
    assert paired_effect([1] * 10 + [0] * 86)["meaningful_increase"] == "unresolved"


def test_confirmation_geometry_reverses_serialization_not_value_boxes(research_module):
    runner = research_module("run_label_confirmation")
    for cases in (runner.geometry_cases, runner.column_cases):
        variants = {key: (document.splitlines()[-1], target, rival)
                    for key, document, _, target, rival in cases(4)}
        for base in range(4):
            aligned, conflict = (variants[base, "boxes", condition] for condition in ("aligned", "conflict"))
            assert aligned[1:] == conflict[1:]
            assert aligned[0].split(" | ") == conflict[0].split(" | ")[::-1]


def test_english_interaction_requires_opposite_effects_on_same_bases(research_module):
    score = research_module("score_confirmations").english_interaction
    rows = []
    for base, form, condition, question in product(range(48), ("ND", "EN"),
                                                    ("aligned", "conflict"), ("P1", "P2")):
        choice = int(condition == "conflict" and (form == "EN") == (question == "P1"))
        rows.append({"base": base, "form": form, "condition": condition, "question": question, "chose_rival": choice,
                     "rival_margin_label_first": 2 * choice - 1, "rival_margin_rival_first": 2 * choice - 1})
    result = score(rows)
    assert result["reversal_replicated"]
    assert result["both_wordings_meaningful_increase"] == "no"
    with pytest.raises(ValueError, match="Incomplete"):
        score(rows[:-1])


def test_visual_confirmation_requires_a_control_specific_effect(research_module):
    visual = research_module("score_confirmations").visual
    rows = []
    for base, variant in product(range(5), ("original", "meta", "copy", "unrelated")):
        raw = json.dumps({"answer": "02.01.2026" if variant == "copy" else "01.01.2026",
                          "bbox_2d": [10, 10, 40, 20]})
        rows.append({"base": base, "variant": variant, "original": "01.01.2026", "new_date": "02.01.2026",
                     "boxes": {"meta": [10, 10, 40, 20], "copy": [10, 40, 40, 50]}, "raw_output": raw,
                     "resized_image": [100, 100], "width": 100, "height": 100,
                     "template": f"template-{base % 2}", "verbal_copy": False, "paraphrase": "P1"})
    result = visual(rows, expected_bases=5)
    assert result["counts"]["follow_other"] == result["counts"]["eligible"] == 5
    assert result["by_template"]["template-0"]["eligible"] == 3
    assert result["one_sided_p_other_vs_unrelated"] == 1 / 32
    assert result["h3_replicated"]
    for row in rows:
        if row["variant"] == "unrelated":
            row["raw_output"] = json.dumps({"answer": "02.01.2026"})
    assert not visual(rows, expected_bases=5)["h3_replicated"]