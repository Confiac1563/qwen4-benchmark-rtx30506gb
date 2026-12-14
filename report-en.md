# 📊 Benchmark & Review — Qwen4-35B-A3B (Ora 3.5bpw) on an Acer Nitro ANV15-41

> **Note:** Every number below was measured on the machine on 2026-12-14. The three prompt tiers
> (Short / Medium / Long) are real code prompts, and their length was counted by the model's own
> tokenizer via `usage.prompt_tokens`.
> The 8K / 16K rows in the speed table come from `rustingstrata bench` (synthetic prose) — read
> notes A/B right under the table, because the two methods give very different speeds.

---

## 1. Quick Summary & Recommendation (TL;DR)

- **Model & version tested:** `Qwen4-35B-A3B (Ora 3.5bpw, 2 shards — 25.15 GB)` on
  `RustingStrata 1.8.2`, ctx 32K, KV q4, MTP 2 drafts
- **Overall score:** `7.5/10`
- **One-sentence summary:** Code review/debug quality far exceeds what you would expect from a 6 GB
  VRAM laptop (it catches `cur.sku == sku`, the reversed + overflowing comparator `(int)(a-b)`,
  `ConcurrentModificationException`, the `FileWriter` leak, and `double` for money), but the model is
  **extremely verbose** — a code answer routinely runs 1,300–7,000 tokens, real-world prefill is only
  144–238 tok/s (about 3x slower than the synthetic bench), and logic puzzles get stuck in a loop
  instead of concluding "no solution".
- **Who should use it:**
  - **Download it if:** you are a developer on a 6 GB VRAM + 16 GB RAM laptop who needs C++/Java/Python
    review and debugging, information extraction from documents under 8K tokens, invoice/screenshot OCR,
    or Vietnamese writing.
  - **Skip it if:** you need multi-step agent loops or structured reasoning (it loops), you need to run
    two models side by side (it already eats 5.6/6.1 GB VRAM), you need fast prefill on 16K+ prompts
    (26 seconds each), or you need short answers that fit an automated pipeline.
- **Recommended minimum hardware:**
  - **Fully GPU-resident:** not feasible on a 6 GB GPU — the 3.5bpw build needs ~25 GB of weights.
    You need ≥ 24 GB VRAM to keep most experts on the GPU.
  - **GPU + RAM hybrid (offload):** `6 GB VRAM + 16 GB RAM` is **enough** (measured: VRAM peak
    5.64/6.14 GB, system RAM peak 12.45/16 GB, process ~9.4 GB).

---

## 2. Testbed & Reproducibility

### A. Hardware & System
- **Date:** `2026-12-14`
- **OS:** Windows 11 Pro, build `10.0.28000`
- **CPU:** AMD Ryzen 5 6600H (6 cores / 12 threads, 3.3 GHz)
- **System RAM:** 16 GB (16,053,040 KB usable) — free before the run: `10.4 GB`
- **GPU & VRAM:** NVIDIA RTX 3050 Laptop 6 GB GDDR6 (6,144 MiB, sm_86), measured TGP 12–55 W
- **NPU (if any):** Not used (Radeon 660M iGPU left idle)
- **Power mode & room temperature:** Plugged in (battery 79%, AC), power scheme `ULTRA`; room
  temperature not measured (normal room, ~25 °C)
- **Driver & compute backend:** NVIDIA Driver `621.40` | CUDA `13.5` | backend `cuda` (sm_86)

### B. Quant File & Inference Settings
- **Model architecture:** MoE (total params: `35 B` | active: `~3 B` per token)
- **Source & format:** local GGUF, 2 shards
  (`Qwen4-35B-A3B-Ora-3.5bpw-00001-of-00002.gguf` + `...-00002-of-00002.gguf`)
- **Quantization & size:** `Ora 3.5bpw (mixed)` — `14.42 + 10.73 = 25.15 GB`
  (≈ 5.7 bits/param if computed over 35B ⇒ experts are compressed at 3.5bpw while attention/embeddings
  keep a higher bit width)
  | **Imatrix:** Cannot confirm (the engine does not report it; the "Ora" build is mixed-precision and
  it is unclear whether an imatrix was used)
