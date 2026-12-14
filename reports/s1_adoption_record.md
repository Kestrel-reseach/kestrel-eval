# Adoption record — SynthSelf SFT base (S1)

> Owner decision 2026-12-14: adopt the S1 weights as the deployed base.
> Evidence is research-grade (paired validation + fresh-partition screens);
> this is **not** a G-Q verdict — the locked test and consumed reserves
> cannot support one.

## What was adopted

`qwen2.5-1.5b-synth-sft-q4` — Qwen2.5-1.5B-Instruct with a LoRA SFT adapter
trained on 937 rejection-sampled synthetic completions (same-family
Qwen2.5-7B-Instruct aligner, frozen-extractor acceptance 80.06%), merged and
quantized to GGUF Q4_K_M (5.0792 BPW, 986,048,160 bytes, SHA-256
`6cebff9501e90cf27babb7f893d15a0fc2b11b044501738dd3b1826bc9ab9eb0`).
Registered in `evaluation/candidates.py` as `DEPLOYED_BASE_CANDIDATE_ID`.
Weights and synthetic data stay private; nothing is redistributed. Base
weights remain Apache-2.0.

## Evidence

| Screen | Slice | n | Accuracy vs incumbent | Δ paired (95% CI) | J/correct |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Validation A/B/A (#104) | validation checkable | 780 | 66.28% vs 60.26% | +6.03 pp [3.21, 8.85] | 0.986× |
| Fresh confirmation (#107) | synth_test checkable-only | 780 | 68.85% vs 66.03% | +2.82 pp [−0.13, 5.90] | 1.024× |

Standalone VRAM 1,392 MB (≤1,536 MB cap). Both screens positive; the
confirmation alone was INCONCLUSIVE (underpowered, MDE 4.33 pp), which is
why adoption rests on the combined paired evidence plus owner decision,
not on a single cleared bar.

## Not adopted

S2 (S1 + hybrid-reward GRPO) is closed: it did not beat S1, exceeded the
≤1.00× energy bar, and added truncations (#104).

## Limits

- No G-Q or product-superiority claim beyond these two paired screens;
  energy is relative GPU NVML only.
- `synth_test` is consumed for this decision and must not be reused for tuning.
