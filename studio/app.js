"use strict";
const $ = (id) => document.getElementById(id);
const num = (n) => n.toLocaleString("en-US", { maximumFractionDigits: 2 });
const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
let state, report;
const stats = (...values) =>
  '<div class="stats">' +
  values
    .map(
      ([k, v]) =>
        '<div class="card"><small>' +
        esc(k) +
        '</small><strong class="big">' +
        esc(v) +
        "</strong></div>",
    )
    .join("") +
  "</div>";
const pill = (v) => '<span class="pill">' + esc(v) + "</span>";
const entry = (title, desc, right) =>
  '<div class="entry"><div><strong>' +
  esc(title) +
  "</strong><small>" +
  esc(desc) +
  "</small></div>" +
  right +
  "</div>";
const panel = (title, body, tag = "") =>
  '<div class="panel"><div class="line"><h2>' +
  esc(title) +
  "</h2>" +
  tag +
  "</div>" +
  body +
  "</div>";
const notice = (title, desc, warn = false) =>
  '<div class="callout ' +
  (warn ? "warning" : "") +
  '"><strong>' +
  esc(title) +
  "</strong><p>" +
  esc(desc) +
  "</p></div>";
const line = (name, figure) =>
  '<div class="line"><strong>' + esc(name) + "</strong>" + pill(figure) + "</div>";
function measure(name, amount, total, desc, alt = false) {
  const pct = (100 * amount) / total;
  return (
    '<div class="measure">' +
    line(name, num(amount) + " of " + num(total)) +
    '<div class="barrow"><div class="track ' +
    (alt ? "alt" : "") +
    '"><span class="fill" style="width:' +
    pct +
    '%"></span></div><span>' +
    pct.toFixed(1) +
    "%</span></div><small>" +
    esc(desc) +
    "</small></div>"
  );
}
function pick(k, title, opts, asSelect = false) {
  const label = '<span class="label">' + esc(title) + "</span>";
  const html = Object.entries(opts)
    .map(([v, name]) =>
      asSelect
        ? '<option value="' +
          esc(v) +
          '" ' +
          (state[k] === v ? "selected" : "") +
          ">" +
          esc(name) +
          "</option>"
        : '<button data-key="' +
          k +
          '" data-value="' +
          esc(v) +
          '" aria-pressed="' +
          (String(state[k]) === v) +
          '">' +
          esc(name) +
          "</button>",
    )
    .join("");
  return asSelect
    ? '<label class="group">' + label + '<select id="' + k + '">' + html + "</select></label>"
    : '<div class="group">' +
        label +
        '<div class="tabs" role="group" aria-label="' +
        esc(title) +
        '">' +
        html +
        "</div></div>";
}
function slider(k, title, min, max, step, suffix) {
  return (
    '<label class="group"><span class="label">' +
    title +
    '<strong id="' +
    k +
    'Value">' +
    state[k] +
    suffix +
    '</strong></span><input type="range" id="' +
    k +
    '" min="' +
    min +
    '" max="' +
    max +
    '" step="' +
    step +
    '" value="' +
    state[k] +
    '" data-unit="' +
    suffix +
    '"></label>'
  );
}
function configure(text, desc, help) {
  $("note").textContent = text;
  $("source").textContent = desc;
  $("help").innerHTML = help.map((p) => "<p>" + esc(p) + "</p>").join("");
}
function controls(html) {
  $("controls").innerHTML = html;
  for (const el of document.querySelectorAll("[data-key]"))
    el.onclick = () => {
      const { key, value } = el.dataset;
      state[key] = value;
      draw();
      document.querySelectorAll("[data-key]").forEach((b) => {
        if (b.dataset.key === key && b.dataset.value === value) b.focus({ preventScroll: true });
      });
    };
  for (const el of document.querySelectorAll("select"))
    el.onchange = () => {
      state[el.id] = el.value;
      draw();
      $(el.id)?.focus({ preventScroll: true });
    };
  for (const el of document.querySelectorAll('#controls input[type="range"]'))
    el.oninput = () => {
      state[el.id] = Number(el.value);
      $(el.id + "Value").textContent = el.value + el.dataset.unit;
      results();
    };
}
$("guide").onclick = () => $("modal").showModal();
$("close").onclick = () => $("modal").close();
$("reset").onclick = () => {
  state = { ...defaults };
  draw();
};
$("save").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            project: document.title,
            source: $("source").textContent,
            settings: state,
            replay: window.ReplicaWatch.snapshot(),
            result: report,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  a.download = document.title.replaceAll(" ", "-").toLowerCase() + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("home").hidden = !location.search.includes("portfolio");
