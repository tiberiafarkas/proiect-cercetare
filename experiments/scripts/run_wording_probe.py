"""Cross question and duplicate wording in a counterbalanced, text-only date task."""

from __future__ import annotations

import argparse
import csv
from itertools import product
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from cuebind.values import sample_values

QUESTIONS = {
    "nominal": "Care este data emiterii facturii?",
    "verbal": "Cand a fost emisa factura?",
}
DUPLICATES = {
    "nominal": "Data emiterii acestei facturi: {date}",
    "verbal": "Factura a fost emisa la data de {date}",
    "collision": "Marfa a fost livrata la data de {date}",
}
VARIANTS = ("original", "sub_meta", "sub_duplicate")


def probe_cases(bases: int):
    for base in range(bases):
        values = sample_values(902026 + base)
        original, replacement = values.issue, sample_values(903026 + base).issue
        if len({original, replacement, values.due}) != 3:
            raise ValueError(f"Dates must differ for base {base}")
        for duplicate, question, variant in product(DUPLICATES, QUESTIONS, VARIANTS):
            meta = replacement if variant == "sub_meta" else original
            other = replacement if variant == "sub_duplicate" else original
            receipt = (f"Factura nr. {values.invoice_number}\nData emiterii: {meta}\n"
                       f"Data scadentei: {values.due}\n{DUPLICATES[duplicate].format(date=other)}")
            yield base, duplicate, question, variant, receipt, original, replacement


def score_pairs(model_path: str, revision: str | None, cases, batch_size: int, threads: int):
    torch.set_num_threads(threads)
    tokenizer = AutoTokenizer.from_pretrained(model_path, revision=revision, local_files_only=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        model_path, revision=revision, local_files_only=True, torch_dtype=torch.float32).eval()
    option_tokens = [tokenizer.encode(letter, add_special_tokens=False) for letter in ("A", "B")]
    if any(len(tokens) != 1 for tokens in option_tokens):
        raise ValueError("Both answer labels must be single tokens")
    token_ids = [tokens[0] for tokens in option_tokens]
    cases = list(cases)
    for start in range(0, len(cases), batch_size):
        chunk = cases[start:start + batch_size]
        prompts = []
        for _, receipt, question, original, replacement in chunk:
            for first, second in [(original, replacement), (replacement, original)]:
                message = (f"{receipt}\n\n{question}\nA. {first}\nB. {second}\n"
                           "Raspunde doar cu A sau B.")
                prompt = tokenizer.apply_chat_template([{"role": "user", "content": message}],
                                                       tokenize=False, add_generation_prompt=True)
                for letter, token_id in zip(("A", "B"), token_ids):
                    if tokenizer.encode(prompt + letter, add_special_tokens=False) != [
                            *tokenizer.encode(prompt, add_special_tokens=False), token_id]:
                        raise ValueError("Answer token merges with the prompt boundary")
                prompts.append(prompt)
        inputs = tokenizer(prompts, return_tensors="pt", padding=True, add_special_tokens=False)
        with torch.inference_mode():
            logits = model(**inputs, use_cache=False, logits_to_keep=1).logits[:, -1, token_ids]
        for case, pair in zip(chunk, logits.reshape(-1, 2, 2).tolist()):
            original_first = pair[0][1] - pair[0][0]
            replacement_first = pair[1][0] - pair[1][1]
            yield (*case[0], original_first, replacement_first,
                   int(original_first + replacement_first > 0))


def run(model_path: str, revision: str | None, bases: int, batch_size: int, threads: int):
    cases = (((base, duplicate, question, variant), receipt, QUESTIONS[question], original, replacement)
             for base, duplicate, question, variant, receipt, original, replacement in probe_cases(bases))
    yield from score_pairs(model_path, revision, cases, batch_size, threads)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--bases", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if min(args.bases, args.batch_size, args.threads) < 1:
        parser.error("bases, batch size, and threads must be positive")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("base", "duplicate", "question", "variant", "edit_margin_original_first",
                         "edit_margin_replacement_first", "chose_replacement"))
        writer.writerows(run(args.model, args.revision, args.bases, args.batch_size, args.threads))
    temporary.replace(args.output)


if __name__ == "__main__":
    main()