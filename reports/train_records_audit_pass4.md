# Train-record audit (fourth-pass rank 3 prep)

> Aggregate structure only. No item text, targets or per-item records.
> CPU-only audit of the public `suite/train` records (`scripts/audit_train_records.py`),
> run 2026-12-12. Reference overlap is prompt-hash intersection vs `suite/validation`.

## Findings

- 1,250 train items across 6 groups (math 200, science_mcq 200, knowledge_mcq 300, code 100, knowledge_qa 300, memory_probe 150).
- **0 duplicate prompts** within train; **0 prompt-hash overlaps** with validation.
- Target lengths are short by design (MCQ median 1 char; math median 2; knowledge_qa median 11; code median 154, p90 418).

## Interpretation

The train records are clean on the axes this audit can see: no duplication to remove and no validation leakage by exact prompt. That rules out the cheapest data-centric wins (dedup, decontamination) — there is nothing to gain there. What remains for a data-centric arm is the harder axis the literature points at: difficulty ordering / quality filtering using per-item solve rates, which live in private run records and need a T4 training run to act on. This audit therefore does **not** by itself justify a training run; it clears the ground and removes two false hopes.

## Limits

- Exact-hash overlap only; near-duplicates were audited separately in earlier project steps.
- No pass-rate/difficulty signal is in the public records; difficulty-stratified arms need A's run records.
- No gate, threshold, seed, prompt or scoring change follows from this audit.
