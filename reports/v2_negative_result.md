# Kestrel Prototype 2 — Negative Result

> Relative energy only; GPU NVML scope; same machine and session; not comparable across machines.
> Hardware: Ryzen 7 7435HS + RTX 3050 Laptop 4 GB (accepted test tier), 2,048-token context.
> Validation/train partitions only until the clean reserve set was built; the v1 locked test was never reused.

## Decision

**publish_negative_result — stop the v2 product line.** No G-Q claim is made. The validation-level energy win did not replicate on clean, never-exposed data, and none of the three v2 product bets met the pre-registered gate.

## What was tried

1. **Base-model swap (rank 1)** — Qwen3.5-2B / 0.8B GGUF Q4_K_M on validation.
   - 2B: 24/40 = 60.0% smoke, but **1,844 MB VRAM**, 308 MB over the 1,536 MB G-R cap; full run skipped.
   - 0.8B full 800: 390/800 = 48.75%, 169.98 net J/correct, 1,122 MB. Accuracy −8.13 pp versus frozen B-LLM validation 56.88%. **Killed.**
2. **On-policy distillation (rank 2)** — open-weight Qwen2.5-7B-Instruct teacher (byte-identical tokenizer to the 1.5B student), 300 steps sampled-token reverse-KL on train.
   - Adapter full 800 validation: 449/800 = 56.12%, 147.52 net J/correct, 1,262 MB. −0.76 pp versus B-LLM 56.88%; pre-registered pass rule required ≥+3 pp. **Killed.**
3. **Decode-runtime swap (rank 3)** — official Qwen2.5-1.5B-Instruct GGUF Q4_K_M via llama.cpp, same base as B-LLM.
   - Validation 800: 485/800 = 60.62%, 70.30 net J/correct, 1,392 MB: +3.74 pp and 59.02% lower J/correct than B-LLM validation. Promising; adopted as a v2 default.
   - This result was **unpaired across runtimes** and later shown to be confounded.

## Clean reserve check (one-time, n=800)

Fresh 1,250-item reserve partition (200/200/300/100/300/150), root hash `d86c6de265a60dc7329c230edea8bb0489ac7b16d974717a996a6b58f59da3d7`, never sent to any external API, zero ID/prompt overlap with train/validation/locked. Both arms used the same runner and frozen config.

| Arm | Checkable accuracy (95% Wilson CI) | Net J/correct | VRAM |
| :--- | :---: | :---: | :---: |
| NF4 baseline | 516/800 = 64.50% ([61.12, 67.74]) | 150.14 | 1,242 MB |
| GGUF Q4_K_M | 530/800 = 66.25% ([62.90, 69.44]) | 86.00 | 1,392 MB |

- Pre-recorded G-Q clause 1 (+5 pp at no more J/correct): **FAIL** (+1.75 pp).
- Pre-recorded G-Q clause 2 (within 3 pp and ≤50% of baseline J/correct): **FAIL** (86.00 is 57.28% of 150.14; the bar was 75.07).
- G-R: **PASS** for both arms. Truncation: 0 in both arms.

## Honest interpretation

- GGUF's p50 latency was **215 ms** in the reserve session versus **47 ms** in the earlier cold validation run, consistent with session/thermal NVML variance. The validation-level 59% energy saving was therefore not a reliable estimate; the clean reserve check is the authoritative one.
- The reserve comparison is still unpaired across processes; no paired-bootstrap CI was produced, and none of the above is a locked-test result.
- Training reward/loss trends from the distillation run were not accuracy evidence and are not used as claims.
- No threshold, gate, seed, prompt default, scoring rule or locked item was changed after seeing any result.

## Artifacts and provenance

- `kestrel` `02d9b00` (base screen with `--split-label`), `kestrel-eval` `484aa78` (reserve builder).
- Artifacts: Qwen2.5-1.5B-Instruct NF4 revision `989aa798…`; GGUF `Qwen/Qwen2.5-1.5B-Instruct-GGUF` revision `91cad511…`, SHA-256 `6a1a2eb6…`.
- Reserve builder private inputs stayed outside git; no item text, prompts, personas or per-item records were published.

## Conclusion

Prototype 1 ended with `publish_negative_result` (G-Q FAIL, G-M/G-R PASS). Prototype 2 tested a new base, a new training method and a new runtime; all three either failed their screen or failed to replicate on clean data. The v2 product line is stopped. Any future work is a separate research branch requiring a new owner decision.
