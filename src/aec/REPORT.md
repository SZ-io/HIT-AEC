# Account Takeover Shield — Final Evaluation Report

> **Course:** AI in Cybersecurity, Faculty of Sciences, Holon Institute of Technology (HIT)  
> **Authors:** Matan Elgrissi (`@SZ-io`) & Or Simovich (`@orsimo1234`)  
> **Frozen System Commit:** `a9ff46f` (Milestones 1–6 complete; `test` split opened once for Milestone 7)  
> **Evaluation Seeds:** `[42, 43, 44, 45, 46]` (`seed 42` loads the committed models in `models/saved/`; `seeds 43–46` retrain all 6 models with exact frozen hyperparameters)

---

## 1. Executive Summary

Account Takeover Shield monitors every login, compares it to the user's learned behaviour, combines **6 unsupervised models across 3 families**, maps scores to a calibrated `0–1` scale, responds with **4 tiered actions** (`allow`, `monitor`, `extra_verification`, `block`), and attaches plain-English explanations plus MITRE ATT&CK tags (`T1110 Brute Force`, `T1078 Valid Accounts`, or `No technique matched`).

On the **frozen 5-seed final `test` evaluation** (thresholds chosen strictly on `validation` at `≤1%` false alarms, never tuned on `test`):

- **Simple rule baseline (`at_least_two_rules`):** catches **`37.1%`** of attacks (`74.2/200`, `36.0–37.5%`), false alarm rate **`0.22%`**, ROC AUC **`0.680`**.
- **Best single stable model (`Isolation Forest`):** catches **`42.4%`** (`84.8/200`, `37.0–47.5%`), false alarm rate **`0.83%`**, ROC AUC **`0.940`**.
- **6-model average (`combined_average`):** catches **`53.6%`** (`107.2/200`, `48.0–60.0%`), false alarm rate **`1.90%`**, ROC AUC **`0.940`** — a **`+16.5 pp`** recall gain over rules (and **`+11.2 pp`** over Isolation Forest), though with a higher false alarm rate due to temporal calibration drift.
- **Live safety rule ensemble (`combined_safety_rule`, `SAFETY_THRESHOLD = 0.99`):** catches **`51.7%`** (`103.4/200`, `45.0–57.0%`), false alarm rate **`2.06%`**, ROC AUC **`0.940`**.
- **Unseen attacks (leave-one-attack-out, frozen `seed 42`):** **6-model average catches `52.5%`** on average across held-out attack types, outperforming the best single model chosen on the other 4 types (**`38.0%`**) and simple rules (**`37.5%`**).
- **4-level user friction (5-seed `test` mean):** **`90.0%`** of harmless logins are allowed silently and **`7.1%`** are silently monitored (**`97.1%`** uninterrupted); **`1.5%`** are asked to verify and **`1.3%`** are blocked, while **`56.4%`** of attacks are stopped (`verify + block`) and **`81.5%`** are at least monitored.
- **Live CPU speed:** full `Detector.score()` (features + all 6 models + calibration + decision + explanation) takes **`18.36 ms` mean** (`18.09 ms` median, `20.40 ms` p95) per login on a single CPU thread.

> **Honest headline:** Combining diverse models dramatically improves detection of stealthy attacks that rules miss (`known_network`: `37.0%` avg / `56.0%` classical vs `0.0%` rules; `slow_attack`: `54.0%` vs `6.0%` rules). However, **mimic attacks remain hard (`11–12%`)**, **validation-tuned `≤1%` FAR thresholds drifted upward on `test` (`1.90–4.11%` for most ML models)**, **standalone `zlib` compression is weak (`7.2%`)**, and the **plain 6-model average outperformed the `0.99` safety rule on `test`**.

---

## 2. Frozen Evaluation Protocol & No-Leakage Guarantees

