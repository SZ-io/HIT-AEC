# Account Takeover Shield

A student project that scores every login and finds account takeovers. `README.md` explains the idea, and this page says where things stand and how we work.

## Status

- **Finished:** M1 (foundation), M2 (login generator, dataset, live stream and data check) and M3 (first working version: features, evaluation, the first two models, the service and the basic dashboard). A simulated login now goes from the generator to the dashboard, with a score and a decision.
- **Next:** M4, more models (#18-#21).
- **Good to know:** after improving them (#58), both models are about as good as the simple rules, but not clearly better. The decision in `service/decision.py` is temporary until M5, and it never blocks. The filter, details panel and attack buttons of the dashboard come in M6 (#26-#28).

The open issues and milestones on GitHub are the full plan.

## Where to read more

- `CONTRIBUTING.md` – folders, setup and workflow
- `src/aec/LOGIN_FORMAT.md` – the one login format that every part uses
- `src/aec/generator/README.md` – users, logins, attacks, dataset and live stream
- `src/aec/generator/DATA_CHECK.md` – why the data is not too easy
- `src/aec/features/README.md` – the features, and what a new user gets
- `src/aec/evaluation/README.md` – how models are measured, and the numbers they must beat
- `src/aec/models/README.md` – the models, how they are saved, and their results
- `src/aec/service/README.md` – the service, its addresses, the decision and the saved history
- `src/aec/dashboard/README.md` – how to run the demo, and how the page works
- `src/aec/baseline/BASELINE.md` – the Lab 2 "before" result

## Commands

From `src/aec`, with the environment active:

```bash
python -m pytest -n auto             # all tests, in parallel
python -m tests.check_full_run       # the real commands, from the dataset to the dashboard
python -m ruff check .               # code style
python -m generator.dataset          # create the dataset. It is not in GitHub.
python -m generator.data_check       # is the data too easy? It also reads test, so don't use it for tuning.
python -m generator.stream           # print live logins
python -m features.feature_report    # the features on validation
python -m evaluation.simple_scores   # the simple scores our models must beat, on validation
python -m service.app --fresh        # the service and the dashboard, with a new service database
python -m service.send_logins --attacks  # send live logins to the service, from a second terminal
python -m nbconvert --to notebook --execute --inplace notebooks/train_models.ipynb  # train. It replaces the saved models.
```

## Rules for the code

- All project code goes in `src/aec`. The only exceptions are files that must be in the repo root, like `CLAUDE.md`, `CONTRIBUTING.md` and `.github`.
- Everything must work on Windows, Mac and Linux: code, commands and instructions. For example, use `pathlib` for paths, and always give `encoding="utf-8"` when opening a text file.
- Never change anything in `labs`. Read only. If we need lab code, copy it into `src/aec`.
- Build only what the issue asks for. Keep the code simple enough for two students to explain to their lecturer.
- Don't change the main `README.md` unless the issue asks for it.

## Rules for the data and the models

- **The test results are only for the final evaluation.** Design and tune with train and validation only.
- Models learn only from the normal logins of train.
- Labels, attack types and scenarios are never features. The service never gets them.
- The notebook and the service use the same feature code, from `features`. Never copy or rewrite it.
- The final models in `models/saved` are in GitHub. Commit new ones only when Matan asks for it.
- Report results for each attack type, not only the total.

## Rules for the work

- Show a short plan and wait for approval before building.
- Warn Matan before any big build or review, so he can check his usage limit.
- One issue = one branch = one pull request. Always start the branch from the latest main.
- Name branches like `issue-1-repo-structure`.
- Make small, clear commits, about 3-4 per issue.
- Run the tests before opening a pull request.
- Every pull request says "Closes #<issue number>" and briefly explains what was done and why.
- Never merge a pull request and never push to main. Only Matan merges.
