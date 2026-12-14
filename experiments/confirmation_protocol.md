# Fixed follow-up protocol

These are targeted follow-ups motivated by the Lab 9-12 pilot, not an external
preregistration. The full runs use fresh invoice seeds. Pilot or smoke runs do
not add independent observations to the follow-ups.

## H1: coordinates versus rank pairing

Use 48 fresh synthetic table extracts with the pinned text checkpoint, two
due-date paraphrases, and both answer-option orders. The printed due-date
column changes sides. On controls, serialization and x-alignment agree;
on conflicts, the two date values are serialized in reverse geometric order.
Match each invoice between text and box conditions and quantify the increase
in choosing the date directly below the due-date label, with the same 10-point
decision rule as H2 and a 90% accuracy gate in both aligned controls. Interpret
the result within this explicit coordinate representation, not as evidence
about image input or spatial reasoning generally.

If the raw-box condition fails the competence gate, a separate 48-base
diagnostic uses scalar x-coordinates with their column meaning stated,
shorter exact label wording, and fresh dates. Again cross aligned and reversed
text order, applying the same gate and bounds. This diagnostic assesses the
explicitly explained x-coordinate encoding, not the failed raw-box encoding.

## H2: label form and competing payment cues

Use 96 base text invoices with the pinned Qwen2.5 3B checkpoint. Only the due-date
label varies across RO, ND, AB and EN. A plausible secondary payment estimate
either agrees with the label or conflicts with it. Balance row position, two
question wordings, two estimate wordings, and the two orders of answer options.
Choose by the sign of the mean of the two logit margins; report aligned-control
accuracy and raw answer-order disagreement separately.

For each form (AB, EN), the endpoint is the paired increase in choosing the
rival relative to ND. A 10 percentage point increase is the minimum practical
effect for this test. Simultaneous 95% intervals conservatively subtract
Bonferroni-adjusted exact binomial bounds for the two discordance directions
across the two comparisons. A contrast is **yes** when its lower bound reaches
10 points, **no** when its upper bound is below 10 points, and otherwise remains
unresolved for that threshold. The conjunction requires both forms to meet the
threshold. No substantive decision is made if aligned control accuracy falls
below 90% in any form. Raw logit margins are descriptive.

After the 96-base test, an exploratory split suggested that the English
contrast reverses with the question phrasing. Verify that separately using 48
fresh base invoices, both question phrasings on every base, ND and EN, and the
same aligned and conflict conditions. Require all four aligned accuracies to
reach 90%. With P1 the wording starting `Pana la ce data`, and P2 starting
`Cand trebuie`, apply the same simultaneous intervals and require the P1 lower
bound to reach +10 points and the P2 upper bound to be below zero to establish
a practically positive effect with P1 and a reversal with P2. Keep the primary
pooled verdict from the 96-base test separate.

## H3: non-cited copy versus unrelated edit

Use 48 fresh visual invoices with the same pinned Qwen2.5-VL 3B checkpoint and
the four pilot templates. Compact drafts failed localization smoke checks, so
the full study uses the pilot's renderer and prompt instead. The metadata and
footer roles stay fixed. Balance template, footer wording and question
paraphrase. Run the unedited view for every base; run metadata, footer and
unrelated contract date substitutions only for eligible originals. Keep the
answer-and-box prompt constant. Each substitution must change pixels only in
the union of the original and new date spans with a four-pixel margin for
glyph overhang and adjacent punctuation, and use a date absent from the
original. Other tracked boxes must stay fixed. This rendering check does not
change the box used to score IoU.

An invoice is eligible if the original answer is correct and the box uniquely
has IoU at least 0.5 with one legitimate issue-date occurrence. On those same
invoices compare exact replacement-following after a non-cited substitution
and after an unrelated substitution; also report cited substitution. Replication
requires at least five invoices that follow the non-cited but not the unrelated
edit, spread over at least two combinations of template, footer wording and question,
and a one-sided paired exact test below 0.05. If this gate is missed, report that
the replication did not meet its criterion, not that the counterexample does not
exist. Report eligibility, an exact conditional risk interval, and the total
enrolled denominator. The test concerns edited behavior of one checkpoint, not
its internal reasoning or a population-wide failure rate.

## H3: independent targeted hold-out

The 48-base run produced four events but missed the five-event criterion.
All four occurred with the verbal query and verbal footer, on t02 or t04.
Use a separate fixed 24-base sample with new seeds and 12 invoices per
template, this query and footer, and all other visual rules unchanged. Use
the same event count and exact paired test, with events on both templates.
Do not pool this p-value with the broader run. A positive result would
replicate the counterexample in this specific setting, not the general
template- and prompt-averaged frequency.