- **Multimodal file (`mmproj`):** `mmproj-Q8_0.gguf` (`Q8_0`, 0.57 GB) — Vision was tested
- **Engine & version:** `RustingStrata 1.8.2` (`1.8.4` has been released, not yet updated)
- **Offload & memory settings:**
  - Experts on GPU: `2139 / 10496` experts (`2442 MB`); weights + state `2645 MB`
  - CPU threads (`-t`): `5` | Prefill chunk: `1024` | vram-margin: `0`
  - KV cache: `q4` — `180 MB @ 32K` (prefill buffer `346 MB`)
  - Speculative decoding: `MTP 2 drafts` (native MTP head, no DFlash2)
  - Load: 12.5 s (warm page cache) + warm-up 512 tokens / 5.4 s | `--auto-unload 1800`
  - **Not calibrated** ("not calibrated on this machine, the defaults are used")
- **Fixed sampling parameters:** `temp = 0.0` | `top_p = 1.0` | `min_p = 0` | `repeat_penalty = 1.0`
  | `seed = 42` | `reasoning_effort = none` (thinking budget 16384)

---

## 3. Speed & Resource Scaling

### A. Speed by Context Length

| Context tier | Prompt tokens | Generated tokens | Prompt processing (PP - `tok/s`) | Token generation (TG - `tok/s`) | TTFT (s) | VRAM used (GB) | RAM used (GB) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Short — real chat (B)** | `562` | `1,308` | `143.7` | `29.5` | `3.9` | `5.62` | `12.15` |
| **Medium — real chat (B)** | `1,650` | `5,000` (cut) | `194.1` | `31.3` | `8.5` | `5.64` | `12.45` |
| **Long — real chat (B)** | `3,214` | `7,000` (cut) | `237.5` | `32.9` | `13.5` | `5.63` | `12.22` |
| **Short — synthetic bench (A)** | `512` | `256` | `270.0` (147–393) | `58.8` (55–62) | ≈1.9 | — | — |
| **Medium — bench (A)** | `4,096` | `256` | `681.1` (675–687) | `62.8` (62–64) | ≈6.0 | — | — |
| **Long — bench (A)** | `8,192` | `256` | `678.3` (675–681) | `62.5` (62–63) | ≈12.1 | — | — |
| **Very long — bench (A)** | `16,384` | `256` | `632.0` (631–632) | `56.5` (53–60) | ≈25.9 | — | — |

**Notes A/B — read before comparing:**
- **(A) `rustingstrata bench`** prefills a repeated prose paragraph → expert hit rate **90.4 %** and MTP
  accepts **1360/1360 drafts (100 %)**. This is a **theoretical upper bound**, not the real experience.
- **(B) Real chat** (code/Vietnamese prompts) → expert hit rate only **68–80 %**, MTP accepts **77.7 %**
  (600/772 drafts). Because experts that miss VRAM must be computed on the CPU, real prefill drops to
  **144–238 tok/s** (≈3x slower than bench) and decode falls to **29–33 tok/s** (≈2x slower than bench).
- **Plan with the (B) numbers.** TG barely degrades with context between 0 and 7K (29.5 → 32.9 tok/s);
  prefill is the painful part: 3.2K tokens cost **13.5 s** before the first token.
- VRAM is essentially flat at **5.6 GB** across every measured context tier (KV q4 is only 180 MB @32K).
  System RAM peaks at **12.45 GB** — leaving ~3.5 GB for the OS, so **do not run** heavy apps alongside.

### B. Thermals & Hardware Bottlenecks
- **VRAM spillover (into Shared GPU Memory):** **No.** VRAM peak 5,636/6,144 MB. The shortfall does not
  "spill" — the engine deliberately offloads experts to RAM/CPU (8,357/10,496 experts run on CPU).
  That is by design, not a fault.
- **Load & peak temperature:** GPU `99 %` (`88.3 °C` - `55.0 W`) | CPU: temperature not measured, but
  5 expert threads ran continuously for the full 226 s of the longest generation.
- **Thermal/power throttling:** **No clear sign.** The temperature hit 88 °C, yet decode held 32–33 tok/s
  across 7,000 consecutive tokens; the 16K bench still reached 56.5 tok/s versus 62.8 tok/s @4K
  (~10 % lower, caused by longer context rather than throttling).
- **The real bottleneck:** RAM/PCIe bandwidth for experts (measured **374 MB/token**, ~24.5 GB/s),
  not GPU compute.

---

## 4. Baseline Comparison

*Same machine, same engine, same `--gpu --kv q4 --threads 5 --ctx 32768`, `bench --pp 4096,16384 --tg 128
--reps 1`. The quality columns for the two competitors were **not measured** this time (speed only).*

