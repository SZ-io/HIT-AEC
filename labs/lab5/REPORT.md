# Lab 5 — High-Load ML Cybersecurity Testbed Report

## 1. Lab Overview

This laboratory is a **hands-on load-testing and performance-engineering testbed** for an event-driven, AI-assisted cybersecurity pipeline. Rather than focusing on training complex deep-learning models, the lab stress-tests an ML detection pipeline under realistic and adversarial traffic, observes where and why it breaks, and systematically applies high-load ML infrastructure optimizations—micro-batching, compiled tree runtimes, decoupled dynamic-batching model serving, horizontal consumer-group scaling, and trace sampling—on a CPU-only machine running two lightweight Docker containers.

The testbed mirrors a real-world **SOC / SIEM streaming analytics pipeline** composed of four core layers:

1. **Load & Telemetry Generator (`Locust`)** — simulates corporate workstations and compromised hosts streaming security events at controllable rates and burst shapes.
2. **Event Streaming Broker (`Redpanda`)** — decouples event ingestion from ML analysis, buffers traffic spikes, and partitions streams for parallel consumption.
3. **ML Analyzer & Model Serving Layer (`AI Worker` + optional `Dynamic Batching Server`)** — encodes features, scores anomalies with `IsolationForest` (`sklearn` or compiled `Treelite`), and enriches detections with **MITRE ATT&CK** tactics and techniques.
4. **Observability & Benchmarking Stack (`ClickStack` + thin `Streamlit` companion)** — collects real-time **Metrics, Distributed Traces, and SIEM Alert Logs** via OpenTelemetry into ClickHouse, visualizes pipeline health live, and exports quantitative run comparisons.

---

## 2. Environment

- **OS:** Microsoft Windows 11 Pro (Build `10.0.26300`)
- **CPU:** 13th Gen Intel(R) Core(TM) i9-13900HX (24 physical cores / 32 logical processors)
- **RAM:** 32 GB (`33,288,056 KB` / 31.75 GiB visible)
- **Runtime & Infrastructure:** Docker Desktop (`lab5-redpanda`, `lab5-clickstack`), Python `3.12.6` via `uv 0.13.9`, `IsolationForest` (250 trees, synthetic `Test F1 = 1.0000`, Treelite `max_abs_diff = 2.98e-09`)

---

## 3. Tools Warm-up (Part 1)

1. **Streamlit Offline CPU Benchmark (`1.1`):**
   - In the Streamlit Tab 1 interactive benchmark: `sklearn-single` (batch 1) = **16.8 events/s**; `treelite (1T)` (batch 64) = **12,776.7 events/s**.
   - In the `uv run lab5-train` median benchmark: `sklearn-single` (batch 1) = **6.7 events/s** (`148.3694 ms/event`); `treelite (1T)` (batch 64) = **5,999.5 events/s** (`0.1667 ms/event`); `treelite (auto)` (batch 64) = **31,858.2 events/s** (`0.0314 ms/event`).

2. **Locust (`1.2`, `run_id = warmup`):**
   - **5 users** (after 20 s): **25 RPS**, **0%** failures, **95th percentile = 18 ms**.
   - **40 users** (after 30 s): **200 RPS**, **0%** failures, **95th percentile = 36–38 ms**.

3. **ClickStack Dashboards (`1.3`):**
   - Highest Worker Utilization (Tile 5) during warm-up: **~4.1%** in the live chart (`4.3%` peak in ClickHouse). Produced and Processed lines overlapped cleanly and Consumer Lag stayed near 0 (max `28` events).

4. **ClickStack Logs (`1.4`, `T1110:BruteForce`):**
   - Selected alert (`EventName:"security.anomaly"`): `host.name = win-11`, `user.name = user_074`, `mitre.technique = T1110:BruteForce`, `ml.anomaly_score = 0.05438`.

5. **ClickStack Traces (`1.5`, trace `79e39733d4910f4752a5c881f3bca606`, total `22.2 ms`):**
   - Queue wait time: **~9.45 ms** gap between `produce.security_event` (`11.14 ms`) end and `worker.process_batch` start on the waterfall (correlated log `lab5.queue_wait_ms = 19.94 ms`).
   - Worker batch processing (`worker.process_batch`): **1.61 ms** (`lab5.batch_size = 5`, `lab5.inference_ms = 0.775 ms`).

6. **Streamlit Run Comparison (`1.6`):**
   - `warmup` SLA status: **PASS** — decided by **both** `p95_e2e_ms = 48.35 ms` (≤ 1000 ms) and `max_consumer_lag = 28` (≤ 500 events).

---

## 4. Reference Experiments (Part 2)