1. **Frozen architecture:** All code, features, hyperparameters, calibrator logic, safety rule (`SAFETY_THRESHOLD = 0.99`), and decision thresholds were frozen at `main` commit `a9ff46f` before opening the `test` split.
2. **Time-based split (24 weeks, 15 users per seed):**
   - `train`: `~3,144` logins (`3,104` harmless + `40` attacks). Models train **strictly on harmless logins**; attacks stay in user history only as realistic past events.
   - `validation`: `~1,096` logins (`~1,021` harmless + `75` attacks, `15` per type). Used exclusively for `ScoreCalibrator` (eCDF), threshold selection (`≤1%` FAR), and 4-level decision thresholds.
   - `test`: `~1,208` logins (`~1,008` harmless + `200` attacks, `40` per type). Touched once for Milestone 7 reporting.
3. **Identical feature pipeline:** Both offline evaluation and the live FastAPI service call `features/login_features.py` (`12` behavioural features).
4. **No label leakage in explanations:** `service/explain.py` uses only the 12 features and a pre-login snapshot of the user's history.
5. **Reproducibility:** Five seeds (`42–46`) measure variance rather than relying on a single lucky run.

```bash
# Reproduce all Milestone 7 experiments from src/aec:
python -m evaluation.final_test
python -m evaluation.ablation
python -m evaluation.unseen_attacks
python -m evaluation.friction_speed
```

---

## 3. Lab 2 "Before" Baseline vs. Full System

Our Lab 2 prototype (`src/aec/baseline/results.json` and `baseline/stability_results.json`) revealed why a small single-run benchmark cannot be trusted:

| Dimension | Lab 2 Baseline ("Before") | Account Takeover Shield ("After") |
|---|---|---|
| Test logins / attacks | `208` logins, **`8` attacks** | `~1,208` logins/seed, **`200` attacks/seed** (`40` per type) |
| Attack scenarios | Single simple synthetic style | `5` distinct types (`impossible_travel`, `password_guessing`, `mimic`, `known_network`, `slow_attack`) |
| Harmless surprises | Minimal variation | `4` types (`business_trip`, `new_device`, `late_work`, `forgotten_password`) |
| Stability | 100-run IF: avg **`3.4/8`** (`0–7`), `5.03` FA (`1–13`); 20 paired runs: IF **`3.05/8`** vs AE **`2.1/8`** | 5 seeds (`42–46`) across all 6 models + ensembles |
| Simple rule comparison | Unknown-IP rule: `8/8` caught, **`22.87` FA** (`11.4%`) | `at_least_two_rules`: `37.1%` caught, **`0.22%` FA** |
| Models & output | Raw IF/AE binary flags | 6 models (3 families), `0–1` eCDF calibration, 4 decision levels, explanations, MITRE tags, live API + dashboard |

---

## 4. Final Test Results (5 Seeds `42–46`)

Thresholds were selected on each seed's `validation` split (`≤1%` false alarm rate) and frozen before scoring `test`. Because `test` falls later in time with more attack logins in history, actual `test` FAR can drift above or below `1%`.

### 4.1 Overall Performance on `test` (5-Seed Mean, Min–Max)

| Method | Test Caught (of 200) | Test FAR (of ~1,008) | Test ROC AUC | Val Caught (%) | Val AUC |
|---|---:|---:|---:|---:|---:|
| At least two rules | 37.1% (36.0–37.5) | 0.22% (0.10–0.40) | 0.680 (0.68–0.69) | 38.9% | 0.690 |
| Isolation Forest | 42.4% (37.0–47.5) | **0.83%** (0.49–1.19) | **0.940** (0.92–0.95) | 40.5% | 0.940 |
| Local Outlier Factor | 34.5% (20.5–46.5) | 3.21% (1.39–4.70) | 0.830 (0.81–0.85) | 29.1% | 0.860 |
| Gaussian Mixture | 49.7% (36.0–63.0) | 4.11% (1.57–6.56) | 0.900 (0.87–0.91) | 43.7% | 0.930 |
| Autoencoder | 41.4% (35.0–45.5) | 1.52% (0.89–2.00) | 0.920 (0.91–0.93) | 38.7% | 0.910 |
| Variational AE | 49.4% (37.5–54.5) | 2.22% (1.09–3.52) | 0.910 (0.90–0.93) | 41.9% | 0.910 |
| Compression (`zlib`, raw logins) | 7.2% (6.0–8.5) | 1.43% (0.00–2.90) | 0.830 (0.79–0.87) | 7.7% | 0.840 |
| Classical family avg (`IF+LOF+GMM`) | 53.0% (49.5–55.5) | 1.88% (1.27–2.29) | 0.930 (0.92–0.94) | 48.8% | 0.940 |
| Classical + Neural avg | 53.5% (48.5–60.5) | 2.14% (1.37–2.98) | 0.930 (0.92–0.94) | 47.5% | 0.940 |
| **Combined (avg, 6 models)** | **53.6%** (48.0–60.0) | 1.90% (1.27–2.58) | **0.940** (0.92–0.95) | 45.1% | 0.940 |
| Combined (safety rule, `>0.99`) | 51.7% (45.0–57.0) | 2.06% (1.47–2.78) | **0.940** (0.92–0.95) | 46.1% | 0.940 |