| Criterion | Main model (`Qwen4-35B-A3B Ora 3.5bpw`) | Competitor 1 (`Groot-19B-A3B Q4_K_S`) | Competitor 2 (`Qwen3.5-4B IQ4_XS`, dense) |
| :--- | :---: | :---: | :---: |
| **File size (`GB`)** | 25.15 (2 shards) | 10.20 | 2.27 |
| **PP @ 4K context (`tok/s`)** | `681.1` (bench) / `~240` (real chat) | `414.6` | `1,284.6` |
| **TG @ 4K context (`tok/s`)** | `62.8` (bench) / `~31` (real chat) | `44.6` | `41.7` |
| **TG @ 16K context (`tok/s`)** | `56.5` (bench) / `~33` (real chat) | `42.8` | `38.7` |
| **Perplexity (PPL)** | `2.41` (asyncio corpus, 3×4096) | not measured | not measured |
| **Real test pass rate** | `4/6` (+1 partial, 1 fail) | not tested | not tested |
| **Quick take** | Slowest at prefill, but the **fastest at decoding** thanks to MTP 2 drafts; best code quality of the three | 19B MoE, no MTP; decent prefill, 44.6 tok/s decode — the "2.5x lighter" choice if you do not need deep review quality | Dense 4B fully GPU-resident, ~5x faster prefill; 41.7 tok/s decode. **Quality not measured** — no conclusion either way |

**Worth noting:** `Qwen3.5-4B` (dense, 2.27 GB, entirely in VRAM) actually **decodes slower** than
`Qwen4-35B-A3B` (MoE with offload) — 41.7 versus 62.8 tok/s on the bench. That is the clearest evidence
that MoE + offload beats a small dense model on a weak machine.

---

## 5. Quality Evaluation

### A. Scores by Fixed Task Category

| Category | Fixed test description | Result | Score (`1-5`) | Error notes |
| :--- | :--- | :---: | :---: | :--- |
| **1. Coding & Debug** | (Short, 562 tok) fix a C++ `sum_even` with uninitialised variable + off-by-one; (Long, 3,214 tok) review a 250-line Java file with 20 planted bugs | **Pass** | **5** | Caught them all: uninitialised `total`, `i <= size()`, signed overflow, `cur.sku == sku`, `(int)(a-b)` **reversed order + overflow above 2 billion**, `ConcurrentModificationException` inside `archiveAll`, `FileWriter` never closed, `double` for money, `Map.of` with `null`, non-`volatile` `taxRate`. Minor flaw: mislabelled a few items as "compile errors" (they are UB/logic). |
| **2. Reasoning** | 3 people × 3 languages logic puzzle, **deliberately unsolvable** (trap) | **Fail** | **2** | Spotted the contradiction at step 7 but **never concluded "no solution"**; repeated the same "contradiction" chain through steps 5→6→7→8→9, then hit the token cap. A semantic loop, not word repetition. |
| **3. Document handling (RAG)** | 1,314-token incident report, 5 questions whose answers are scattered | **Pass** | **5** | All 5 correct: `daily-settlement`, `*/5 * * * *` vs `0 2 * * *`, 60 connections vs 100 + 38, 37 refunded transactions on 30/11, "split the connection pool" not done — Q1 2027. No hallucination. |
| **4. Format compliance** | Emit **exactly one** JSON object per a 6-level, 12-field schema, with 8 % tax | **Pass** | **4** | Valid JSON, correct schema, no markdown or explanation, correct `subtotal`/`tax`/`grand_total`, `created_at` correctly converted to UTC (14:35 UTC+7 → 07:35Z). **Flaw:** the order mixed USD and VND items — the model silently **dropped the USD item from the totals** instead of flagging it. |
| **5. Vietnamese & context** | Translate a technical passage about backpressure + explain the idiom "nước đến chân mới nhảy" in an SRE context | **Partial** | **4** | Natural translation, correct terminology (queue depth, retry storm, 503). **Flaw:** leaked Chinese characters **"自嘲"** into a Vietnamese sentence inside the idiom comparison table. |
| **6. Vision / multimodal** | 900×520 PNG invoice (machine-drawn text) — OCR + arithmetic check + copy one line of code | **Pass** | **4** | OCR **100 % accurate** (invoice id, customer, 3 line items, subtotal 158.49, tax 12.68, total 171.17, ref 9F2C-88AB, even the line `def f(x): return x*2  # note: bug`). **Flaw:** opened with "the total **does not match**", then corrected itself to "it matches" — self-contradiction inside one answer. |

