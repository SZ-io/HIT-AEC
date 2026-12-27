Automatic tests for the project.

`check_full_run.py` is not a test. It runs the real commands, as a person does: it creates the dataset, starts the service, sends live logins, and checks the dashboard. GitHub runs it on Windows. To run it yourself, from `src/aec`:

```bash
python -m tests.check_full_run
```