*Note on the frozen `seed 42` models committed in `models/saved/`:* `combined_safety_rule` caught `90/200` (`45.0%`, FAR `1.69%`, AUC `0.9211`); `combined_average` caught `105/200` (`52.5%`, FAR `2.58%`, AUC `0.9231`); `isolation_forest` caught `74/200` (`37.0%`, FAR `0.89%`, AUC `0.9204`).

### 4.2 Recall by Attack Type (5-Seed Mean %, 40 Attacks per Type per Seed)

![Final Test Evaluation: Attacks Caught by Type](docs/charts/test_by_attack_type.png)

| Method | `impossible_travel` | `password_guessing` | `mimic` | `known_network` | `slow_attack` |
|---|---:|---:|---:|---:|---:|
| At least two rules | **100.0%** | 74.0% | 5.5% | 0.0% | 6.0% |
| Isolation Forest | 98.0% | 61.5% | 1.5% | 27.0% | 24.0% |
| Local Outlier Factor | 65.5% | 48.5% | 5.0% | 44.0% | 9.5% |
| Gaussian Mixture | 83.5% | 64.5% | **14.0%** | 51.5% | 35.0% |
| Autoencoder | 86.5% | 53.0% | 12.0% | 17.5% | 38.0% |
| Variational AE | 91.5% | **74.5%** | 9.0% | 24.5% | 47.5% |
| Compression (`zlib`) | 22.0% | 10.5% | 0.5% | 0.0% | 3.0% |
| Classical family avg | 95.0% | 66.5% | 7.0% | **56.0%** | 40.5% |
| Classical + Neural avg | 94.0% | 72.0% | 10.5% | 42.5% | 48.5% |
| **Combined (avg, 6 models)** | 97.0% | 68.0% | 12.0% | 37.0% | **54.0%** |
| Combined (safety rule, `>0.99`) | 96.0% | 71.0% | 11.0% | 34.5% | 46.0% |

**Safety rule triggers on `test` (`>0.99` in 2+ distinct families):**
`seed 42`: `78/200` attacks, `14/1,008` harmless | `seed 43`: `94/200`, `17/1,022` | `seed 44`: `84/200`, `13/1,018` | `seed 45`: `88/200`, `22/1,000` | `seed 46`: `102/200`, `23/1,006`.

---

## 5. Ablation Study: What Each Layer Adds

No re-tuning was performed; every stage reuses `evaluation/final_test/summary.json`.

![Ablation Study on Final Test](docs/charts/ablation.png)

| Stage | Test Caught (min–max) | Step Change | Test FAR | Test AUC |
|---|---:|---:|---:|---:|
| 1. Simple rules (`2+` rules) | 37.1% (36.0–37.5) | — | 0.22% | 0.680 |
| 2. Isolation Forest | 42.4% (37.0–47.5) | **+5.3 pp** | 0.83% | 0.940 |
| 3. Classical family (`IF + LOF + GMM`) | 53.0% (49.5–55.5) | **+10.6 pp** | 1.88% | 0.930 |
| 4. + Neural family (`+ AE + VAE`) | 53.5% (48.5–60.5) | +0.5 pp | 2.14% | 0.930 |
| 5. + Compression (`6-model avg`) | **53.6%** (48.0–60.0) | +0.1 pp | 1.90% | **0.940** |
| 6. + Safety rule (`>0.99`, 2+ families) | 51.7% (45.0–57.0) | −1.9 pp | 2.06% | **0.940** |

