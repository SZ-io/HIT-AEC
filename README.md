<div align="center">

# 🛡️ Account Takeover Shield

**AI-driven detection of account takeover – scoring every login, responding in real time, and explaining every decision.**

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Field](https://img.shields.io/badge/field-AI%20%C3%97%20Cybersecurity-1d7fb8)
![MITRE ATT&CK](https://img.shields.io/badge/MITRE%20ATT%26CK-T1078%20%7C%20T1110-c0392b)
![Course](https://img.shields.io/badge/HIT-course%20project-0f3d5e)

</div>

---

## 📌 Overview

Stolen passwords let attackers log in as the real user. Once they have valid credentials, the only thing that gives them away is **behaviour**: where they log in from, on which device, through which network, and at what time.

**Account Takeover Shield** watches every login, compares it with the user's normal behaviour, and decides what to do – without locking out a real user who is simply travelling or working late.

> ✅ Normal login → allowed silently  
> 🟡 Slightly unusual → allowed and monitored  
> 🟠 Suspicious → extra verification required  
> 🔴 Critical → blocked, with an alert to the security team

---

## 🎯 The problem

| The real user | The attacker with a stolen password |
|---|---|
| Familiar cities, devices and networks | New network address, unusual device combinations |
| Predictable daily rhythm | Odd hours, impossible travel between logins |
| Sometimes legitimately unusual (business trips, a new phone) | Sometimes deliberately **mimics** the user's habits |

The challenge is to stop the second column **without** punishing the first.

---

## ⚙️ How it works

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

1. **Collect** – login events arrive in one standard format.
2. **Understand** – behavioural features describe how familiar the login is: known network, matching provider, travel speed, rare combinations, failed attempts.
3. **Score** – several detection models from different families look at the same login, each catching a different kind of anomaly.
4. **Decide** – the scores are combined into one risk score, with a safety rule so a quiet attack isn't averaged away.
5. **Explain** – every alert says *why* it was raised and which MITRE ATT&CK technique it matches.

---

## ✨ Key features

- 🧠 **Multi-model detection** – statistical, deep-learning and unconventional approaches working together, compared against simple baselines.
- 🎚️ **Tiered response** – allow, monitor, extra verification or block, instead of a blunt yes/no.
- 🔍 **Explainable alerts** – each decision shows which signals pushed the risk up.
- 🗺️ **MITRE ATT&CK mapping** – alerts tagged as *Valid Accounts (T1078)* or *Brute Force (T1110)*.
- 📊 **Live analyst dashboard** – real-time login feed, alerts, explanations and attack-simulation buttons for demos.

---

## 🧪 Evaluation

The goal isn't a perfect-looking number on easy data – it's results we can defend.

- **Hard data first** – if a single simple rule can catch almost everything, the data is made harder before any model is trusted.
- **One fair metric** – how many attacks are caught when only a small share of normal logins are flagged.
- **What each part adds** – every layer is added one at a time to measure its real contribution.
- **Unseen attacks** – testing whether the system catches attack types it never saw during training.
- **User friction** – how often real users are interrupted, reported honestly.
- **Repeated runs** – results averaged over several runs, not a single lucky seed.

---

## 🗺️ Roadmap

- [ ] Realistic data with multiple users, varied attacks and benign anomalies
- [ ] Behavioural feature engineering
- [ ] Multi-family detection models
- [ ] Score calibration, ensemble and tiered decisions
- [ ] Explanations and MITRE ATT&CK tagging
- [ ] Detection service and live dashboard
- [ ] Full evaluation, report and demo

---

## 🔒 Ethics & safety

This project is built for **defensive research and education**. All attacks are simulated, and no real user data is used.

---

## 👥 Team

| | Name | GitHub | LinkedIn |
|---|---|---|---|
| 👤 | **Matan Elgrissi** | [@SZ-io](https://github.com/SZ-io) | [LinkedIn](https://www.linkedin.com/in/matan-elgrissi-8b07bb346/) |
| 👤 | **Or Simovich** | [@orsimo1234](https://github.com/orsimo1234) | [LinkedIn](https://www.linkedin.com/in/or-simovich/) |

<div align="center">

[![GitHub](https://img.shields.io/badge/GitHub-SZ--io-181717?logo=github&logoColor=white)](https://github.com/SZ-io)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Matan%20Elgrissi-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/YOUR-LINKEDIN-HANDLE)

*Developed as part of the AI in Cybersecurity course, Faculty of Sciences, Holon Institute of Technology (HIT).*

</div>