All 6 reference stages (`exp0_baseline` through `exp5_dynbatch`) were executed and exported to [`exports/lab5_comparison.csv`](exports/lab5_comparison.csv).

| `run_id` | Engine | Workers | SLA | Peak EPS | Max Lag | Max Util (%) | Mean Queue Wait (ms) | Mean Inference (ms) | p95 E2E (ms) |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| `exp0_baseline` | `sklearn-single` | 1 | **FAIL** | 18.2 | 3,004 | 98.0 | 21,985.54 | 54.57 | 50,848.81 |
| `exp1_batch` | `sklearn-batch` | 1 | **PASS** | 206.9 | 35 | 25.3 | 30.75 | 4.09 | 90.51 |
| `exp2_treelite` | `treelite` | 1 | **PASS** | 204.1 | 20 | 3.6 | 28.84 | 0.16 | 48.93 |
| `exp3_one_worker` | `treelite` | 1 | **FAIL** | 431.8 | 16,860 | 95.6 | 13,044.04 | 0.12 | 28,987.34 |
| `exp4_scaled` | `treelite` | 4 | **PASS** | 1,015.5 | 160 | 57.4 | 52.38 | 0.17 | 144.12 |
| `exp5_dynbatch` | `remote` | 4 | **PASS** | 1,023.3 | 448 | 79.5 | 197.43 | 2.06 | 957.70 |

### Stage-by-Stage Progression
- **Stage 0 (`exp0_baseline`):** Scoring one event at a time with `sklearn-single` saturates the single worker at `98.0%` utilization (`18.2 EPS` max), causing a `3,004`-event backlog and `50.8 s` p95 latency while Locust still reports `0%` HTTP failures.
- **Stage 1 (`exp1_batch`):** Enabling micro-batching (`batch_size=64` with `sklearn-batch`) amortizes Python/sklearn per-call overhead, cutting `mean_inference_ms` from `54.57 ms` to `4.09 ms` and restoring SLA (`p95 = 90.51 ms`, `max_lag = 35`).
- **Stage 2 (`exp2_treelite`):** Replacing `sklearn` with compiled C++ `treelite` drops `mean_inference_ms` further to `0.16 ms` and reduces peak worker utilization from `25.3%` to `3.6%`, freeing substantial CPU headroom.
- **Stage 3 (`exp3_one_worker`):** Adding a `2 ms` simulated external threat-intel lookup (`--enrich-ms 2`) and increasing load (`attack_surge` with `--produce-batch 5` on `secops.raw.4p`) caps one worker at ~500 EPS; lag explodes to `16,860` events and p95 reaches `28.99 s`.
- **Stage 4 (`exp4_scaled`):** Scaling horizontally to `--workers 4` on the 4-partition topic (`secops.raw.4p`) raises aggregate capacity to ~2,000 EPS, absorbing the `1,015.5 EPS` peak with `160` max lag and `144.12 ms` p95 latency (`PASS`).
- **Stage 5 (`exp5_dynbatch`):** Offloading inference to `lab5-server` (`--max-batch-size 64`, `--max-wait-ms 15`) coalesced `2,847` HTTP requests into `2,112` batches (`avg_dynamic_batch_rows = 15.9`, `total_rows = 33,525` via `/health`). It passed SLA (`p95 = 957.70 ms`, `max_lag = 448`), though HTTP + batching wait raised `mean_inference_ms` from `0.17 ms` to `2.06 ms`.

### Reproducible Commands

```bash
# Stage 0 — exp0_baseline
uv run lab5-worker --engine sklearn-single --batch-size 1 --topic secops.raw.1p --run-id exp0_baseline
uv run locust -f src/lab5/locustfile.py --shape burst --target-topic secops.raw.1p --run-id exp0_baseline --autostart --autoquit 15

# Stage 1 — exp1_batch
uv run lab5-worker --engine sklearn-batch --batch-size 64 --topic secops.raw.1p --run-id exp1_batch
uv run locust -f src/lab5/locustfile.py --shape burst --target-topic secops.raw.1p --run-id exp1_batch --autostart --autoquit 15

# Stage 2 — exp2_treelite
uv run lab5-worker --engine treelite --batch-size 64 --threads 1 --topic secops.raw.1p --run-id exp2_treelite
uv run locust -f src/lab5/locustfile.py --shape burst --target-topic secops.raw.1p --run-id exp2_treelite --autostart --autoquit 15

# Stage 3 — exp3_one_worker
uv run lab5-worker --engine treelite --batch-size 16 --threads 1 --enrich-ms 2 --topic secops.raw.4p --workers 1 --run-id exp3_one_worker
uv run locust -f src/lab5/locustfile.py --shape attack_surge --produce-batch 5 --target-topic secops.raw.4p --run-id exp3_one_worker --autostart --autoquit 15

# Stage 4 — exp4_scaled
uv run lab5-worker --engine treelite --batch-size 16 --threads 1 --enrich-ms 2 --topic secops.raw.4p --workers 4 --run-id exp4_scaled
uv run locust -f src/lab5/locustfile.py --shape attack_surge --produce-batch 5 --target-topic secops.raw.4p --run-id exp4_scaled --autostart --autoquit 15

# Stage 5 — exp5_dynbatch
uv run lab5-server --max-batch-size 64 --max-wait-ms 15 --threads 1
uv run lab5-worker --engine remote --batch-size 16 --enrich-ms 2 --topic secops.raw.4p --workers 4 --run-id exp5_dynbatch
uv run locust -f src/lab5/locustfile.py --shape attack_surge --produce-batch 5 --target-topic secops.raw.4p --run-id exp5_dynbatch --autostart --autoquit 15
```