**Key takeaways:**
- **Biggest jump (`+10.6 pp`):** moving from a single Isolation Forest to the 3-model classical family (`IF + LOF + GMM`), driven largely by `known_network` (`27.0% → 56.0%`) and `slow_attack` (`24.0% → 40.5%`).
- **Neural diversity helps specific attacks:** adding `AE + VAE` only adds `+0.5 pp` headline recall, but lifts `slow_attack` (`40.5% → 48.5%`) and `mimic` (`7.0% → 10.5%`).
- **Safety rule trade-off:** originally at `0.95`, the safety rule fired on `63/1,021` (`6.2%`) harmless validation logins and pushed thresholds up. Raising it to `0.99` (1% per-family tail) fixed most of the validation loss, yet on `test` the **simpler 6-model average still beat it by `+1.9 pp` with slightly lower FAR (`1.90%` vs `2.06%`)**.

---

## 6. Unseen Attack Test (Leave-One-Attack-Out)

For each attack type `A`, we ignored `A` on `validation`, picked the single best model on the remaining 4 attack types, and evaluated all methods on the held-out `40` attacks of type `A` in `test` (frozen `seed 42`).

![Leave-One-Attack-Out Unseen Attack Test](docs/charts/unseen_attacks.png)

| Held-out Attack | Best Single (other 4 val) | Best Single | Combined Avg | Safety Rule | Rules (`2+`) |
|---|---|---:|---:|---:|---:|
| `impossible_travel` | Gaussian Mixture | 77.5% (31/40) | **97.5%** (39/40) | **97.5%** (39/40) | 100.0% (40/40) |
| `password_guessing` | Autoencoder | 57.5% (23/40) | **75.0%** (30/40) | 65.0% (26/40) | 80.0% (32/40) |
| `mimic` | Gaussian Mixture | **10.0%** (4/40) | **10.0%** (4/40) | 5.0% (2/40) | 2.5% (1/40) |
| `known_network` | Autoencoder | 20.0% (8/40) | **40.0%** (16/40) | 32.5% (13/40) | 0.0% (0/40) |
| `slow_attack` | Autoencoder | 25.0% (10/40) | **40.0%** (16/40) | 25.0% (10/40) | 5.0% (2/40) |
| **Average (5 types)** | — | **38.0%** | **52.5%** | **45.0%** | **37.5%** |

Picking a single "winner" model fails whenever the next attack differs from past attacks (`38.0%`), whereas the 6-model ensemble stays robust (`52.5%`, **`+14.5 pp`** over best single and **`+15.0 pp`** over simple rules).

---

## 7. User Friction & Speed (CPU vs. RTX 4050 GPU)

### 7.1 Four-Level User Friction on Final `test` (5-Seed Mean)

| Decision | Harmless Logins (`1,010.8`) | Attacks (`200.0`) | Real-World Meaning |
|---|---:|---:|---|
| **`allow`** | **910.2 (90.0%)** | 37.0 (18.5%) | Zero interruption |
| **`monitor`** | **72.0 (7.1%)** | 50.2 (25.1%) | Logged silently; zero interruption |
| **`extra_verification`** | 15.4 (1.5%) | **31.2 (15.6%)** | MFA / step-up check |
| **`block`** | 13.2 (1.3%) | **81.6 (40.8%)** | Stopped with SOC alert |

- **Harmless surprise breakdown (5-seed mean %):**
  - `normal`: `91.2%` allow, `6.5%` monitor, `1.3%` verify, `1.0%` block
  - `business_trip`: `71.6%` allow, `12.8%` monitor, `7.8%` verify, `7.8%` block
  - `new_device`: `64.0%` allow, `26.0%` monitor, `8.0%` verify, `2.0%` block
  - `late_work`: `76.6%` allow, `16.9%` monitor, `1.3%` verify, `5.2%` block
  - `forgotten_password`: `72.4%` allow, `18.4%` monitor, `4.0%` verify, `5.3%` block
