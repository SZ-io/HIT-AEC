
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

| Step | Windows (PowerShell) | Mac / Linux (Terminal) |
|---|---|---|
| 1. Go to the code | `cd src\aec` | `cd src/aec` |
| 2. Activate environment | `.venv\Scripts\Activate.ps1` | `source .venv/bin/activate` |
| 3. Start everything | `python -m service.demo` | `python -m service.demo` |

This single command automatically creates the dataset if missing, starts the detection service and SOC dashboard (`http://127.0.0.1:8000`), opens your browser, and streams live simulated logins. Press `Ctrl+C` to stop everything cleanly.

Useful flags: `--seconds 0.5` (faster stream), `--keep-db` (resume from the previous run), `--no-browser`, `--no-attacks`, `--port 8001`.

---

<div align="center">
    
## 🗺️ Roadmap

</div>

- [ ] Realistic data with multiple users, varied attacks and benign anomalies
- [ ] Behavioural feature engineering
- [ ] Multi-family detection models
- [ ] Score calibration, ensemble and tiered decisions
- [ ] Explanations and MITRE ATT&CK tagging
- [ ] Detection service and live dashboard
- [ ] Full evaluation, report and demo

---
<div align="center">
    
## 🔒 Ethics & safety

</div>

This project is built for **defensive research and education**. All attacks are simulated, and no real user data is used.

---

*Developed as part of the AI in Cybersecurity course, Faculty of Sciences, Holon Institute of Technology (HIT).*

</div>
