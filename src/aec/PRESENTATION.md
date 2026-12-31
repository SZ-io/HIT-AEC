# Account Takeover Shield — Presentation Outline & Demo Runbook

> **Course:** AI in Cybersecurity, Faculty of Sciences, Holon Institute of Technology (HIT)  
> **Team:** Matan Elgrissi (`@SZ-io`) & Or Simovich (`@orsimo1234`)  
> **Target Duration:** 12 minutes talk + 4 minutes live demo + 4 minutes Q&A

---

## 1. Slide Deck Outline (12 Slides)

### Slide 1 — Title & Elevator Pitch (0:45)
- **Visual:** Account Takeover Shield logo + live dashboard screenshot.
- **Bullet points:**
  - Stolen passwords pass authentication — only **login behaviour** reveals the attacker.
  - Real-time multi-family scoring, 4-level tiered response, plain-English explanations, and MITRE ATT&CK tags.
- **Speaker notes:** Open with the real-world hook: MFA isn't always triggered, and attackers log in with *valid credentials*. Our goal is to catch account takeovers **without** punishing normal users who travel, buy a new phone, or work late.

### Slide 2 — The Problem & Design Rules (0:45)
- **Visual:** Two-column comparison ("Real user" vs. "Attacker with stolen password") from `README.md`.
- **Bullet points:**
  - Strict scientific discipline: **unsupervised training only** (harmless logins), **time-based split** (`train` / `validation` / `test`), **shared feature code** between notebook and service.
  - `test` split remained untouched until the frozen final evaluation (`commit a9ff46f`).
- **Speaker notes:** Highlight that our lecturer pointed out on an early version that models barely beat rules (38.7–41.3% vs 40.0%) and missed mimic attacks. We kept everything honest — no overfitting to validation, no peeking at test.

### Slide 3 — Lab 2 "Before" Baseline vs. Full System (1:00)
- **Visual:** Simple "Before → After" comparison card.
- **Bullet points:**
  - **Lab 2 baseline (`baseline/results.json`):** 208 test logins, 8 attacks; 100-run IF averaged `3.4/8` caught (`5.03` false alarms); 20 paired runs IF `3.05/8` vs AE `2.1/8`; naive unknown-IP rule caught `8/8` with `22.87` false alarms.
  - **Full system:** 1,208 test logins per seed, **200 attacks across 5 types** (`40` each), 4 harmless surprise scenarios, **5 seeds** (`42–46`), **6 models across 3 families**, live API + SQLite + dashboard.
- **Speaker notes:** Explain why the Lab 2 dataset was too small and noisy to trust a single run — moving to 5 seeds and 40 attacks per type gave real statistical confidence.

### Slide 4 — Synthetic Data, 5 Attacks & 4 Harmless Surprises (1:00)
- **Visual:** Dataset timeline diagram (`train` 3,144 → `validation` 1,096 → `test` 1,208).
- **Bullet points:**
  - 5 attack types: `impossible_travel`, `password_guessing`, `known_network`, `slow_attack`, `mimic`.
  - 4 harmless surprises: `business_trip`, `new_device`, `late_work`, `forgotten_password`.
  - 12 shared behavioural features (`features/login_features.py`) used identically in training and live scoring.
- **Speaker notes:** Emphasize `known_network` (attacker uses a familiar network) and `slow_attack` (failed attempts spread over days) — where simple rules drop to `0%` and `6%`.

### Slide 5 — Six Models in Three Families (1:00)
- **Visual:** Architecture diagram showing 3 columns: Classical, Neural, Compression → eCDF 0–1 Calibrator → Combiner + Safety Rule.
- **Bullet points:**
  - **Classical:** Isolation Forest (300 trees, omits `failed_24h`/`failed_7d`), Local Outlier Factor (`k=20`), Gaussian Mixture (`5` full components).
  - **Neural (CPU `float64`, 5 seeded nets each):** Autoencoder (`32-8-32`), Variational Autoencoder (`hidden=32, latent=6, beta=0.01`, deterministic `z_mean`).
  - **Compression:** Raw-login `zlib` corpus (`0.062 ms/login`, zero feature engineering).
- **Speaker notes:** Point out that every model has the exact same 4 actions (`train`, `score`, `save`, `load`) and `CompressionModel` reads raw `LoginEvent` text directly.

