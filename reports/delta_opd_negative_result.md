# Delta-OPD Research Line — Negative Result

> Relative energy only; GPU NVML scope; same machine and session; not comparable across machines.
> Hardware: RTX 3050 Laptop 4 GB for paired evaluation; free Kaggle T4 for training.
> Validation only. The v1 locked test and the v2 reserve set were not used.

## Decision

**KILL / FAIL.** The paired, in-process validation harness does not support Delta-OPD as an improvement over the same-session base model or the plain-OPD control. This closes the training-methods research line opened after v2 stopped.

## What was tested

- **Student**: Qwen2.5-1.5B-Instruct, 4-bit NF4, fresh LoRA r=16, 300 steps, seed 20260102, 128 hard-but-solvable train items (frozen student pass rate strictly between 0 and 1).
- **a1 (control)**: plain sampled-token OPD with Qwen2.5-7B-Instruct as teacher.
- **a2 (treatment)**: Delta-OPD using the teacher's post-training policy shift relative to its own base, Qwen2.5-7B, with the advantage clamped to ±1.
- **Teacher pair**: byte-identical tokenizer to the student (`tokenizer.json` SHA-256 `c0382117…`), verified before training.

Both arms completed 300/300 steps on one T4 under `kestrel/63dfb26`. Pre-PR adapters were superseded and excluded from the comparison.

## Paired validation results (n=780 scored per arm)

| Comparison | Delta | 95% paired bootstrap CI | 80% MDE | Net J/correct ratio | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `delta_opd` vs base B0 | **−1.15 pp** | [−2.82, 0.51] | 2.41 pp | **1.283×** | FAIL / KILL |
| `plain_opd` vs `delta_opd` | +1.54 pp for plain OPD | [−0.13, 3.21] | 2.38 pp | 0.971× | No Delta-OPD gain |

The comparisons were powered: both MDEs were ≤3 pp, so this is not an underpowered null. The pre-registered kill floor was <+1 pp gain, with an energy bar of ≤1.0× B0 and pass at ≥+3 pp with CI excluding zero. Delta-OPD fails all three.

## Honest caveats

- The harness reports aggregates only; per-group regressions were not emitted.
- A harmless `peft` substring warning appeared when loading the second adapter; identical `434/780` accuracy and token counts across independent evaluations confirmed the adapter was applied correctly.
- Only one seed was run; the optional second seed was not executed.
- Package versions for the training session were not captured in the saved log.
- Energy is relative-only NVML with CPU unmeasured; no absolute joule claim is made.
- No threshold, gate, seed, prompt, cap, scoring rule or locked/reserve item was changed after seeing any result.

## Conclusion

The deeper research report identified the v2 OPD null as possibly a recipe failure; this experiment changed the teacher and objective while holding the student, tokenizer, data partition and step budget fixed. The result is negative: Delta-OPD is worse than the base model on this slice and no better than the v2-style plain-OPD control. Any further Kestrel branch is a separate research decision and needs a fresh clean test set before a claim.
