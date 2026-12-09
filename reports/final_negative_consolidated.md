# Kestrel — Consolidated Final Negative Result

> Relative energy only; GPU NVML scope; same machine and session; not comparable across machines.
> CPU energy UNMEASURED; no wall meter. Hardware: Ryzen 7 7435HS + RTX 3050 Laptop 4 GB (accepted test tier).
> F is a free-tier reference (`gemini-flash-lite-latest`), not the current frontier.

## Decision

**Stop Kestrel research and publish the negative result.** Across Prototype 1, Prototype 2, and three research passes, no configuration has passed the frozen G-Q gate on clean data. The locked test and two reserve partitions are consumed by one-time use; no future arm can produce a G-Q verdict or a product claim without a new owner decision and fresh clean data.

## The frozen gate

G-Q requires either **+5 pp** over B-LLM on checkable groups at no more energy per correct task, or accuracy within **3 pp** at **≤50%** of B-LLM's J/correct. Gates G-M and G-R passed throughout; G-Q never did.

## Prototype 1 (locked test, 2026-11-27)

- Full suite: F 80.16%, B-LLM 66.08%, P1 69.04%.
- Matched checkable (n=800): F 84.12%, B-LLM 63.62%, P1 63.50% (delta −0.12 pp, CI [−1.87, +1.62]).
- Energy per correct: P1 310.98 J vs B-LLM 138.34 J.
- **G-Q FAIL**; G-M and G-R PASS. Decision: `publish_negative_result`.

## Prototype 2 (2026-11-30 to 2026-12-03)

| Bet | Result | Verdict |
| :--- | :--- | :--- |
| Qwen3.5-2B GGUF base swap | 1,844 MB VRAM, 308 MB over the 1,536 MB cap | Killed on G-R |
| Qwen3.5-0.8B GGUF base swap | 390/800 = 48.75%, −8.13 pp vs B-LLM validation | Killed on accuracy |
| Open-teacher OPD (Qwen2.5-7B teacher) | 449/800 = 56.12%, −0.76 pp vs 56.88% | Killed on accuracy |
| GGUF runtime swap (validation) | 485/800 = 60.62%, 70.30 J/correct (+3.74 pp, 59% lower energy) | Promising only |
| GGUF runtime swap (clean reserve) | 530/800 = 66.25% at 86.00 J/correct vs NF4 64.50% at 150.14 | **G-Q FAIL**: +1.75 pp (<+5), 57.28% of NF4 energy (>50%) |

The validation energy win did not replicate: GGUF p50 latency moved from 47 ms to 215 ms between sessions, a variance larger than the effect. Decision: `publish_negative_result`, stop v2.

## Research pass 1 (2026-12-04 to 2026-12-05)

| Branch | Clean result | Verdict |
| :--- | :--- | :--- |
| Delta-OPD with matched-tokenizer RL teacher | −1.15 pp vs same-session base (CI [−2.82, 0.51]) at 1.283× J/correct; plain OPD beat it by +1.54 pp | Killed |
| Joint memory, first paired slice (n=280) | +2.14 pp, CI [−1.43, 5.71], MDE 5.1 pp | Inconclusive, no claim |
| Joint memory, larger fresh slice (n=1,180) | +0.68 pp, CI [−0.25, 1.69], MDE 1.38 pp, 0.5225× J/correct | Killed below +1 pp |
| Base-swap cost screen | LFM2.5-1.2B +1.26 pp but only 7.64% energy saving; OLMo-2-1B −19.62 pp | Killed |
| Looped-core toy (3 seeds) | 100% at trained depth, 8.6–19.2% beyond; gated halting −86.6 to −90.2 pp | Killed |

## Research pass 2/3 (2026-12-08 to 2026-12-09)

A new literature pass ranked Falcon-H1-1.5B as the last untested architecture candidate. On a fresh 1,250-item partition with A/B/A bracketing (n=780 scored per arm):

- Falcon-H1 577/780 = **73.97%** at 179.09 J/correct; incumbent A1 525/780 = 67.31% at 138.89 J; A2 528/780 = 67.69% at 133.73 J.
- Paired gain **+6.67 pp**, CI [3.21, 10.0], drift +0.38 pp — the accuracy clause was met.
- Kill triggers: **1.289× energy** and **11 truncated outputs**. Prefill curves were 1.9× slower for Falcon at 512 tokens, refuting the hybrid mechanism at this context length.
- Verdict: **KILL**. The remaining ranked levers (output-side control, retrieval upgrade, verifier rerank, speculative decoding) were not funded after this result.

## Why nothing cleared the gate

The two G-Q clauses fail for opposite reasons. On the clean reserve set the GGUF runtime is 3.25 pp short of the +5 pp clause with energy to spare, and 10.93 J/correct over the half-energy clause with accuracy to spare. Accuracy-buying methods (extra passes, distillation, larger bases) worsen energy; token-saving methods (shorter generations, constrained decoding) add no accuracy. Joint memory demonstrated the split directly: 0.5225× J/correct from shorter answers and still only +0.68 pp.

A 22% session/thermal swing (70.30 vs 86.00 J/correct for the same GGUF configuration) is larger than any candidate effect, so unpaired comparisons cannot resolve these questions. Paired harnesses were built and used in the final passes; they gave clean verdicts, all negative.

## Limits on every claim

- All tables above are **validation-level or fresh-partition-level**; the v1 locked test was used once and both reserve sets are consumed. No future G-Q or G-F verdict is possible on existing data.
- Energy is relative-only NVML with CPU unmeasured; a bge-small swap or BM25 pass is invisible to that ledger, so "free" retrieval is a claim about the GPU counter, not the machine.
- The 1,392 MB incumbent + 144 MB headroom rules out a second model, speculative decoding, and longer context.
- Falcon-H1 uses the custom Falcon LLM licence; no weights are distributed.

## Conclusion

Kestrel has produced a measured, honest negative result: a small local assistant with SSD retrieval and write-gated memory can match a same-size quantized baseline on its own store and memory slices, but it has not achieved better accuracy per joule on the checkable slice under the frozen gate. The research phase is closed. Any future work requires a new owner decision, a fresh clean partition, and a re-examination of the gate itself.