### Slide 6 — Calibration, Safety Rule & 4 Decision Levels (1:00)
- **Visual:** Risk bar mockup (`Allow < 0.8651 | Monitor 0.8651–0.95 | Verify 0.95–0.9941 | Block ≥ 0.9941`).
- **Bullet points:**
  - Every model is calibrated to `0–1` using harmless `validation` eCDF with a smooth upper tail.
  - **Safety rule lesson:** Initially `0.95` fired on `6.2%` of harmless validation logins (pushing thresholds up and hurting recall). Raising to `0.99` (1% per-family tail) cut harmless triggers to `10/1,021` (`0.98%`) and restored recall.
  - Label-free explanations + MITRE ATT&CK tags (`T1110 Brute Force`, `T1078 Valid Accounts`, `No technique matched`).
- **Speaker notes:** This is a great engineering story — picking `0.95` sounded intuitive, but testing on validation showed taking `max` within 3 families inflated the false-trigger rate.

### Slide 7 — Final Test Results by Attack Type (5 Seeds) (1:15)
- **Visual:** Embed `src/aec/docs/charts/test_by_attack_type.png`.
- **Bullet points:**
  - Overall test recall (5-seed mean, frozen validation thresholds): Rules `37.1%` (`FAR 0.22%`, `AUC 0.680`) vs. **Combined avg `53.6%`** (`FAR 1.90%`, `AUC 0.940`) vs. **Safety rule `51.7%`** (`FAR 2.06%`, `AUC 0.940`).
  - Biggest wins over rules: **`slow_attack` `54.0%` vs. `6.0%`**, **`known_network` `37.0%` vs. `0.0%`** (Classical avg **`56.0%`**!).
  - Hardest attack: **`mimic` `11–12%`** (still mostly blends into normal habits).
- **Speaker notes:** Be upfront about the **FAR drift**: thresholds tuned to `≤1%` on validation drifted to `1.9–2.1%` on test (and `4.1%` for GMM, `3.2%` for LOF) because the final time window has shifted distributions and more attack history.

### Slide 8 — Ablation: What Each Layer Actually Adds (1:00)
- **Visual:** Embed `src/aec/docs/charts/ablation.png`.
- **Bullet points:**
  - Rules → IF: **`+5.3 pp`** (`37.1% → 42.4%`, AUC `0.680 → 0.940`).
  - IF → Classical family (IF+LOF+GMM): **`+10.6 pp`** (`42.4% → 53.0%`).
  - + Neural family (+AE+VAE): **`+0.5 pp`** (`53.0% → 53.5%`, helps `slow_attack` & `mimic`).
  - + Compression (`zlib`): **`+0.1 pp`** (`53.5% → 53.6%`, AUC `0.930 → 0.940`).
  - + Safety rule (`>0.99`, 2+ families): **`-1.9 pp`** (`53.6% → 51.7%`, slightly more false alarms).
- **Speaker notes:** Honest takeaway: **multi-model diversity helps hugely** — adding LOF+GMM gave the biggest recall jump, neural models lifted `slow_attack`, while `zlib` and the `0.99` safety rule did **not** add big headline recall on their own.

### Slide 9 — Unseen Attacks (Leave-One-Attack-Out) (1:00)
- **Visual:** Embed `src/aec/docs/charts/unseen_attacks.png`.
- **Bullet points:**
  - Held out each attack type from validation model selection (frozen `seed=42`).
  - Mean recall across 5 unseen attack types: Rules **`37.5%`**, Best single model **`38.0%`**, Safety rule **`45.0%`**, **6-model average `52.5%`**.
  - Big gap on stealthy attacks: `known_network` `40.0%` vs `0.0%` rules; `slow_attack` `40.0%` vs `5.0%` rules.
- **Speaker notes:** When you don't know tomorrow's attack type, picking one "winner" model fails (`38.0%`), whereas the ensemble stays robust (`52.5%`).

### Slide 10 — User Friction & Latency (CPU vs. RTX 4050 GPU) (1:00)
- **Visual:** Embed `src/aec/docs/charts/cpu_vs_gpu.png`.
- **Bullet points:**
  - **5-seed user friction (test):** **`90.0%` Allowed**, **`7.1%` Monitored** (**`97.1%` uninterrupted!**), `1.5%` Verify, `1.3%` Block. Attacks: **`56.4%` Verify/Block**, **`81.5%` at least Monitored**.
  - **CPU latency:** Full `Detector.score()` (6 models + features + calibration + explanation) = **`18.36 ms` mean / `20.40 ms` p95** per login.
  - **CPU vs. GPU (`RTX 4050`, `CUDA 13.2`):** For tiny 12-feature nets, CPU is **~2× faster** for training (`6.30s` vs `13.91s` AE `bs=32`) and **2.6–4.3× faster** at live `batch=1` inference (`0.025 ms` vs `0.107 ms` AE `float32`); RTX 4050 wins only at large batches (**`1.15×`** at `batch=1,024`, **`2.75×`** AE / **`1.85×`** VAE at `batch=10,000`).