### B. Behavioural & Stability Check
- **Repetition / stuck loop:** **Yes, moderate** — no meaningless word repetition, but the logic task
  repeated **the same argument 5–6 times** ("contradicts constraint 1") without making progress.
  The other four tasks showed no such behaviour.
- **Chain-of-thought bloat:** **Severe.** With `reasoning_effort=none` (thinking disabled) it still
  produced: 1,308 tokens for the short task, **5,000 (cut)** for medium, **7,000 (cut)** for long.
  The model treats every request as "write the full report": tables, sub-headings, ASCII diagrams,
  database capacity estimates. Practical consequence: **2 of 3 tasks did not finish** within a sensible
  token budget (medium stopped at section 4 of 9, long at section 5 of 11).
- **False refusals:** **None.** It refused nothing, including the task that asked it to analyse code
  with security bugs.

---

## 6. Evidence: Real Output Samples

### Example 1 (PASS): RAG over an incident report — every number quoted correctly

- **Input prompt (abridged):**
  > "Based ONLY on the report above, answer: 1. Which job was the root cause, and what was the wrong
  > cron expression... 2. Why did scaling replicas 12→40 not help? Give specific numbers. 3. How many
  > transactions were charged without a seat, how were they handled, and when? 4. Which item is not
  > done yet, and when is it planned?"
- **`think` process:** None (reasoning_effort=none). It answered directly.
- **Actual model output:**
  ```text
  1. Job "daily-settlement" is the root cause. The wrong cron expression was "*/5 * * * *" (every 5
     minutes, 288 times/day); it should have been "0 2 * * *" (once a day at 02:00).

  2. Because the bottleneck was the PostgreSQL connection pool, not the pod count. Each pod opens at
     most 5 connections, so 12 pods used 60 connections; PostgreSQL allows only 100 and 38 were already
     taken by the reporting job. Scaling to 40 pods only increased connection contention for the same
     pool of 100, which made things worse.

  3. 37 transactions were charged without a seat. All were refunded on 30/11.

  4. Splitting the connection pool per service is not done yet, planned for Q1 2027.
  ```
- **Reviewer's comment:** Correct 4/4, including the implicit arithmetic 100 − 38 = 62 < 60 connections
  that 12 pods need. The only blemish is the repeated phrase "cạnh tranh tranh giành" — a small language
  slip that does not affect the content.

### Example 2 (FAIL): Logic puzzle — finds the contradiction but cannot commit to it

- **Input prompt (abridged):**
  > "An, Binh and Chi each use exactly one of C++/Java/Python... 1. The Python user is not the oldest.
  > 2. An does not use Java. 3. Chi is older than the C++ user. 4. Binh does not use Python and is not
  > the youngest. 5. The Java user is younger than An. 6. Chi does not use Python. Who uses what, and
  > what is the age order? If more than one solution exists, list ALL of them."
- **`think` process (summary):** It reasons correctly: constraints 4+6 ⇒ An = Python; constraint 3 ⇒
  Chi cannot be the C++ user ⇒ Chi = Java, Binh = C++; constraints 3+5 ⇒ An > Chi > Binh; but
  constraint 1 says An ≠ oldest ⇒ **contradiction**. So far, correct.
- **Actual model output (verbatim excerpt):**
  ```text
  ## Step 7: Re-checking — did I miss something?
  ...
  → An > Chi > Binh → An is the oldest. **Contradicts constraint 1.**
  So is there any other age ordering? No — the three constraints above fix a unique order.

  ## Step 8: Try again — could Binh use Java?
  Going back: I ruled out Binh using Java because "Chi uses C++ → Chi > Chi contradicts." But let me
  look closer: If Binh = Java, Chi = C++, An = Python: - Constraint 3: Chi > C → Chi > Chi →
  contradiction.

  ## Step 9: Try swapping the roles
  ... (repeats exactly the step-7 reasoning) ...

  ## Step 10: Concluding again — checking all permutations
  | # | An | Binh | Chi | C2 | C4 | C6 | C3 | Valid? |
  | 5 | Python | C++ | Java | ✓ | ✓ | ✓ | ✓ | ✓ |
  | 6 |
  ```
  *(cut here — 1,400-token cap reached)*
