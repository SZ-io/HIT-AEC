// Asks the service for the latest logins every second, and shows them. It never calculates a score or a decision.
// Login values are always written with textContent, so the browser never reads them as HTML.

const SECONDS_BETWEEN = 1;
const SECONDS_TO_WAIT = 5;
const ROWS = 100;

// How to show each decision of service/decision.py. "style" is a class in dashboard.css.
const DECISIONS = {
  allow: { label: "Allow", countLabel: "Allowed", style: "allow" },
  monitor: { label: "Monitor", countLabel: "Monitored", style: "monitor" },
  extra_verification: { label: "Verify", countLabel: "Asked to verify", style: "verify" },
  block: { label: "Block", countLabel: "Blocked", style: "block" },
};
const VERBS = {
  allow: "was allowed",
  monitor: "is being monitored",
  extra_verification: "needs verification",
  block: "was blocked",
};
const MODEL_LABELS = {
  isolation_forest: "Isolation Forest",
  local_outlier_factor: "Local Outlier Factor",
  gaussian_mixture: "Gaussian Mixture",
  autoencoder: "Autoencoder",
  variational_autoencoder: "Variational AE",
  compression: "Compression",
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const byId = (id) => document.getElementById(id);
const state = {
  connected: false,
  filter: "all",
  selectedId: null,
  logins: [],
  counts: {},
  thresholds: { monitor: 0.6, extra_verification: 0.8, block: 0.93 },
};
const rows = new Map(); // login ID -> its row in the table

function initAttackButtons() {
  for (const button of document.querySelectorAll(".atk")) {
    button.addEventListener("click", () => runSimulation(button));
  }
  const startBtn = byId("btn-start");
  const stopBtn = byId("btn-stop");
  if (startBtn) startBtn.addEventListener("click", () => toggleStream("start"));
  if (stopBtn) stopBtn.addEventListener("click", () => toggleStream("stop"));
}

async function toggleStream(action) {
  const startBtn = byId("btn-start");
  const stopBtn = byId("btn-stop");
  if (startBtn) startBtn.disabled = true;
  if (stopBtn) stopBtn.disabled = true;
  try {
    const answer = await fetch(`/stream/${action}`, {
      method: "POST",
      signal: AbortSignal.timeout(SECONDS_TO_WAIT * 1000),
    });
    if (!answer.ok) {
      throw new Error(`Could not ${action} stream (error ${answer.status}).`);
    }
    await refreshNow();
  } catch (error) {
    showConnection("problem", "Stream control error", error.message);
  }
}

function updateStreamControls(streaming) {
  const startBtn = byId("btn-start");
  const stopBtn = byId("btn-stop");
  if (streaming === false) {
    if (startBtn) startBtn.disabled = false;
    if (stopBtn) stopBtn.disabled = true;
    showConnection("paused", "Paused");
  } else {
    if (startBtn) startBtn.disabled = true;
    if (stopBtn) stopBtn.disabled = false;
    showConnection("live", "Live, simulated data");
  }
}

async function runSimulation(button) {
  const attackType = button.dataset.attack;
  button.disabled = true;
  try {
    const answer = await fetch(`/simulate/${attackType}`, {
      method: "POST",
      signal: AbortSignal.timeout(15000),
    });
    if (!answer.ok) {
      throw new Error(`Simulation failed (error ${answer.status}).`);
    }
    const scored = await answer.json();
    state.filter = "all";
    state.selectedId = scored.login.login_id;
    await refreshNow();
  } catch (error) {
    showConnection("problem", "Simulation error", error.message);
  } finally {
    button.disabled = false;
  }
}

async function refreshNow() {
  const feed = await getFeed();
  if (!state.connected) clearRows();
  state.counts = feed.counts;
  state.logins = feed.logins;
  if (feed.thresholds) state.thresholds = feed.thresholds;
  renderAll();
  updateStreamControls(feed.streaming);
  state.connected = true;
}

async function update() {
  try {
    await refreshNow();
  } catch (error) {
    showConnection("problem", "Not connected", error.message);
    state.connected = false;
  }
  setTimeout(update, SECONDS_BETWEEN * 1000);
}

async function getFeed() {
  let answer;
  try {
    answer = await fetch(`/feed?limit=${ROWS}`, { signal: AbortSignal.timeout(SECONDS_TO_WAIT * 1000) });
  } catch {
    throw new Error(
      "The service is not running. Start it from src/aec with: python -m service.app. " +
        "This page reconnects by itself."
    );
  }
  if (!answer.ok) {
    throw new Error(`The service has a problem (error ${answer.status}). Its terminal shows more. Trying again.`);
  }
  return answer.json();
}

function showConnection(style, text, problem = "") {
  byId("status").className = style;
  setText(byId("status"), text);
  setText(byId("problem"), problem);
  byId("problem").hidden = !problem;
}

function renderAll() {
  showCounts();
  showLogins();
  showDetails();
}

function showCounts() {
  const total = sum(state.counts);
  const items = [countButton("all", total, "All", "")];
  for (const decision of ["block", "extra_verification", "monitor", "allow"]) {
    const number = state.counts[decision] ?? 0;
    const { countLabel, style } = look(decision);
    items.push(countButton(decision, number, countLabel, style));
  }
  for (const [decision, number] of Object.entries(state.counts)) {
    if (!DECISIONS[decision]) items.push(countButton(decision, number, decision, "unknown"));
  }
  byId("counts").replaceChildren(...items);
}

function countButton(key, number, label, style) {
  const item = element("button", `count ${style}`);
  item.type = "button";
  item.setAttribute("aria-pressed", String(state.filter === key));
  item.addEventListener("click", () => {
    state.filter = key;
    renderAll();
  });
  item.append(element("strong", "", number), element("span", "", label));
  return item;
}

function showLogins() {
  const shown = state.logins.filter((s) => state.filter === "all" || s.decision === state.filter);
  const active = DECISIONS[state.filter];
  setText(byId("feed-title"), active ? `Logins ${active.countLabel.toLowerCase()}` : "All logins");

  if (!state.selectedId && shown.length > 0) {
    state.selectedId = shown[0].login.login_id;
  }

  const wanted = new Set(shown.map((scored) => scored.login.login_id));
  for (const [id, row] of rows) {
    if (!wanted.has(id)) {
      row.remove();
      rows.delete(id);
    }
  }
  for (const scored of [...shown].reverse()) {
    const id = scored.login.login_id;
    let row = rows.get(id);
    if (!row) {
      row = loginRow(scored);
      if (state.connected) row.classList.add("new");
      rows.set(id, row);
      byId("logins").prepend(row);
    }
    const isSelected = id === state.selectedId;
    row.classList.toggle("selected", isSelected);
    const pick = row.querySelector(".row-pick");
    if (pick) pick.setAttribute("aria-pressed", String(isSelected));
  }

  byId("empty").hidden = shown.length > 0;
  setText(
    byId("empty-text"),
    state.logins.length === 0
      ? "No logins yet. They will appear here by themselves."
      : "No logins with this decision yet."
  );
  byId("empty-hint").hidden = state.logins.length > 0;
  byId("limit").hidden = sum(state.counts) <= state.logins.length;
  setText(byId("limit"), `The table shows the latest ${state.logins.length} logins. The counts include all of them.`);
}

function clearRows() {
  rows.clear();
  byId("logins").replaceChildren();
}

function loginRow(scored) {
  const { login, risk_score, decision, network_known } = scored;
  const { label, style } = look(decision);

  const userCell = element("th", "user");
  userCell.scope = "row";
  const pick = element("button", "row-pick", login.user_id);
  pick.type = "button";
  userCell.append(pick);

  const network = element("td", "network", network_known ? "Known" : "New");
  network.append(element("small", "", `${login.isp} · ${login.ip_address}`));

  const answer = element("td", "decision");
  answer.append(element("span", `badge ${style}`, label));

  const row = element("tr");
  row.addEventListener("click", () => {
    state.selectedId = login.login_id;
    renderAll();
  });
  row.append(
    element("td", "time", localTime(login.timestamp)),
    userCell,
    element("td", "city", login.city),
    element("td", "device", login.device),
    network,
    element("td", "risk", risk_score.toFixed(2)),
    answer
  );
  return row;
}

function showDetails() {
  const selected =
    state.logins.find((s) => s.login.login_id === state.selectedId) ??
    state.logins.find((s) => state.filter === "all" || s.decision === state.filter) ??
    state.logins[0];

  if (!selected) {
    byId("details-empty").hidden = false;
    byId("details-body").hidden = true;
    return;
  }

  byId("details-empty").hidden = true;
  byId("details-body").hidden = false;

  const { label, style } = look(selected.decision);
  const verb = VERBS[selected.decision] ?? `got ${label}`;
  setText(byId("det-title"), `${selected.login.user_id}\u2019s login ${verb}`);
  setText(
    byId("det-sub"),
    `${localTime(selected.login.timestamp)}, ${selected.login.city}, ${selected.login.device.toLowerCase()}`
  );
  const scoreEl = byId("det-score");
  scoreEl.className = `big-score ${style}`;
  setText(scoreEl, selected.risk_score.toFixed(2));

  // Threshold bar and triangle marker mapped piecewise-linearly so the arrow always matches the colored zone.
  const t = state.thresholds;
  byId("det-bar").style.gridTemplateColumns = "55fr 18fr 15fr 12fr";
  byId("det-marker").style.left = `${markerPosition(selected.risk_score, t).toFixed(1)}%`;

  // Reason bars.
  const reasons = selected.reasons ?? [];
  const reasonNodes = reasons.map((reason) => {
    const row = element("div", "reason-row");
    const bg = element("span", "bar-bg");
    const fill = element("span", `bar-fill ${reason.impact >= 0 ? "bar-raise" : "bar-lower"}`);
    fill.style.width = `${Math.min(Math.abs(reason.impact), 100)}%`;
    bg.append(fill);
    row.append(element("span", "", reason.text), bg);
    return row;
  });
  byId("det-reasons").replaceChildren(...reasonNodes);

  // Per-model normalized scores grid.
  const modelScores =
    selected.normalized_scores && Object.keys(selected.normalized_scores).length > 0
      ? selected.normalized_scores
      : selected.scores;
  const modelNodes = Object.entries(modelScores).map(([name, value]) => {
    const item = element("div", "model-item");
    item.append(
      element("span", "model-name", MODEL_LABELS[name] ?? name),
      element("span", "model-val", Number(value).toFixed(2))
    );
    return item;
  });
  byId("det-models").replaceChildren(...modelNodes);

  const count = Object.keys(modelScores).length;
  const ruleText = selected.safety_rule_triggered
    ? `Average ${Number(selected.mean_score).toFixed(2)}, raised to ${selected.risk_score.toFixed(2)} because two model families were above 0.99.`
    : `The risk score is the average of the ${count} models.`;
  setText(byId("det-rule"), ruleText);

  setText(byId("det-mitre"), selected.mitre_attack ?? "No technique matched");
}

function markerPosition(score, t) {
  let pos;
  if (score < t.monitor) {
    pos = (score / Math.max(t.monitor, 1e-6)) * 55;
  } else if (score < t.extra_verification) {
    pos = 55 + ((score - t.monitor) / Math.max(t.extra_verification - t.monitor, 1e-6)) * 18;
  } else if (score < t.block) {
    pos = 73 + ((score - t.extra_verification) / Math.max(t.block - t.extra_verification, 1e-6)) * 15;
  } else {
    pos = 88 + ((score - t.block) / Math.max(1 - t.block, 1e-6)) * 12;
  }
  return Math.min(Math.max(pos, 1), 99);
}

// "2026-05-12T09:30:00+03:00" -> "12 May 09:30". This is the time in the city of the login.
function localTime(timestamp) {
  const [date, time] = timestamp.split("T");
  const [, month, day] = date.split("-");
  return `${day} ${MONTHS[month - 1]} ${time.slice(0, 5)}`;
}

function look(decision) {
  return DECISIONS[decision] ?? { label: decision, countLabel: decision, style: "unknown" };
}

function element(tag, className = "", text = "") {
  const created = document.createElement(tag);
  created.className = className;
  created.textContent = text;
  return created;
}

function setText(target, text) {
  if (target.textContent !== text) target.textContent = text;
}

function sum(counts) {
  return Object.values(counts).reduce((total, number) => total + number, 0);
}

initAttackButtons();
update();
