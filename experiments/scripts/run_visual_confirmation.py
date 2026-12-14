"""Replicate E3 on fresh invoices with independent dates and balanced wording."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from PIL import Image

from cuebind.e3 import DuplicateKind, Variant, build_html, diff_is_confined, instance_boxes, substitute_date
from cuebind.generator import DEV_TEMPLATES
from cuebind.models import ANSWER_AND_BOX, VLM_ID, VLM_REV, VisionModel
from cuebind.render import Renderer
from cuebind.runio import load_jsonl
from cuebind.values import sample_values
from score_confirmations import eligible_region

N_BASES = 48
TARGETED_BASES = 24
QUESTIONS = ("Care este data emiterii acestei facturi?", "Când a fost emisă această factură?")
VARIANTS = {"original": Variant.ORIGINAL, "meta": Variant.SUB_META,
            "copy": Variant.SUB_DUP, "unrelated": Variant.SUB_UNRELATED}


def render(renderer, directory: Path, base: int, edit: str, original: dict | None = None, *, targeted: bool = False):
    seed = (26715430 if targeted else 81386712) + base
    values = sample_values(seed)
    replacement = substitute_date(values, base)
    templates = ("t02_letterhead", "t04_band") if targeted else DEV_TEMPLATES
    template = templates[base % len(templates)]
    verbal = targeted or bool((base // 4) % 2)
    question = 1 if targeted else (base // 8) % 2
    footer = "Factura a fost emisă la data de " if verbal else "Data de emitere a facturii: "
    item_id = f"visual-{base:03d}-{edit}"
    target = directory / f"{item_id}.png"
    page = renderer.render(build_html(template, seed, DuplicateKind.COPY, VARIANTS[edit], replacement,
                                     copy_label=footer), target)
    regions = instance_boxes([asdict(word) for word in page.words])
    boxes = {"meta": regions["meta"], "copy": regions["dup"], "unrelated": regions["unrelated"]}
    if original:
        anchor = directory / f"{original['item_id']}.png"
        if not anchor.exists():
            render(renderer, directory, base, "original", targeted=targeted)
        before, after = original["boxes"][edit], boxes[edit]
        bounds = [min(before[0], after[0]), min(before[1], after[1]),
                  max(before[2], after[2]), max(before[3], after[3])]
        others_fixed = all(boxes[region] == original["boxes"][region] for region in boxes if region != edit)
        if not others_fixed or not diff_is_confined(anchor, target, [bounds], margin=4.0):
            raise ValueError(f"Edit outside its intended region: {item_id}")
    return {"item_id": item_id, "base": base, "variant": edit, "paraphrase": f"P{question + 1}",
            "copy_first": False, "verbal_copy": verbal, "template": template, "seed": seed,
            "original": values.issue, "new_date": replacement, "boxes": boxes if original is None else original["boxes"],
            "width": page.width, "height": page.height, "model": VLM_ID, "revision": VLM_REV}


def predict(model, directory: Path, batch: list[dict]):
    messages = []
    for row in batch:
        with Image.open(directory / f"{row['item_id']}.png") as source:
            image = VisionModel.limit(source.convert("RGB"))
        question = QUESTIONS[int(row["paraphrase"][1]) - 1]
        messages.append([{"role": "user", "content": [{"type": "image", "image": image},
                         {"type": "text", "text": f"{question}\n{ANSWER_AND_BOX}"}]}])
    inputs = model.processor.apply_chat_template(messages, add_generation_prompt=True, tokenize=True,
                                                  return_dict=True, return_tensors="pt", padding=True)
    with torch.inference_mode():
        output = model.model.generate(**inputs, max_new_tokens=64, do_sample=False)
    decoded = model.processor.batch_decode(output[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
    patch = model.processor.image_processor.patch_size
    for row, raw, (_, grid_h, grid_w) in zip(batch, decoded, inputs["image_grid_thw"].tolist(), strict=True):
        row.update(raw_output=raw, resized_image=[grid_w * patch, grid_h * patch])
        yield row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bases", type=int)
    parser.add_argument("--start-base", type=int, default=0)
    parser.add_argument("--targeted", action="store_true", help="Run the independent two-template visual hold-out")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    if args.bases is None:
        args.bases = TARGETED_BASES if args.targeted else N_BASES
    if min(args.bases, args.batch_size, args.threads) < 1 or args.start_base < 0:
        parser.error("Options must be positive")
    bases = range(args.start_base, args.start_base + args.bases)
    recorded = {(row["base"], row["variant"]): row for row in load_jsonl(args.output)} if args.output.exists() else {}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(args.threads)
    model = VisionModel()
    model.processor.tokenizer.padding_side = "left"
    started = time.perf_counter()
    with TemporaryDirectory() as image_dir, Renderer() as renderer, args.output.open("a", encoding="utf-8") as handle:
        directory = Path(image_dir)
        for phase in ("original", "edits"):
            if phase == "original":
                pending = [(base, "original") for base in bases if (base, "original") not in recorded]
            else:
                pending = [(base, edit) for base in bases if eligible_region(recorded[base, "original"])[1]
                           for edit in ("meta", "copy", "unrelated") if (base, edit) not in recorded]
            print(f"{phase}: {len(pending)} views", flush=True)
            for start in range(0, len(pending), args.batch_size):
                sample = pending[start:start + args.batch_size]
                batch = [render(renderer, directory, base, edit, recorded.get((base, "original")),
                                targeted=args.targeted)
                         for base, edit in sample]
                for row in predict(model, directory, batch):
                    recorded[row["base"], row["variant"]] = row
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                handle.flush()
                print(f"{phase}: {start + len(sample)}/{len(pending)}, {time.perf_counter() - started:.1f} s", flush=True)


if __name__ == "__main__":
    main()