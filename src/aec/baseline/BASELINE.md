# How stable is the Lab 2 baseline?

In the lab, Isolation Forest and the Autoencoder each caught 5 of the 8 test attacks. That was one run on 8 attacks, so we repeated it with new seeds to see what a typical run looks like.

## What we ran

- Every run creates new data, a new split and a new model. The code and settings are the lab's, only the seeds change.
- Every test set has 208 logins: 200 normal and 8 attacks.
- Isolation Forest ran 100 times. The Autoencoder is slower, so it ran on the first 20 of the same datasets, on CPU.
- On all 100 datasets we also measured a simple rule: "unknown IP = attack". An IP is unknown if it doesn't appear in the normal training logins.
- The seeds were fixed before we saw any result, and every run is saved in `stability_results.json`.

## Results

Each cell shows the average, with the lowest and highest run in brackets.

| Method | Runs | Attacks caught (of 8) | Runs that caught 5 or more | False alarms (of 200) |
|---|---|---|---|---|
| Isolation Forest | 100 | 3.4 (0-7) | 24 of 100 | 5.03 (1-13) |
| Rule: unknown IP = attack | 100 | 8.0 (8-8) | 100 of 100 | 22.87 (13-34) |

### Comparing the two models

We compare the models only on the first 20 datasets, because both of them ran on those. The 100-run row above should not be compared with the Autoencoder.

| Model | Runs | Attacks caught (of 8) | Runs that caught 5 or more | False alarms (of 200) |
|---|---|---|---|---|
| Isolation Forest | 20 | 3.05 (0-6) | 4 of 20 | 4.65 (2-10) |
| Autoencoder | 20 | 2.1 (0-5) | 2 of 20 | 3.05 (0-10) |

## What it means

- **The lab's 5 of 8 was better than a typical run.** Isolation Forest reached 5 or more in about 1 of 4 runs, and the Autoencoder in 2 of 20.
- **One run says very little.** With only 8 attacks in the test, the result moves between 0 and 7 just by changing the seeds. Our "before" result is therefore the average and range over many runs.
- **Neither model is clearly better.** On the same 20 datasets, Isolation Forest caught more attacks but also raised more false alarms.
- **The rule's 8 of 8 comes from how the lab made the data.** The lab's attackers never use a known IP, so the rule can't miss them. It also flags about 11% of normal logins, and it would miss an attacker on a known network.

## Run it again

From `src/aec`, with the environment active:

```bash
python -m baseline.stability
```

It takes about 2 minutes on our Mac (four Autoencoder runs train at a time) and overwrites `stability_results.json`. It isn't part of the automatic checks, which run only a quick test with 2 Isolation Forest runs. The original lab run is still `python -m baseline.run`.