- **Attack breakdown (`verify + block` / `at least monitored`):**
  - `impossible_travel`: **`97.5%`** stopped (`90.0%` block, `7.5%` verify), **`100.0%`** at least monitored (`0.0%` allowed!)
  - `password_guessing`: **`76.0%`** stopped (`60.5%` block, `15.5%` verify), `96.5%` at least monitored
  - `slow_attack`: **`55.0%`** stopped (`25.0%` block, `30.0%` verify), `87.5%` at least monitored
  - `known_network`: **`40.5%`** stopped (`22.0%` block, `18.5%` verify), `76.5%` at least monitored
  - `mimic`: `13.0%` stopped (`6.5%` block, `6.5%` verify), `47.0%` at least monitored (`53.0%` allowed)

### 7.2 Live CPU Inference Latency (Committed Models)

Measured on Windows 11, Intel Core i9-13900HX (24 cores / 32 logical threads), 32 GB RAM:

| Model | Single Login Mean (ms) | Single Login p95 (ms) | Full `test` Batch (`1,208`) ms/login |
|---|---:|---:|---:|
| Isolation Forest | 9.808 | 10.402 | 0.0250 |
| Local Outlier Factor | 0.362 | 0.520 | 0.0316 |
| Gaussian Mixture | 0.152 | 0.204 | 0.0073 |
| Autoencoder (5 nets, `float64`) | 3.464 | 3.856 | 3.4213* |
| Variational AE (5 nets, `float64`) | 3.414 | 3.857 | 3.3197* |
| Compression (`zlib`, raw logins) | **0.062** | **0.079** | 0.0622 |
| **Full `Detector.score()` (end-to-end)** | **18.363** | **20.403** | — (`median: 18.089 ms`) |

*\*AE and VAE intentionally score one login at a time inside `raw_scores()` to guarantee exact single-vs-batch reproducibility.*

### 7.3 CPU vs. Real GPU Benchmark (NVIDIA GeForce RTX 4050 Laptop GPU)

To test the exact trade-off studied in **Lab 5 (Accelerated AI)** without modifying `src/aec/.venv` or `requirements.txt`, we ran an isolated `PyTorch 2.16.0+cu132` (`CUDA 13.2`) benchmark comparing the **Intel Core i9-13900HX CPU** against the **NVIDIA GeForce RTX 4050 Laptop GPU (6 GB)** on the exact `Autoencoder` (`12→32→8→32→12`) and `VAE` (`12→32→6→32→12`) architectures:

![CPU vs RTX 4050 GPU Benchmark](docs/charts/cpu_vs_gpu.png)

**Training (`150` epochs, `3,104` harmless logins — lower is faster):**

| Model | Precision | Batch Size | CPU (s) | RTX 4050 GPU (s) | GPU Speedup (`CPU/GPU`) |
|---|---|---:|---:|---:|---:|
| Autoencoder | `float32` | 32 | **6.30** | 13.91 | 0.45× |
| Autoencoder | `float32` | 256 | **0.99** | 1.90 | 0.52× |
| Autoencoder | `float64` | 32 | **6.07** | 14.52 | 0.42× |
| VAE | `float32` | 32 | **9.96** | 23.03 | 0.43× |
| VAE | `float32` | 256 | **1.61** | 3.32 | 0.48× |

**Inference (`ms / login`, lower is faster):**

| Model | Precision | Batch Size | CPU (ms/login) | RTX 4050 GPU (ms/login) | GPU Speedup (`CPU/GPU`) |
|---|---|---:|---:|---:|---:|
| Autoencoder | `float32` | 1 (live) | **0.02516** | 0.10734 | 0.23× |
| Autoencoder | `float32` | 64 | **0.00052** | 0.00210 | 0.25× |
| Autoencoder | `float32` | 1,024 | 0.00018 | **0.00016** | **1.15×** |
| Autoencoder | `float32` | 10,000 | 0.00004 | **0.00001** | **2.75×** |
| VAE | `float32` | 1 (live) | **0.07167** | 0.18511 | 0.39× |
| VAE | `float32` | 64 | **0.00095** | 0.00303 | 0.31× |
| VAE | `float32` | 1,024 | **0.00016** | 0.00027 | 0.59× |
| VAE | `float32` | 10,000 | 0.00004 | **0.00002** | **1.85×** |
| Autoencoder | `float64` | 1 (live) | **0.04023** | 0.13210 | 0.30× |
| Autoencoder | `float64` | 1,024 | **0.00025** | 0.00032 | 0.76× |

