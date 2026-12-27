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

We use **Python 3.12**. Everything works on Windows, Mac and Linux. On Windows, use **PowerShell**: open the Start menu and type `PowerShell`. On Linux, use the Mac commands, and install Git and Python 3.12 with your system's own installer.

Run the commands one at a time, from top to bottom:

| Step | Mac (Terminal) | Windows (PowerShell) |
|---|---|---|
| 1. Install Git and Python | `brew install git python@3.12` | `winget install Git.Git`<br>`winget install Python.Python.3.12` |
| 2. Close the window and open a new one. Check Python | `python3.12 --version` | `py -3.12 --version` |
| 3. Go to the folder where you want the project | `cd ~/Documents` | `mkdir C:\projects`<br>`cd C:\projects` |
| 4. Download the project | `git clone https://github.com/SZ-io/HIT-AEC.git` | `git clone https://github.com/SZ-io/HIT-AEC.git` |
| 5. Go to the code | `cd HIT-AEC/src/aec` | `cd HIT-AEC\src\aec` |
| 6. Create the environment, only once | `python3.12 -m venv .venv` | `py -3.12 -m venv .venv` |
| 7. Activate it, in every new window | `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| 8. Install the libraries. It takes a few minutes | `python -m pip install -r requirements.txt` | `python -m pip install -r requirements.txt` |

After step 7 the line starts with `(.venv)`. From here on, **all commands are the same** on Windows, Mac and Linux.

On a Mac, step 1 needs [Homebrew](https://brew.sh). If you use `uv`, you can create the environment with `uv venv --seed --python 3.12 .venv` instead.

**If something fails on Windows:**

- **"running scripts is disabled on this system"** in step 7: run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, and try again.
- **"No such file or directory" with a very long path** in step 8: the project is too deep inside other folders. Move it to a short one, such as `C:\projects`, and start again from step 5. Delete the old `.venv` folder first.
- **An error about `c10.dll` or another DLL**: run `winget install Microsoft.VCRedist.2015+.x64` and restart the computer.

## Run the demo

You need two windows. In each one, go to the code and activate the environment:

| Step | Mac (Terminal) | Windows (PowerShell) |
|---|---|---|
| 1. Go to the code | `cd ~/Documents/HIT-AEC/src/aec` | `cd C:\projects\HIT-AEC\src\aec` |
| 2. Activate the environment | `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| 3. Only the first time: create the dataset | `python -m generator.dataset` | `python -m generator.dataset` |
| 4. Window 1: start the service | `python -m service.app --fresh` | `python -m service.app --fresh` |
| 5. When it shows the address, open the dashboard | `open http://127.0.0.1:8000` | `start http://127.0.0.1:8000` |
| 6. Window 2: send live logins | `python -m service.send_logins --attacks --seconds 0.5` | `python -m service.send_logins --attacks --seconds 0.5` |

Run step 5 in window 2, or type the address in your browser. Ctrl+C stops each program. [The dashboard README](src/aec/dashboard/README.md) explains what you see.

## Run the tests

From `src/aec`, with the environment active:

```bash
python -m pytest           # one test at a time
python -m pytest -n auto   # faster: several at the same time
```

To run the real commands from the dataset to the dashboard, and check what they give: `python -m tests.check_full_run`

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
6. GitHub runs the tests, the code style check and a check that `labs` didn't change on every pull request. They must all pass before merging. To save time:
   - The slow generator tests run only if the pull request changes the generator, `login_event.py`, those tests, `requirements.txt` or the workflow.
   - The Windows check runs only if it changes `requirements.txt` or the workflow.
   - After every merge to main, all tests run on Linux and on Windows. If one fails there, fix it before anything else.
7. The other student reviews it. After that, only Matan merges. Never push to main.

Pin exact versions in `requirements.txt`, and never commit `.env` files or datasets. The only models in GitHub are the final ones in `models/saved`, and new ones are committed only on purpose (see `src/aec/models/README.md`).
