# Contributing

All project code is in `src/aec`. The `labs` folder is already graded: read it, but never change it.

## Folders in `src/aec`

- `baseline` – Lab 2 code and its results, kept as our "before" result
- `generator` – creates simulated logins
- `features` – feature code shared by training and the live service
- `evaluation` – measures every model in the same way
- `models` – detection models
- `service` – scores live logins and decides how to respond
- `dashboard` – SOC dashboard
- `notebooks` – model training and comparison
- `tests` – automatic tests

## Setup

We use **Python 3.12**. Check that you have it:

```bash
python3.12 --version
```

If it's missing on a Mac, install it with [Homebrew](https://brew.sh): `brew install python@3.12`

Then, from the folder where you want the project:

```bash
git clone https://github.com/SZ-io/HIT-AEC.git
cd HIT-AEC/src/aec
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If you use `uv`, you can skip the Homebrew step and create the environment with `uv venv --seed --python 3.12 .venv` instead.

## Run the tests

From `src/aec`, with the environment active:

```bash
python -m pytest
```

## Check the code style

From `src/aec`, with the environment active. It only reports problems, it never changes files:

```bash
python -m ruff check .
```

## Run the Lab 2 baseline

This trains both Lab 2 models and overwrites `baseline/results.json`. It's separate from the tests because it trains the Autoencoder. From `src/aec`:

```bash
python -m baseline.run
```

## Workflow

1. Pick one issue. One issue = one branch = one pull request.
2. Start from the latest main: `git switch main`, `git pull`, then `git switch -c issue-1-repo-structure` (use your issue's number and name).
3. Make small, clear commits, about 3-4 per issue.
4. Run the tests, then push the branch and open a pull request.
5. In the pull request, write `Closes #<issue number>` and briefly explain what was done and why.
6. GitHub runs the tests, the code style check and a check that `labs` didn't change on every pull request. They must all pass before merging.
7. The other student reviews it. After that, only Matan merges. Never push to main.

Pin exact versions in `requirements.txt`, and never commit `.env` files or datasets. The only models in GitHub are the final ones in `models/saved`, and new ones are committed only on purpose (see `src/aec/models/README.md`).
