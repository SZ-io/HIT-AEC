The detection service. It receives one login at a time, scores it with the saved models, and returns a decision. It never trains.

## Run it

From `src/aec`, with the environment active. If you don't have the dataset yet, create it first with `python -m generator.dataset`.

```bash
python -m service.app             # start the service. Ctrl+C stops it.
python -m service.app --fresh     # delete the service database first, and start with a new one
```

It also shows the [dashboard](../dashboard/README.md), on http://127.0.0.1:8000.

Then, in a second terminal:

```bash
python -m service.send_logins                                      # send the live logins, one every 1.5 seconds
python -m service.send_logins --seconds 0.2 --count 100 --attacks  # faster, 100 logins, with attacks
```

- **To repeat a demo**, start the service with `--fresh` and send the same logins again. Without it, the service answers with the saved decisions.
- **To change between sending with and without `--attacks`**, also start with `--fresh`. The attacks fall between the other logins, so they can be refused as out of time order.
- `--port` and `--database` (service), and `--url` (sender), change the defaults.
- **Only this computer can reach the service.** It listens on 127.0.0.1.

## The addresses

Open http://127.0.0.1:8000/docs to see and try them in the browser.

| Address | What it does |
|---|---|
| `POST /logins` | Scores one login, in the format of [LOGIN_FORMAT.md](../LOGIN_FORMAT.md) |
| `GET /logins?limit=50` | The latest scored logins, newest first. At most 1000. |
| `GET /logins/{login_id}` | One scored login |
| `GET /feed?limit=100` | What the dashboard shows: a count for each decision over all the scored logins, and the latest ones |
| `GET /health` | The loaded models and the number of logins |

The first three return logins with their answer:

```json
{
  "login": {"login_id": "ecf2abea-ed8c-438d-95b0-f325d36b40b7", "user_id": "user_06", "...": "..."},
  "scores": {"isolation_forest": 0.510968, "autoencoder": 0.037798},
  "risk_score": 0.4467,
  "decision": "allow"
}
```

When something is wrong, `detail` in the answer explains it:

| Code | Meaning |
|---|---|
| 201 | A new login. It was scored and saved. |
| 200 | We already have this login. This is its saved decision, and it isn't counted twice. |
| 404 | There is no scored login with this ID |
| 409 | The login is earlier than the user's last one, its ID belongs to a different login, or it is a login of the dataset |
| 422 | The login is invalid, or it has a label field such as `is_attack` |

A refused login is not saved and doesn't change the history. If the models or the dataset are missing, the service doesn't start and says why.

## The decision

This is a simple first version, only in `decision.py`. Milestone 5 replaces it.

| Models above their threshold | Decision |
|---|---|
| none | `allow` |
| one | `monitor` |
| both | `extra_verification` |

**The risk score is between 0 and 1.** Each model gets `score / (score + threshold)`, so 0.5 is exactly its threshold, and the risk score is the higher of the two. Above 0.5 means that at least one model raised an alarm.

- It is not the chance of an attack.
- A `monitor` login can have a higher risk score than an `extra_verification` one, because the risk score looks only at the higher model.
- Our models can't give a negative score. If another model does, its risk is 0.

## The history

- **Everything is in one SQLite file**, `data/service.db`. It is not in GitHub.
- **A new database starts with all the logins of the dataset**, also the test part, because the live logins come after it. They have no labels, scores or decisions.
- **After a restart the history is the same.** The service gives the saved logins to the feature code again, in the same order. This takes about a second.
- **Only one program can open the file.** To look inside with another tool, stop the service first.
- **`--fresh` deletes only our own database.** The file has a mark that we put in it. Without the mark, or while a service is using it, nothing is deleted.

## The files

- `app.py` – the addresses, the dashboard page and the start command.
- `detector.py` – handles one login: features, scores, decision and saving.
- `decision.py` – combines the scores. Replaced in milestone 5.
- `storage.py` – the SQLite file.
- `send_logins.py` – sends the live logins of the generator.