**Takeaway (why CPU is the right default for this product):**
- For **12-feature tabular networks**, CUDA kernel-launch overhead dominates both training (`0.42–0.52×` — CPU is ~2× faster) and live single-login scoring (`batch=1`: CPU is **2.6–4.3× faster**).
- The GPU **crossover** only appears at large batch sizes: `batch=1,024` for `Autoencoder float32` (`1.15×`) and `batch=10,000` (`2.75×` for Autoencoder, `1.85×` for VAE). That directly confirms the Lab 5 Accelerated AI principle: choose hardware based on workload size and batching, not hype.

---

## 8. Explainability, MITRE ATT&CK & Live Demo

Every alert returned by `POST /login` and stored in SQLite includes:
- Normalized `0–1` risk score, per-model scores across all 6 models, and safety-rule flag.
- Plain-English reasons with signed impact bars (blue raised risk, green lowered risk), derived strictly from features and pre-login history.
- Network familiarity (`Known` / `New`).
- Rule-based MITRE ATT&CK mapping: **`T1110 Brute Force`** (elevated failed attempts), **`T1078 Valid Accounts`** (other flagged logins), or **`No technique matched`** (`allow`).

All 5 attack simulation buttons on the offline SOC dashboard (`python -m service.demo`) run real simulated logins through the live pipeline (`POST /simulate/{attack_type}`):
- `password_guessing` (`0.9995`, `block`, `T1110 Brute Force`, `New`)
- `impossible_travel` (`0.9991`, `block`, `T1078 Valid Accounts`, `New`, `"Too far from the last login"`)
- `known_network` (`0.9675`, `extra_verification`, `T1078 Valid Accounts`, `Known`)
- `slow_attack` (`0.9585`, `extra_verification`, `T1110 Brute Force`, `Known`, `"Failed attempts spread over recent days"`)
- `mimic` (`0.8921`, `monitor`, `T1078 Valid Accounts`, `New`)

---

## 9. What Did Not Work & Honest Limitations

1. **`mimic` attacks remain the blind spot (`11–12%` recall, `53%` allowed):** When an attacker deliberately imitates the real user's city, device, ISP, browser, and login hour, per-login metadata looks nearly indistinguishable from normal activity. Catching mimicry requires richer signals (session behavior, keystroke/mouse cadence, hardware attestation/passkeys).
2. **Temporal false-alarm calibration drift:** Thresholds chosen on `validation` for `≤1%` FAR drifted upward on the later `test` split for almost every ML model — especially **Gaussian Mixture (`4.11%`, up to `6.56%`)** and **Local Outlier Factor (`3.21%`, up to `4.70%`)**, and even the combined ensembles (`1.90%` avg / `2.06%` safety rule). Only **Isolation Forest (`0.83%`)** stayed below `1%`. In production, this motivates rolling recalibration over recent harmless traffic.
3. **High seed variance on stealthy attacks:** `slow_attack` and `known_network` fluctuated widely across seeds for GMM (`15–68%`), VAE (`18–73%`), and IF (`18–38%`), proving why reporting 5-seed min–max ranges is essential.
4. **Compression (`zlib`) was weak standalone (`7.2%`):** Although very fast (`0.062 ms/login`) and dependency-free, raw string compression missed `100%` of `known_network` and `97%` of `slow_attack` logins. It added only `+0.1 pp` recall (and slight AUC stability) to the ensemble.
5. **Simpler averaging beat the `0.99` safety rule on `test`:** Even after fixing the `0.95` over-triggering issue, `combined_average` outperformed `combined_safety_rule` on `test` overall (`53.6%` vs `51.7%`), FAR (`1.90%` vs `2.06%`), and unseen attacks (`52.5%` vs `45.0%`). Its main value is interpretability and worst-case protection when two independent families strongly agree.
6. **Synthetic dataset limits:** Fifteen simulated users over 24 weeks cannot capture enterprise SSO, corporate VPNs, shared NAT IPs, or real adversarial adaptation. Treat these metrics as a controlled methodology benchmark, not production SLAs.