![ClickStack Dashboard during exp0_baseline](report_assets/clickstack_dashboard.png)

![3-Service Trace Waterfall for exp5_dynbatch](report_assets/trace_waterfall.png)

![Streamlit Run Comparison Summary](report_assets/streamlit_summary.png)

---

## 5. Own Experiment (Part 3)

**Question:** How many workers are actually needed to pass the SLA under `attack_surge` (`--produce-batch 5`, `--enrich-ms 2`) on `secops.raw.4p`: are 2 or 3 workers enough, or do we need 4?

**Hypothesis (with a reason):** One worker handles at most ~500 EPS due to the `2 ms` enrichment wait. Because `attack_surge` peaks around `1,015 EPS` (observed in `exp4_scaled`), **2 workers** (~1,000 EPS) will be right at saturation and fail SLA, whereas **3 workers** (~1,500 EPS) should have enough aggregate capacity to pass SLA with low lag and `p95 < 1000 ms`.

**Load (exact Locust command):**
```bash
uv run locust -f src/lab5/locustfile.py --shape attack_surge --produce-batch 5 --target-topic secops.raw.4p --run-id <run_id> --autostart --autoquit 15
```

**Before (exact worker command, `custom_w2_1` and `custom_w2_2`):**
```bash
uv run lab5-worker --engine treelite --batch-size 16 --threads 1 --enrich-ms 2 --topic secops.raw.4p --workers 2 --run-id custom_w2_1
```

**Change:** Increase `--workers` from `2` to `3` (`custom_w3_1`, `custom_w3_2`), keeping all other flags identical.

**After (exact worker command, `custom_w3_1` and `custom_w3_2`):**
```bash
uv run lab5-worker --engine treelite --batch-size 16 --threads 1 --enrich-ms 2 --topic secops.raw.4p --workers 3 --run-id custom_w3_1
```

| `run_id` | Workers | SLA | Peak EPS | Max Lag | Max Util (%) | Mean Queue Wait (ms) | p95 E2E (ms) |
|---|---:|---|---:|---:|---:|---:|---:|
| `custom_w2_1` | 2 | **FAIL** | 870.9 | 4,417 | 97.5 | 2,663.80 | 8,949.72 |
| `custom_w2_2` | 2 | **FAIL** | 879.0 | 3,892 | 97.5 | 2,470.67 | 8,989.15 |
| `custom_w3_1` | 3 | **FAIL** | 888.2 | 3,800 | 66.0 | 2,059.35 | 8,789.13 |
| `custom_w3_2` | 3 | **FAIL** | 880.2 | 4,028 | 65.7 | 2,126.19 | 8,873.33 |

**Conclusion: Rejected.** Even though 3 workers have `1,500 EPS` of *theoretical* aggregate capacity, both `custom_w3_1` and `custom_w3_2` still **FAILED** the SLA (`max_consumer_lag = 3,800–4,028`, `p95_e2e_ms = 8,789–8,873 ms`). The reason is **Kafka partition-to-consumer imbalance**: `secops.raw.4p` has **4 partitions**, so with 3 workers, two workers receive 1 partition each while **one worker is assigned 2 partitions** (50% of the traffic, ~508 EPS peak) and saturates at its 500 EPS ceiling! Only `--workers 4` (`exp4_scaled`) assigns exactly 1 partition per worker and passes SLA (`p95 = 144.12 ms`, `max_lag = 160`).

![ClickStack Dashboard for custom_w2_1](report_assets/custom_experiment.png)

---

## 6. Analysis Questions (Part 4)

1. **Async blind spot:**
   In `exp0_baseline`, Locust reported **0% failures** and normal HTTP response times (~20–34 ms) while the pipeline was failing SLA (`p95 = 50.85 s`, `lag = 3,004`). Locust only measures how fast Redpanda's HTTP Pandaproxy accepts and buffers the message into Kafka—not how fast downstream workers drain and score it. An asynchronous queue decouples ingestion from processing, so the producer sees healthy ACKs even when the consumer is collapsing.