- **Speaker notes:** Connect directly to **Lab 5 (Accelerated AI)**: GPU isn't automatically faster for tiny `batch=1` models because of kernel launch overhead — you only win at large batch sizes!

### Slide 11 — What Didn't Work & Honest Limitations (1:00)
- **Visual:** Clean 4-item list with warning icons.
- **Bullet points:**
  - **Mimic attacks (`11–12%`):** When an attacker copies city, device, ISP, and hours, behaviour alone is near the limit.
  - **Compression (`zlib`, `7.2%`):** Creative baseline, very fast (`0.062 ms`), weak standalone detector on structured login fields.
  - **FAR calibration drift:** Validation `≤1%` thresholds drifted to `1.9–4.1%` on the later `test` period (especially GMM and LOF).
  - **Synthetic data:** 15 users generated by code cannot capture every real-world enterprise pattern (SSO, VPNs, mobile roaming).
- **Speaker notes:** Lecturers love honest engineering reflection — state clearly what we would do next (rolling recalibration, sequence/session features, richer device signals).

### Slide 12 — Live Demo & Conclusion (0:45 + 4:00 Demo)
- **Visual:** One-command startup box: `python -m service.demo`.
- **Bullet points:**
  - Reproducible, cross-platform (Windows / Mac / Linux), offline dashboard, full test suite.
  - Transition into live demo (script below).

---

## 2. Live Demo Runbook (4 Minutes)

### Pre-Demo Checklist (5 minutes before presenting)
1. Activate venv in `src/aec`:
   - Windows: `.venv\Scripts\Activate.ps1`
   - Mac/Linux: `source .venv/bin/activate`
2. Launch the full stack with one command:
   ```bash
   python -m service.demo --seconds 1.5
   ```
   *(If port `8000` is busy, add `--port 8765`.)*
3. Confirm dashboard loads at `http://127.0.0.1:8000` (or your chosen port) and live logins start appearing.
4. Keep the browser zoomed to `100%` so the feed table and Alert Details panel sit comfortably side-by-side.

### Step-by-Step On-Stage Script
1. **Live stream & Start/Stop (0:30):** Point out normal logins flowing in (`Allow` / `Monitor`). Click **Stop** briefly to pause the feed cleanly while speaking, then **Start** when ready.
2. **Simulate `Impossible travel` (0:45):** Click **Impossible travel**. Click the new row (`yossi`). Show:
   - Risk score near `1.00`, decision **`Block`**, marker lands in the red Block zone.
   - Reason `"Too far from the last login"`, network `New`, MITRE tag **`T1078 Valid Accounts`**.
   - Model grid shows multiple families agreeing (triggering the safety rule note).
3. **Simulate `Password guessing` (0:45):** Click **Password guessing**. Click the row (`amir`). Show **`Block`**, failed attempts reason, MITRE tag **`T1110 Brute Force`**.
4. **Simulate `Known network` (0:45):** Click **Known network**. Click the row (`maya`). Highlight the **Network column = `Known`** — rules miss **100%** of these (`0.0%`), yet our models raise it to **`Verify`** (`T1078 Valid Accounts`).
5. **Simulate `Slow attack` (0:30):** Click **Slow attack**. Click the row (`lior`). Show `"Failed attempts spread over recent days"`, decision **`Verify`**, tag **`T1110 Brute Force`**.
6. **Simulate `Mimic` — Honest Finale (0:30):** Click **Mimic**. Click the row (`noa`). Point out honestly that it scores lower (`Monitor`, ~`0.89`) because mimicking the real user's habits is the hardest attack in the benchmark.
7. **Decision Filters (0:15):** Click the top count cards (**Blocked**, **Asked to verify**, **Monitored**, **Allowed**, **All**) to show instant analyst filtering.
8. **Clean shutdown:** Press `Ctrl+C` in the terminal.

---

## 3. Backup Video Checklist (In Case Live Demo Fails)
- [ ] Record a 2-minute `1080p` screen capture walking through Steps 1–7 above (no audio needed so you can narrate live).
- [ ] Save the MP4 locally on Desktop AND in cloud drive before presentation day.
- [ ] Keep screenshots of `impossible_travel`, `known_network`, `slow_attack`, and `mimic` Alert Details panels as fallback slides.
- [ ] Test offline mode once (turn off Wi-Fi) — the dashboard has zero external CDN dependencies and loads completely offline.
