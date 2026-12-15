# Lab 9-12 article

[Compiled article](article.pdf) | [LaTeX source](article.tex) | [Bibliography](references.bib)

This manuscript supersedes the Lab 5-8 draft for coursework while preserving the
[original report](../Research_Report_Lab5_8.docx) as the pilot record.

## Venue and Requirements

The target format is Springer's [International Journal on Document Analysis and
Recognition](https://link.springer.com/journal/10032/aims-and-scope). IJDAR is
sponsored by the International Association for Pattern Recognition and focuses
directly on document analysis and recognition. The focus on diagnostic protocols,
field extraction, and visual evidence attribution fits its scope. This is a
coursework manuscript in the journal's format, not a journal submission.

The [author guidelines](https://link.springer.com/journal/10032/submission-guidelines)
specify the Springer Nature `iicol` option, a structured 150-250 word abstract
(Purpose, Methods, Results, Conclusion), 4-6 keywords, numbered citations, and
declarations. The lab's additional ACM CCS and MSC 2020 classifications follow
the front matter. The Methods section contains the formal metrics and a worked
synthetic example; the public-data section describes provenance and validation;
the Discussion states each original hypothesis's disposition and compares the
findings with prior approaches.

Before external submission, the author must confirm the affiliation, corresponding
email, funding, and competing interests, and resolve the human-participant consent
and ethics documentation with the institution. Those details were not present in
the pilot materials and have not been invented. Apply any institutional course
requirements concerning AI assistance before submitting the article.

## Reproduce

Run from the Git repository root. The [experiment README](../experiments/README.md)
documents the original study's setup. The follow-up uses the existing Python 3.12
environment and its pinned dependencies.

```powershell
$python = "$env:LOCALAPPDATA/cuebind/venv/Scripts/python.exe"
$out = 'experiments/runs/lab9_12'
& $python experiments/scripts/audit_e3_pairs.py
& $python experiments/scripts/summarize_followups.py
& $python -m pytest experiments/tests -q
```

For the fixed-region E3 sensitivity check, generate the manifest with
`experiments/scripts/generate_e3.py` first if it is not already present:

```powershell
& $python experiments/scripts/audit_e3_pairs.py --manifest experiments/data/generated/e3/items.jsonl --raw experiments/runs/pilot/e3_F4.jsonl
```

The [CORD v2 test Parquet](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/7f0115a4b758a71d6473b8d085751692da2fef98/data/test-00000-of-00001-9c204eb3f4e11791.parquet)
is the official CC BY 4.0 release at revision `7f0115a4b758a71d6473b8d085751692da2fef98`.
Download it outside Git; the script checks its SHA-256 and reads only the
annotation column. The [per-receipt outcomes](../experiments/runs/lab9_12/cord_totals.csv)
contain no images, receipt text, or gold values.

```powershell
& $python experiments/scripts/audit_cord_totals.py "$env:LOCALAPPDATA/cuebind/datasets/cord-v2-test.parquet"
& $python experiments/scripts/run_wording_probe.py Qwen/Qwen2.5-3B-Instruct "$out/wording_qwen.csv" --revision aa8e72537993ba99e69dfaafa59ed015b17504d1
& $python experiments/scripts/run_wording_probe.py HuggingFaceTB/SmolLM2-135M-Instruct "$out/wording_smollm2.csv" --revision 12fd25f77366fa6b3b4b768ec3050bf629380bac
```

The inference commands require already-cached model and tokenizer files and can
take several minutes or longer on CPU. A local snapshot directory also works in
place of the model ID. Both runs used float32, four CPU threads, fixed seeds, and
both answer orders. Each CSV holds 216 summaries from 432 next-token evaluations.
The wording experiment is exploratory; its outcomes do not confirm visual
grounding or establish equivalence between wording conditions.

### Fixed hypothesis follow-ups

See the [local protocol](../experiments/confirmation_protocol.md) for the
sample sizes, control gates and decision rules. The two text runs use the
cached Qwen2.5 3B checkpoint, and the visual replication uses the cached
Qwen2.5-VL 3B checkpoint and local Playwright Chromium. The visual run resumes
from saved records and scores edits only for eligible originals. Run the jobs
sequentially on machines with limited CPU threads or memory.

```powershell
& $python experiments/scripts/run_label_confirmation.py "$out/h1_confirmation.csv" --geometry --batch-size 48 --threads 8
& $python experiments/scripts/run_label_confirmation.py "$out/h1_columns.csv" --columns --batch-size 48 --threads 8
& $python experiments/scripts/run_label_confirmation.py "$out/h2_confirmation.csv" --batch-size 48 --threads 12
& $python experiments/scripts/run_label_confirmation.py "$out/h2_english_interaction.csv" --english-interaction --batch-size 48 --threads 12
& $python experiments/scripts/run_visual_confirmation.py "$out/h3_confirmation.jsonl" --batch-size 6 --threads 12
& $python experiments/scripts/run_visual_confirmation.py "$out/h3_targeted.jsonl" --targeted --batch-size 6 --threads 12
& $python experiments/scripts/score_confirmations.py --geometry "$out/h1_confirmation.csv" --columns "$out/h1_columns.csv" --label "$out/h2_confirmation.csv" --english-interaction "$out/h2_english_interaction.csv" --visual "$out/h3_confirmation.jsonl" --visual-targeted "$out/h3_targeted.jsonl"
```

To build the PDF with [Tectonic 0.17](https://github.com/tectonic-typesetting/tectonic/releases/tag/tectonic%400.17.0),
extract the [official Springer Nature template](https://cms-resources.apps.public.k8s.springernature.io/springer-cms/rest/v1/content/18782940/data/v12).
Point `-Template` at the folder that contains `sn-jnl.cls` and `bst/`, and
`-Tectonic` at the compiler. Dependencies are not vendored.

```powershell
pwsh -File paper/build.ps1
```

## Commit sequence

Stage only the named paths for each commit; inspect `git diff --cached --stat`
before committing. Keep prior edits, unrelated run logs and downloaded PDFs or
checkpoints out of these commits unless you are deliberately submitting them.

| Commit message | Paths to stage |
| --- | --- |
| `Analyze cited and non-cited edits by invoice` | `experiments/scripts/audit_e3_pairs.py`, `experiments/runs/lab9_12/e3_pairs.json` |
| `Audit repeated totals on the CORD v2 test split` | `experiments/scripts/audit_cord_totals.py`, `experiments/runs/lab9_12/cord_totals.csv`, `experiments/runs/lab9_12/cord_totals.json` |
| `Compare wording across models and pair pilot endpoints` | `experiments/scripts/run_wording_probe.py`, `experiments/scripts/summarize_followups.py`, `experiments/runs/lab9_12/wording_qwen.csv`, `experiments/runs/lab9_12/wording_smollm2.csv`, `experiments/runs/lab9_12/paired_and_wording.json` |
| `Test geometry, labels and citations on fresh invoices` | `experiments/confirmation_protocol.md`, `experiments/scripts/run_label_confirmation.py`, `experiments/scripts/run_visual_confirmation.py`, `experiments/scripts/score_confirmations.py`, `experiments/src/cuebind/e3.py`, `experiments/tests/test_followups.py`, `experiments/runs/lab9_12/h1_confirmation.csv`, `experiments/runs/lab9_12/h1_columns.csv`, `experiments/runs/lab9_12/h2_confirmation.csv`, `experiments/runs/lab9_12/h2_english_interaction.csv`, `experiments/runs/lab9_12/h3_confirmation.jsonl`, `experiments/runs/lab9_12/h3_targeted.jsonl`, `experiments/runs/lab9_12/confirmations.json` |
| `Prepare Lab 9-12 article in IJDAR format` | `paper/` |

Use actual commit dates. If the work was done in one session, a sequence of
same-day commits honestly records the individual changes. Use the actual Git
history for the lab submission; do not backdate work to imply other sessions.