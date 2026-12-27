The SOC dashboard. It shows every live login with its risk score and decision. The service sends the page, so one command starts both.

## Run the demo

You need two terminals. In both, go to `src/aec` and activate the environment:

- Mac and Linux: `source .venv/bin/activate`
- Windows: `.venv\Scripts\activate`

The first time, follow the setup in [CONTRIBUTING.md](../../../CONTRIBUTING.md). On Windows, create the environment with `py -3.12 -m venv .venv`. Then create the dataset:

```bash
python -m generator.dataset
```

**Terminal 1: the service and the dashboard**

```bash
python -m service.app --fresh
```

Wait for the line `Dashboard: http://127.0.0.1:8000`, and open that address in a browser. `--fresh` deletes the logins of the last demo.

**Terminal 2: the live logins**

```bash
python -m service.send_logins --attacks --seconds 0.5
```

The logins appear by themselves, newest on top. Most are normal, so the first alerts can take a minute. A smaller `--seconds` is faster. Ctrl+C stops each program.

To repeat the demo, stop both and start again with `--fresh`. The page can stay open.

## What it shows

- **Local time** is the time in the city of the login. The rows are in the order the service received them, so after a login from another country the hours can look out of order.
- **Risk** and **Decision** come from the service. The page never calculates them. [The service README](../service/README.md#the-decision) explains them. Risk is rounded, so 0.50 can be just below or just above the alarm.
- **The counts** include all the logins the service has scored. The table shows only the latest 100.
- **The page never says that a login is an attack.** The service doesn't get the labels, so it doesn't know.

| Decision | Label | Color |
|---|---|---|
| `allow` | Allow | green |
| `monitor` | Monitor | yellow |
| `extra_verification` | Verify | orange |
| `block` | Block | red. The service doesn't use it before milestone 5. |

## How it works

- Every second the page asks the service for `/feed`, and adds the new rows.
- If the service stops, the page says so, keeps the last logins and keeps trying. After the service starts again, it continues by itself.
- Login values are written as plain text, never as HTML. A user called `<b>noa</b>` looks exactly like that.
- It needs no internet and no build step.

## The files

In `page`, because the service sends every file of that folder to the browser:

- `index.html` – the parts of the page. Comments show where the attack buttons (#28) and the details panel (#27) go.
- `dashboard.css` – colors and sizes. Everything is larger on a wide screen, such as a projector.
- `dashboard.js` – asks for the logins and shows them. `DECISIONS` at the top has the label of each decision.