2. **Little's Law (`exp0_baseline`):**
   Using Little's Law ($L = \lambda W \Rightarrow W \approx L / \lambda$):
   $$\frac{\text{max\_consumer\_lag}}{\text{avg\_throughput\_eps}} = \frac{3,004}{16.9} \approx 177.8\text{ s}$$
   The observed `max_e2e_ms` / `p95_e2e_ms` is `50.85 s` (`mean_e2e_ms = 22.04 s`), which is on the same order of tens of seconds (the ratio using `max_consumer_lag` is higher because lag peaks at the end of the 15 s burst while `avg_throughput_eps` averages over the entire run). Latency was overwhelmingly dominated by **queue wait** (`mean_queue_wait_ms = 21,985.54 ms`, **99.75%** of `mean_e2e_ms = 22,040.68 ms`) rather than inference (`54.57 ms`).

3. **Batching vs compilation:**
   **Micro-batching (`exp0 -> exp1`)** reduced `mean_inference_ms` far more in absolute terms: from `54.57 ms` down to `4.09 ms` (a **50.48 ms / 13.3x** reduction), whereas compilation (`exp1 -> exp2`) reduced it from `4.09 ms` to `0.16 ms` (a **3.93 ms / 25.6x** reduction). The offline CPU benchmark confirms this: moving `sklearn` from batch 1 (`148.37 ms/event`) to batch 64 (`0.99 ms/event`) eliminates Python/sklearn per-call overhead (~147 ms saved per event), while switching `batch 64` to `treelite (1T)` saves another `0.83 ms/event` (`0.1667 ms/event`).

4. **Amdahl's Law:**
   In the offline benchmark for `treelite (auto)` at batch 64: `preprocess_ms = 0.37 ms`, `inference_ms = 1.64 ms`, total = `2.01 ms`.
   - Preprocessing share: $0.37 / 2.01 = \mathbf{18.4\%}$.
   - Maximum theoretical speedup if inference took 0 ms: $1 / 0.184 = \mathbf{5.43\times}$.
   - In `exp3_one_worker`, the bottleneck is **not** ML inference (`mean_inference_ms = 0.12 ms`) or preprocessing (`0.01 ms`), but the **`2 ms` external enrichment lookup** (`mean_enrich_ms = 2.04 ms`, >94% of per-event service time) which caps one worker at 500 EPS. Making the ML model infinitely fast would save only `0.12 ms` per event and would not fix the `16,860`-event lag.

5. **Model server (`exp5_dynbatch` vs `exp4_scaled`):**
   `mean_inference_ms` increased from `0.17 ms` in `exp4_scaled` to `2.06 ms` in `exp5_dynbatch` (**+1.89 ms**, or **12.1x** higher), and `p95_e2e_ms` rose from `144.12 ms` to `957.70 ms`. This happens because every worker batch now pays HTTP serialization/network round-trip overhead plus up to `max_wait_ms = 15 ms` waiting to coalesce requests on the server. A separate model server is still the right choice when the model is **large** (e.g., deep neural nets / LLMs / GPU models) that cannot be replicated in every worker's RAM/VRAM, or when you need independent GPU scaling and centralized model versioning.

6. **Partitions and threads:**
   - Running `--workers 4` on `secops.raw.1p` (which has only **1 partition**) would leave **3 workers completely idle**, because Kafka assigns at most one consumer per partition within a consumer group.
   - We use `--threads 1` when running multiple worker processes to avoid **CPU thread oversubscription**: if 4 worker processes each spawned 32 OpenMP/Treelite threads (`4 x 32 = 128` threads on 32 logical cores), thread contention and context switching would degrade latency and throughput.

7. **Your experiment:**
   - **Biggest surprise:** `custom_w3_1` and `custom_w3_2` (`--workers 3`) failed the SLA almost as badly as `--workers 2` (`p95 ~8.8 s` vs `~8.9 s`, `lag ~3,800–4,000`) despite having `1,500 EPS` of theoretical capacity—proving that Kafka partition count (`4`) dictates consumer scaling granularity (`3` workers leaves one worker handling 2 partitions).
   - **If traffic grew another 10x (~10,000 EPS):** First, increase topic partitions (e.g., from `4` to `16` or `32`) and scale workers accordingly (`16–32` workers, since `--enrich-ms 2` limits each worker to 500 EPS). Second, **async/batched I/O** for the threat-intel lookup (caching or concurrent async lookups instead of blocking `2 ms` per event) would raise per-worker throughput far above 500 EPS without needing as many workers.
