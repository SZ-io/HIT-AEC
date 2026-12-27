// Asks the service for the latest logins every second, and shows them. It never calculates a score or a decision.
// Login values are always written with textContent, so the browser never reads them as HTML.

const SECONDS_BETWEEN = 1;
const SECONDS_TO_WAIT = 5; // for an answer of the service
const ROWS = 100;

// How to show each decision of service/decision.py. "style" is a class in dashboard.css.
const DECISIONS = {
  allow: { label: "Allow", countLabel: "Allowed", style: "allow" },
  monitor: { label: "Monitor", countLabel: "Monitored", style: "monitor" },
  extra_verification: { label: "Verify", countLabel: "Asked to verify", style: "verify" },
  block: { label: "Block", countLabel: "Blocked", style: "block" },
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const byId = (id) => document.getElementById(id);
const rows = new Map(); // login ID -> its row in the table
let connected = false;

async function update() {
  try {
    const feed = await getFeed();
    if (!connected) clearRows(); // the service may have started again with other logins
    showCounts(feed.counts);
    showLogins(feed.logins, feed.counts);
    showConnection("live", "Live, simulated data");
    connected = true;
  } catch (error) {
    showConnection("problem", "Not connected", error.message);
    connected = false;
  }
  setTimeout(update, SECONDS_BETWEEN * 1000); // also after a problem, so the page reconnects by itself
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

function showCounts(counts) {
  const total = sum(counts);
  const items = [count(total, "All logins", "")];
  for (const [decision, number] of Object.entries(counts)) {
    const { countLabel, style } = look(decision);
    items.push(count(number, countLabel, style));
  }
  byId("counts").replaceChildren(...items);
}

function count(number, label, style) {
  const item = element("div", `count ${style}`);
  item.append(element("strong", "", number), element("span", "", label));
  return item;
}

// Adds only the new rows, so the rest of the table doesn't move or lose its place.
function showLogins(logins, counts) {
  const ids = new Set(logins.map((scored) => scored.login.login_id));
  for (const [id, row] of rows) {
    if (!ids.has(id)) {
      row.remove();
      rows.delete(id);
    }
  }
  for (const scored of [...logins].reverse()) { // the oldest first, so the newest ends on top
    const id = scored.login.login_id;
    if (!rows.has(id)) {
      const row = loginRow(scored);
      if (connected) row.classList.add("new"); // not when the page has just opened
      rows.set(id, row);
      byId("logins").prepend(row);
    }
  }
  byId("empty").hidden = logins.length > 0;
  byId("limit").hidden = sum(counts) <= logins.length;
  setText(byId("limit"), `The table shows the latest ${logins.length} logins. The counts include all of them.`);
}

function clearRows() {
  rows.clear();
  byId("logins").replaceChildren();
}

function loginRow({ login, risk_score, decision }) {
  const { label, style } = look(decision);
  const user = element("th", "user", login.user_id);
  user.scope = "row";
  const network = element("td", "network", login.isp);
  network.append(element("small", "", login.ip_address));
  const answer = element("td", "decision");
  answer.append(element("span", `badge ${style}`, label));

  const row = element("tr");
  row.append(
    element("td", "time", localTime(login.timestamp)),
    user,
    element("td", "city", login.city),
    element("td", "device", login.device),
    network,
    element("td", "risk", risk_score.toFixed(2)),
    answer
  );
  return row;
}

// "2026-05-12T09:30:00+03:00" -> "12 May 09:30". This is the time in the city of the login.
// A Date object would change it to the time zone of this computer.
function localTime(timestamp) {
  const [date, time] = timestamp.split("T");
  const [, month, day] = date.split("-");
  return `${day} ${MONTHS[month - 1]} ${time.slice(0, 5)}`;
}

// A decision that this page doesn't know is still shown, with its own name.
function look(decision) {
  return DECISIONS[decision] ?? { label: decision, countLabel: decision, style: "unknown" };
}

function element(tag, className = "", text = "") {
  const created = document.createElement(tag);
  created.className = className;
  created.textContent = text;
  return created;
}

// Changes the text only if it is different, so a screen reader doesn't repeat it every second.
function setText(target, text) {
  if (target.textContent !== text) target.textContent = text;
}

function sum(counts) {
  return Object.values(counts).reduce((total, number) => total + number, 0);
}

update();
