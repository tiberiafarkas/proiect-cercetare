"""Matched label-only test with a competing payment cue and aligned controls."""

from __future__ import annotations

import argparse
import csv
from datetime import timedelta
from pathlib import Path

from cuebind.labels import LabelForm, labels_for
from cuebind.models import LLM_ID, LLM_REV
from cuebind.values import fmt_date, sample_values
from run_wording_probe import score_pairs

N_BASES = 96
QUESTIONS = (
    "Pana la ce data trebuie achitata factura?",
    "Cand trebuie efectuata plata pentru aceasta factura?",
)
ESTIMATES = ("Data estimata pentru plata", "Data obisnuita de plata")
GEOMETRY_BASES = 48


def cases(bases: int, *, english_interaction: bool = False):
    for base in range(bases):
        values = sample_values((72163590 if english_interaction else 29261213) + base)
        early = fmt_date(values.issue_date - timedelta(days=1 + base % 10))
        forms = (LabelForm.ND, LabelForm.EN) if english_interaction else LabelForm
        for form in forms:
            label = labels_for(form)["due_date"]
            for condition in ("aligned", "conflict"):
                target = values.due if condition == "aligned" else early
                distractor = early if condition == "aligned" else values.due
                rows = [f"{label}: {target}", f"{ESTIMATES[(base // 4) % 2]}: {values.due}"]
                if base % 2:
                    rows.reverse()
                receipt = "\n".join([f"Factura nr. {values.invoice_number}",
                                     f"Data emiterii: {values.issue}", *rows])
                if english_interaction:
                    for index, question in enumerate(QUESTIONS):
                        yield ((base, str(form), condition, f"P{index + 1}"), receipt, question, target, distractor)
                else:
                    yield ((base, str(form), condition), receipt, QUESTIONS[(base // 2) % 2], target, distractor)


def geometry_cases(bases: int):
    for base in range(bases):
        values = sample_values(75289203 + base)
        rival = fmt_date(values.due_date + timedelta(days=(1 + base % 9) * (1 if base % 2 else -1)))
        target_second = bool((base // 2) % 2)
        labels = ("Data livrării", "Data scadenței") if target_second else ("Data scadenței", "Data livrării")
        target_column = int(target_second)
        for condition in ("aligned", "conflict"):
            date_columns = (rival, values.due) if target_second else (values.due, rival)
            order = (0, 1) if condition == "aligned" else (1, 0)
            for mode in ("text", "boxes"):
                def token(text, column, row):
                    left = (75, 565)[column]
                    return f"{text} [{left},{row},{left + 175},{row + 25}]" if mode == "boxes" else text

                context = "Textul facturii:"
                if mode == "boxes":
                    context += " Caseta fiecarui element este [x1,y1,x2,y2] in coordonate de pagina."
                document = "\n".join((context, f"Factura nr. {values.invoice_number}",
                                      f"Data emiterii: {values.issue}",
                                      " | ".join(token(text, column, 130) for column, text in enumerate(labels)),
                                      " | ".join(token(date_columns[column], column, 180) for column in order)))
                yield ((base, mode, condition), document, QUESTIONS[(base // 4) % 2],
                       date_columns[target_column], date_columns[1 - target_column])


def column_cases(bases: int):
    for base in range(bases):
        values = sample_values(6128431 + base)
        alternatives = (values.due, fmt_date(values.due_date + timedelta(days=(1 + base % 8) * (1 if base % 2 else -1))))
        due_column = (base // 2) % 2
        labels = ("Scadență", "Livrare") if due_column == 0 else ("Livrare", "Scadență")
        date_columns = alternatives if due_column == 0 else alternatives[::-1]
        for condition, order in (("aligned", (0, 1)), ("conflict", (1, 0))):
            for mode in ("text", "boxes"):
                def token(text, column):
                    return f"{text} (x={250 + 500 * column})" if mode == "boxes" else text

                header = "Prima linie contine etichetele, iar a doua contine valorile."
                if mode == "boxes":
                    header += " Aceeasi coordonata x inseamna aceeasi coloana, indiferent de ordinea din text."
                document = "\n".join((header,
                                      " | ".join(token(text, column) for column, text in enumerate(labels)),
                                      " | ".join(token(date_columns[column], column) for column in order)))
                yield ((base, mode, condition), document, "Ce valoare corespunde etichetei Scadență?", *alternatives)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bases", type=int)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--geometry", action="store_true", help="Run the H1 box probe instead")
    modes.add_argument("--columns", action="store_true", help="Run the H1 explicit-x probe instead")
    modes.add_argument("--english-interaction", action="store_true", help="Cross question and label on new H2 stimuli")
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    spatial = args.geometry or args.columns
    if args.bases is None:
        args.bases = GEOMETRY_BASES if spatial or args.english_interaction else N_BASES
    if min(args.bases, args.batch_size, args.threads) < 1:
        parser.error("Options must be positive")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        factors = ("question",) if args.english_interaction else ()
        writer.writerow(("base", "mode" if spatial else "form", "condition", *factors,
                 "rival_margin_label_first", "rival_margin_rival_first", "chose_rival"))
        trials = (column_cases(args.bases) if args.columns else geometry_cases(args.bases) if args.geometry
              else cases(args.bases, english_interaction=args.english_interaction))
        for row in score_pairs(LLM_ID, LLM_REV, trials, args.batch_size, args.threads):
            writer.writerow(row)
            handle.flush()
    temporary.replace(args.output)


if __name__ == "__main__":
    main()