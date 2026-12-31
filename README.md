
<div align="center">

# 🛡️ Account Takeover Shield

**AI-driven detection of account takeover – scoring every login, responding in real time, and explaining every decision.**

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Field](https://img.shields.io/badge/field-AI%20%C3%97%20Cybersecurity-1d7fb8)
![MITRE ATT&CK](https://img.shields.io/badge/MITRE%20ATT%26CK-T1078%20%7C%20T1110-c0392b)
![Course](https://img.shields.io/badge/HIT-course%20project-0f3d5e)


---

## 👥 Team

| | Name | GitHub | LinkedIn |
|---|---|---|---|
| 👤 | **Matan Elgrissi** | [@SZ-io](https://github.com/SZ-io) | [LinkedIn](https://www.linkedin.com/in/matan-elgrissi-8b07bb346/) |
| 👤 | **Or Simovich** | [@orsimo1234](https://github.com/orsimo1234) | [LinkedIn](https://www.linkedin.com/in/or-simovich/) |


## 📌 Overview
</div>

<div>

Stolen passwords let attackers log in as the real user. Once they have valid credentials, the only thing that gives them away is **behaviour**: where they log in from, on which device, through which network, and at what time.

**Account Takeover Shield** watches every login, compares it with the user's normal behaviour, and decides what to do – without locking out a real user who is simply travelling or working late.

> ✅ Normal login → allowed silently  
> 🟡 Slightly unusual → allowed and monitored  
> 🟠 Suspicious → extra verification required  
> 🔴 Critical → blocked, with an alert to the security team

---
</div>

<div align="center">
    
## 🎯 The problem

| The real user | The attacker with a stolen password |
|---|---|
| Familiar cities, devices and networks | New network address, unusual device combinations |
| Predictable daily rhythm | Odd hours, impossible travel between logins |
| Sometimes legitimately unusual (business trips, a new phone) | Sometimes deliberately **mimics** the user's habits |

The challenge is to stop the second column **without** punishing the first.

---
## ⚙️ How "Account Takeover Shield" works

```mermaid
flowchart LR
    A[Login event] --> B[Behavioural features]
    B --> C[Multiple anomaly-detection models]
    C --> D[Calibrated risk score]
    D --> E{Tiered decision}
    E -->|low| F[Allow]
    E -->|medium| G[Monitor]
    E -->|high| H[Extra verification]
    E -->|critical| I[Block + alert]
    D --> J[Explanation + MITRE ATT&CK tag]
```
</div>

```mermaid
flowchart LR
    G[Login generator] -->|labelled dataset| N[Training notebook]
    N -->|saved models| D[Detection service]
    G -->|live logins| D
    D -->|risk score + explanation| L{Decision}
    L -->|low| A[Allow]
    L -->|medium| M[Monitor]
    L -->|high| V[Extra verification]
    L -->|critical| B[Block + alert]
    A --> S[SOC dashboard]
    M --> S
    V --> S
    B --> S
```

The login generator does two jobs: it creates the dataset used to train the models, and it feeds live logins to the SOC. Training happens once, in a separate notebook. The live system only loads the trained models.

### Login generator

1. **Create users** – each simulated user gets their own habits: usual cities, devices, networks and hours.
2. **Generate normal logins** – daily activity that follows those habits, with natural variation.
3. **Add harmless surprises** – business trips, new devices, late work and forgotten passwords, which should not be treated as attacks.
4. **Inject attacks** – password guessing, mimicking the user, logging in from a known network, impossible travel and slow attacks spread over days.
5. **Save or stream** – logins are saved as a labelled dataset for training, or streamed live to the detection service without their labels.

### Model training

1. **Load** – the notebook reads the labelled dataset.
2. **Engineer features** – raw logins become behavioural signals, such as known network, travel speed and rare combinations.
3. **Train** – each model learns normal behaviour from normal logins only.
4. **Tune** – the decision levels are set on a separate validation set.
5. **Compare** – all models are tested on the same unseen logins to see which one detects each attack type best.
6. **Save** – the trained models and settings are exported for the detection service.
   
### Detection service

1. **Collect** – live login events arrive in one standard format.
2. **Understand** – behavioural features describe how familiar the login is: known network, matching provider, travel speed, rare combinations, failed attempts.
3. **Score** – several trained models from different families look at the same login, each catching a different kind of anomaly.
4. **Decide** – the scores are combined into one risk score, with a safety rule so a quiet attack isn't averaged away.
5. **Explain** – every alert says *why* it was raised and which MITRE ATT&CK technique it matches.

### SOC dashboard

1. **Watch** – logins appear live with their risk score and decision.
2. **Filter** – show all logins, or only those blocked, asked to verify, monitored or allowed.
3. **Investigate** – select a login to see what affected its score and what each model thought.
4. **Simulate** – launch an attack with one click and watch the system respond.

### Infrastructure

1. **Separate services** – the generator, detection service and dashboard run independently and share one login format.
2. **Shared feature code** – the notebook and the detection service calculate features with the same code, so training and live results match.
3. **One-command start** – the whole system runs locally with a single command.
4. **Stored history** – logins and decisions are saved for review and used to compare each login with the user's past activity.
5. **Automatic checks** – tests run on every pull request before it is merged.
6. **Repeatable results** – fixed random seeds and saved settings let anyone reproduce the evaluation.

---
---
<div align="center">
    
## ✨ Key features

</div>

- 🧠 **Multi-model detection** – statistical, deep-learning and unconventional approaches working together, compared against simple baselines.
- 🎚️ **Tiered response** – allow, monitor, extra verification or block, instead of a blunt yes/no.
- 🔍 **Explainable alerts** – each decision shows which signals pushed the risk up.
- 🗺️ **MITRE ATT&CK mapping** – alerts tagged as *Valid Accounts (T1078)* or *Brute Force (T1110)*.
- 📊 **Live analyst dashboard** – real-time login feed, alerts, explanations and attack-simulation buttons for demos.

---
<div align="center">
    
## 🧪 Evaluation

</div>

The goal is to take login data and correctly classify each login as **normal** or **suspicious**. Perfect numbers are out of scope.

- **Hard data first** – if a single simple rule can catch almost everything, the data is made harder before any model is trusted.
- **One fair metric** – how many attacks are caught when only a small share of normal logins are flagged.
- **What each part adds** – every layer is added one at a time to measure its real contribution.
- **Unseen attacks** – testing whether the system catches attack types it never saw during training.
- **User friction** – how often real users are interrupted, reported honestly.
- **Repeated runs** – results averaged over several runs, not a single lucky seed.

---

<div align="center">

## 🚀 Quick start (one command)

</div>

After setting up Python 3.12 and installing `src/aec/requirements.txt` (see [CONTRIBUTING.md](CONTRIBUTING.md)):

**Windows (PowerShell):**

```powershell
cd src\aec
.venv\Scripts\Activate.ps1
python -m service.demo
```

**Mac / Linux (Terminal):**

```bash
cd src/aec
source .venv/bin/activate
python -m service.demo
```

This single command automatically creates the dataset if missing, starts the detection service and SOC dashboard (`http://127.0.0.1:8000`), opens your browser, and streams live simulated logins. Press `Ctrl+C` to stop everything cleanly.

Useful flags:

```bash
python -m service.demo --seconds 0.5 --port 8001   # faster stream on a custom port
python -m service.demo --keep-db --no-browser      # resume previous DB without opening a browser
python -m service.demo --no-attacks                # stream normal logins only
```

In the live dashboard you can:
- Click any of the **5 attack simulation buttons** (`Password guessing`, `Mimic`, `Known network`, `Impossible travel`, `Slow attack`) — each calls `POST /simulate/{attack_type}` and runs a real simulated login through all 6 models.
- Click the decision count cards (**All**, **Blocked**, **Asked to verify**, **Monitored**, **Allowed**) to filter the live table.
- Click any login row to inspect the **Alert details** panel: 0–1 calibrated risk score, threshold bar, plain-English reasons (blue raised risk, green lowered it), per-model scores across all 6 models, safety rule note when triggered, `Known`/`New` network status, and MITRE ATT&CK tag.

---

<div align="center">

## 📓 Notebooks, Models & Outputs

</div>

All 6 trained models are already saved and committed in `src/aec/models/saved/`, so running the demo does **not** require re-training. To reproduce training from `src/aec` (with `.venv` active), create the dataset once first:

```bash
python -m generator.dataset
```

**1. Isolation Forest & Autoencoder (`notebooks/train_models.ipynb`)**

```bash
python -m nbconvert --to notebook --execute --inplace notebooks/train_models.ipynb
```

Trains **Isolation Forest** (`models/saved/isolation_forest/`) and **Autoencoder** (5 networks, `models/saved/autoencoder/`), saves `evaluation/results/isolation_forest_validation.json` and `autoencoder_validation.json`, and updates `models/saved/example_scores.json`.

**2. Local Outlier Factor & Gaussian Mixture (`notebooks/train_lof_gmm.ipynb`)**

```bash
python -m nbconvert --to notebook --execute --inplace notebooks/train_lof_gmm.ipynb
```

Trains **Local Outlier Factor** (`models/saved/local_outlier_factor/`) and **Gaussian Mixture** (`models/saved/gaussian_mixture/`) without overwriting IF/AE, saves `evaluation/results/local_outlier_factor_validation.json` and `gaussian_mixture_validation.json`, and appends to `models/saved/example_scores.json`.

**3. Variational Autoencoder & Compression (`notebooks/train_vae_compression.ipynb`)**

```bash
python -m nbconvert --to notebook --execute --inplace notebooks/train_vae_compression.ipynb
```

Trains **Variational Autoencoder** (5 seeded networks, CPU-only, `models/saved/variational_autoencoder/`) and **Compression Model** (raw-login `zlib` corpus, `0.0627 ms/login`, `models/saved/compression/`), saves `evaluation/results/variational_autoencoder_validation.json` and `compression_validation.json`, and appends to `models/saved/example_scores.json`.

---

<div align="center">

## 🧠 How Scoring, Thresholds & MITRE Mapping Work

</div>

### 1. Dataset Split & Unsupervised Rule

The default dataset covers **24 weeks** of simulated logins across **15 users** (including harmless surprises like business trips, new devices, late work, and forgotten passwords):

- **`train`:** `3,104` harmless logins learned by the models (attacks stay in user history as in production, but are never learned).
- **`validation`:** `1,021` harmless logins + `75` attacks (`15` of each of the 5 types: `impossible_travel`, `password_guessing`, `mimic`, `known_network`, `slow_attack`) — used for all calibration, strategy comparisons, and threshold tuning.
- **`test`:** `40` attacks per type — kept strictly untouched until the final evaluation (Milestone 7).

### 2. Six Models in Three Families

All 5 feature-based models share `models/base.py`'s **rarity transform** (`-log(max(share, 0.005))`, so rare values stand out) and z-score scaling:

| Family | Model | Key Settings |
|---|---|---|
| **Classical** | **Isolation Forest** | 300 trees (`max_samples=256`); omits `failed_24h`/`failed_7d` to avoid post-attack history pollution |
| **Classical** | **Local Outlier Factor** | `neighbors=20`, `novelty=True`, all 12 features |
| **Classical** | **Gaussian Mixture** | `components=5`, `full` covariance, `reg_covar=1e-4`, `n_init=3`, all 12 features |
| **Neural** | **Autoencoder** | `32-8-32`, CPU-only, `float64`, average of 5 seeded networks |
| **Neural** | **Variational Autoencoder** | `hidden=32`, `latent=6`, `beta=0.01`, CPU-only, `float64`, 5 seeded networks, deterministic `z_mean` at inference |
| **Compression** | **Compression (`zlib`)** | Operates on raw `LoginEvent` text (no features) vs. each user's last 100 harmless logins (`0.0627 ms/login`) |

### 3. Unified 0–1 Calibration, Safety Rule & Four Decision Levels

- **0–1 Calibration (eCDF):** Each model's raw score (including negative GMM scores) is mapped to `0–1` using the empirical CDF of **harmless `validation` logins only**. A score of `0.95` means the login is more unusual than 95% of harmless validation logins. Values above the highest harmless score rise smoothly toward `1.0` to avoid flat ties.
- **Safety rule:** The combined risk score starts as the average of all 6 normalized scores. If **at least two different model families** each have a model strictly above `0.99` (aligning with the 1% per-family tail operating point), the risk score is raised to at least the second-highest family score (`> 0.99`) so a strong multi-family signal isn't averaged away.
- **Four decision levels** (tuned on harmless `validation` logins):

| Risk Score | Decision | Purpose |
|---|---|---|
| `< 0.8651` | **Allow** | Allowed silently (`94.9%` of harmless validation logins) |
| `0.8651 – 0.95` | **Monitor** | Allowed silently and logged for review (`3.7%` of harmless) |
| `0.95 – 0.9941` | **Verify** | Extra verification required (`0.9%` of harmless) |
| `>= 0.9941` | **Block** | Blocked with an alert (`0.5%` of harmless validation logins) |

### 4. Label-Free Explanations & MITRE ATT&CK Mapping

Live explanations never see ground-truth attack labels. Plain-English reasons (such as `"New network address"`, `"Rare combination of details"`, `"Known network"`, or `"Travel time is possible"`) are derived strictly from the 12 features and a snapshot of the user's history **before** the login.

MITRE ATT&CK tags are assigned by rule:
- **Allow** → `No technique matched`
- **Flagged** with `failed_now >= 3`, `failed_24h >= 4`, or `failed_7d >= 5` → `T1110 Brute Force`
- **Flagged** otherwise → `T1078 Valid Accounts`

---

<div align="center">

## 📊 Calibration, Model Comparison & Verification Commands

</div>

From `src/aec` with `.venv` active:

**Calibration & Model Comparison:**

```bash
python -m evaluation.combine_eval      # fits 0-1 calibration, compares strategies, tunes 4 thresholds
python -m evaluation.compare_models    # prints & saves 6-model x 5-attack-type table + unique catches
```

- `combine_eval` saves `models/saved/calibration.json` (harmless `validation` eCDF), compares `average`, `max`, `safety_rule`, and `safety_with_rules`, and tunes `models/saved/decision_thresholds.json` (`monitor=0.8651`, `extra_verification=0.95`, `block=0.9941` — allowing **94.9%** of harmless validation logins with **0.9%** asked to verify and only **0.5%** blocked).
- `compare_models` saves `evaluation/results/model_comparison_validation.json`, reports Compression speed (`0.0627 ms/login`), and lists uniquely caught attacks (`Autoencoder`: 1 `mimic`; `Gaussian Mixture`: 2 `known_network`, 1 `password_guessing`; `Variational AE`: 2 `slow_attack`; union = **42/75**).

**Style, Tests & Full-Run Verification:**

```bash
python -m ruff check .                 # code style check
python -m pytest -n auto               # unit & end-to-end tests (includes tests/test_e2e.py)
python -m tests.check_full_run         # full pipeline: dataset -> live service -> dashboard check
```

### Validation Summary (≤1% false alarms — `test` split untouched for Milestone 7)

| Model / Strategy | Total Caught (of 75) | False Alarms | ROC AUC | `impossible_travel` | `password_guessing` | `mimic` | `known_network` | `slow_attack` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Isolation Forest | 38.7% (29) | 0.98% | 0.945 | 15/15 | 10/15 | 0/15 | 4/15 | 0/15 |
| Local Outlier Factor | 21.3% (16) | 0.98% | 0.867 | 2/15 | 7/15 | 0/15 | 6/15 | 1/15 |
| Gaussian Mixture | 40.0% (30) | 0.98% | 0.917 | 10/15 | 10/15 | 0/15 | 8/15 | 2/15 |
| Autoencoder | 41.3% (31) | 0.98% | 0.905 | 15/15 | 9/15 | 3/15 | 3/15 | 1/15 |
| Variational AE | 36.0% (27) | 0.98% | 0.913 | 14/15 | 8/15 | 2/15 | 0/15 | 3/15 |
| Compression (`zlib`, raw logins) | 8.0% (6) | 0.88% | 0.825 | 4/15 | 2/15 | 0/15 | 0/15 | 0/15 |
| At least two rules | 40.0% (30) | 0.39% | 0.698 | 15/15 | 13/15 | 2/15 | 0/15 | 0/15 |
| Combined (average, 6 models) | 45.3% (34) | 0.98% | 0.942 | 15/15 | 10/15 | 1/15 | 4/15 | 4/15 |
| Combined (safety rule, 6 models) | 42.7% (32) | 0.98% | 0.940 | 15/15 | 9/15 | 1/15 | 4/15 | 3/15 |

*(With `SAFETY_THRESHOLD = 0.99`, the safety rule triggered on 28/75 attacks and 10/1,021 harmless logins on validation; `combined_max` caught 36.0% (27/75) and `combined_safety_with_rules` caught 40.0% (30/75, AUC 0.943).)*

### Final Test Results (5 Seeds `42–46`, Thresholds Frozen from Validation)

See the full report in [src/aec/REPORT.md](src/aec/REPORT.md) and the slide/demo guide in [src/aec/PRESENTATION.md](src/aec/PRESENTATION.md).

| Method | Test Caught (5-Seed Mean) | Test FAR | Test AUC | `impossible_travel` | `password_guessing` | `mimic` | `known_network` | `slow_attack` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| At least two rules | 37.1% (36.0–37.5%) | 0.22% | 0.680 | 100.0% | 74.0% | 5.5% | 0.0% | 6.0% |
| Isolation Forest | 42.4% (37.0–47.5%) | 0.83% | 0.940 | 98.0% | 61.5% | 1.5% | 27.0% | 24.0% |
| Classical avg (IF+LOF+GMM) | 53.0% (49.5–55.5%) | 1.88% | 0.930 | 95.0% | 66.5% | 7.0% | 56.0% | 40.5% |
| Combined (avg, 6 models) | **53.6%** (48.0–60.0%) | 1.90% | **0.940** | 97.0% | 68.0% | 12.0% | 37.0% | **54.0%** |
| Combined (safety rule, `>0.99`) | 51.7% (45.0–57.0%) | 2.06% | **0.940** | 96.0% | 71.0% | 11.0% | 34.5% | 46.0% |

- **Unseen attacks (leave-one-attack-out, frozen seed 42):** 6-model average catches **52.5%** on average across held-out attack types vs. **38.0%** best single model and **37.5%** simple rules.
- **User friction (5-seed test, 4 levels):** **90.0%** allowed + **7.1%** monitored (**97.1%** uninterrupted), **1.5%** asked to verify, **1.3%** blocked; **56.4%** of attacks stopped (`verify + block`).
- **Live speed & CPU vs. GPU:** Full `Detector.score()` (6 models + features + calibration + explanation) takes **18.36 ms** mean (**20.40 ms** p95) on CPU. In an isolated **RTX 4050 Laptop GPU** benchmark (`CUDA 13.2`), CPU was ~2× faster for training and 2.6–4.3× faster at live `batch=1` scoring on these tiny 12-feature nets, while the GPU won at large batches (`2.75×` AE / `1.85×` VAE at `batch=10,000`).
- **Honest limitations:** `mimic` attacks remain hardest (`11–12%`), validation-tuned `≤1%` FAR thresholds drifted up on `test` for several ML models (especially GMM `4.11%` and LOF `3.21%`), and standalone `zlib` compression caught only `7.2%`.

---

<div align="center">
    
## 🗺️ Roadmap

</div>

- [x] Realistic data with multiple users, varied attacks and benign anomalies
- [x] Behavioural feature engineering
- [x] Multi-family detection models
- [x] Score calibration, ensemble and tiered decisions
- [x] Explanations and MITRE ATT&CK tagging
- [x] Detection service and live dashboard
- [x] Full evaluation, report and demo

---
<div align="center">
    
## 🔒 Ethics & safety

</div>

This project is built for **defensive research and education**. All attacks are simulated, and no real user data is used.

---

*Developed as part of the AI in Cybersecurity course, Faculty of Sciences, Holon Institute of Technology (HIT).*

</div>