const defaults = { incident: "slow", run: "all", limit: 250 };
const incidents = {
  slow: "Slow replica",
  kill: "Crash",
  freeze: "Frozen replica",
  "kill-single": "Crash · 1 replica",
};
configure(
  "Change the deadline to reclassify recorded responses. The service target is 99% on time.",
  "Java router · Python replicas · Three trials per incident",
  [
    "Each request has a planned start. Choose Watch incident to replay the fault at eight seconds. Select First retry or First failure to inspect one example. A failed or refused request misses the target regardless of how fast the error arrived.",
    "Charts show the percentage of all requests that succeeded on time. A retry means more than one attempt. This control changes the deadline used for analysis, not how a request was originally routed.",
    "Three replicas received 90 requests per second. The single-replica drill used 30 per second. Compare with that different load in mind.",
  ],
);
function draw() {
  controls(
    pick("incident", "Failure scenario", incidents, true) +
      pick("run", "Trial", { all: "All", "run 1": "01", "run 2": "02", "run 3": "03" }) +
      slider("limit", "Deadline", 25, 500, 5, " ms"),
  );
  results();
}
function count(name) {
  const groups = DATA[name].filter((g) => state.run === "all" || g.trial === state.run);
  let sent = 0,
    ok = 0,
    onTime = 0,
    retried = 0;
  for (const g of groups) {
    sent += g.sent;
    retried += g.retried;
    for (const [ms, amount] of Object.entries(g.histogram)) {
      ok += amount;
      if (Number(ms) <= state.limit) onTime += amount;
    }
  }
  return { sent, onTime, late: ok - onTime, failed: sent - ok, retried };
}
function results() {
  const all = Object.fromEntries(Object.keys(DATA).map((k) => [k, count(k)])),
    r = all[state.incident],
    pass = r.onTime >= r.sent * 0.99;
  report = { scenarios: all, meetsTarget: pass };
  const traffic =
    state.incident === "kill-single" ? "1 replica at 30 requests/s" : "3 replicas at 90 requests/s";
  window.ReplicaWatch.attach(state, draw);
  window.depthView(state, report, DATA);
  $("out").innerHTML =
    stats(
      ["Deadline misses", num(r.sent - r.onTime)],
      ["Late answers", num(r.late)],
      ["Failed requests", num(r.failed)],
    ) +
    panel(
      incidents[state.incident],
      measure("On time", r.onTime, r.sent, traffic + " · " + r.retried + " retried requests") +
        notice(
          pass ? "Meets the 99% target" : "Below the 99% target",
          "At " +
            state.limit +
            " ms the error budget allows " +
            Math.floor(0.01 * r.sent) +
            " misses. " +
            (r.late > r.failed
              ? "Most misses came from late answers. Check tail latency before adding capacity."
              : "Include unsuccessful requests when measuring availability."),
          !pass,
        ),
      pill(state.run === "all" ? "All trials" : state.run),
    ) +
    panel(
      "Compare incidents",
      Object.entries(incidents)
        .map(([k, v]) =>
          entry(
            v,
            num(all[k].sent) + " requests · " + num(all[k].retried) + " retried",
            pill(num(all[k].sent - all[k].onTime) + " misses"),
          ),
        )
        .join(""),
    );
}
state = { ...defaults };
draw();