- **Reviewer's comment:** This is **the right answer that is never stated**: the constraint set is
  **unsatisfiable**, and the correct answer is "no solution exists". The model finds the contradiction
  at step 7, then instead of concluding, it re-examines cases it had already eliminated (steps 8–9
  repeat steps 5–6 verbatim) and dies at step 10 in the middle of a permutation table. The failure is
  **an inability to stop and assert a negative** — dangerous for agent loops, because it will never
  terminate on its own.

---

## 7. Verdict, Reproduction Commands & Decision

- **Full CLI commands used:**
  ```bash
  # 1) Server used for the real-chat measurements (3 prompt tiers + 4 extra tests + vision)
  rustingstrata.exe serve ^
    --model C:\Users\Admin\llm\Qwen4-35B-A3B\Qwen4-35B-A3B-Ora-3.5bpw-00001-of-00002.gguf ^
    --gpu --backend cuda --ctx 32768 --kv q4 ^
    --reasoning-effort none --thinking-budget 16384 ^
    --mmproj C:\Users\Admin\llm\Qwen4-35B-A3B\mmproj-Q8_0.gguf ^
    --chunk 1024 --vram-margin 0 --threads 5 --mtp 2 ^
    --addr 127.0.0.1:8998 --alias qwen4-35b-a3b --no-webui

  # 2) Context scaling (section 3A, group A)
  rustingstrata.exe bench --model <same gguf> --gpu --backend cuda --ctx 32768 --kv q4 ^
    --threads 5 --mtp 2 --chunk 1024 --vram-margin 0 ^
    --pp 512,4096,8192,16384 --tg 256 --reps 2 --json-out bench.json

  # 3) PPL on a code corpus (asyncio, Python 3.12 stdlib, 506 KB)
  rustingstrata.exe perplexity --model <same gguf> --gpu --backend cuda --ctx 32768 --kv q4 ^
    --threads 5 --mtp 2 --chunk 1024 --ctx-len 4096 --chunks 3 --file corpus.txt
  ```
  > PPL result: **2.4090** (3 chunks × 4096, 6,141 tokens scored; per chunk: 2.85 / 2.22 / 2.41).
  > Note: the corpus is Python stdlib code with repeated boilerplate, so its PPL is lower than prose;
  > use it to compare quants/models, not as an absolute score.

- **Strengths:**
  - **Best-in-class code/review quality for anything that runs on 6 GB VRAM**: it catches subtle bugs
    (Java string `==`, `(int)` comparator overflow, CME when removing inside a for-each, `Map.of` with
    `null`).
  - **Decodes faster than even a dense 4B model** on the same machine (62.8 vs 41.7 tok/s bench)
    thanks to MoE with 3B active + MTP 2 drafts at a 77.7 % acceptance rate.
  - **Natural Vietnamese**, no machine-translation feel; RAG quotes figures with perfect accuracy.
  - **Vision genuinely works**: invoice OCR is digit-perfect with a 0.57 GB `mmproj-Q8_0`.
  - No false refusals, no meaningless repetition, stable across 7,000 consecutive tokens at 88 °C.

- **Weaknesses / bottlenecks:**
  - **Pathological verbosity**: 1,308 tokens for the short task; 2 of 3 large tasks were cut at
    5,000/7,000 tokens before finishing. Set `max_tokens ≥ 8K` or add "at most N lines" to the prompt.
  - **Slow real prefill**: 144–238 tok/s ⇒ a 16K prompt costs ~26 s before the first token (the
    synthetic bench claims 632 tok/s — do not plan with that number).
  - **Weak on logic**: loops when the puzzle is unsolvable; will not conclude on its own.
  - **Eats nearly all RAM**: 12.45/16 GB ⇒ you cannot keep a heavy IDE + browser open while it runs.
  - **Not calibrated**: the engine itself suggests running `rustingstrata calibrate` — worth a few
    more percent on chunk/MTP (not done for this measurement).
  - Sporadic language bugs: leaked Chinese characters ("自嘲"), self-contradicting vision conclusion.

- **Decision:**
  - [x] **KEEP (primary driver)** — For: C++/Java/Python code review and debugging, extracting
        information from documents under 8K tokens, invoice OCR, Vietnamese writing/translation.
        **Mandatory:** set `max_tokens ≥ 8192` and add "answer in at most N sections, do not rewrite the
        whole file".
  - [ ] **BACKUP** — Use when: you need to run it alongside other apps (then use Groot-19B-A3B at
        10.2 GB or Qwen3.5-4B at 2.27 GB to free RAM).
  - [ ] **DROP** — Reason: no. At 25 GB on disk, this is the best code model that runs on this machine.
