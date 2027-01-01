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
  for (const el of document.querySelectorAll('input[type="range"]'))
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
const defaults = { phase: "overload", deadline: 10, note: "58" };
configure(
  "A timely stream must finish and deliver its first token within the selected wait. Review one extraction below.",
  "llama.cpp · Q4 on CPU · Four slots",
  [
    "The queue test reclassifies two recorded rounds at the selected deadline. The bounded setup refuses work when the waiting line fills. The unbounded setup allows callers to give up.",
    "The independent answer-quality check uses two fictional notes from a 100-note experiment. Check the current machine and time period before accepting a duration.",
    "The edited field is checked only against the known synthetic answer. No real record is changed.",
  ],
);
function draw() {
  controls(
    pick("phase", "Traffic", { overload: "Overload", "normal again": "Recovery" }) +
      slider("deadline", "First token limit", 1, 30, 1, " s") +
      pick("note", "Review example", { 58: "Note 58", 2: "Note 2" }),
  );
  results();
}
function results() {
  const checks = ["limited line", "endless line"].map((name) => {
    const r = DATA[name][state.phase],
      timely = r.waits.filter((t) => t <= state.deadline).length;
    return {
      name,
      sent: r.sent,
      timely,
      late: r.waits.length - timely,
      refused: r.refused,
      abandoned: r.abandoned,
    };
  });
  const note = DATA.examples[state.note];
  const field = "duration" + state.note;
  report = { checks, sample: note.text, draft: note.reply };
  $("out").innerHTML =
    stats(
      ["Short queue", checks[0].timely],
      ["Unlimited queue", checks[1].timely],
      ["Arrivals per setup", checks[0].sent],
    ) +
    panel(
      "Timely completions",
      checks
        .map((r, i) =>
          measure(
            i ? "Unlimited queue" : "Short queue",
            r.timely,
            r.sent,
            r.late + " late · " + r.refused + " refused · " + r.abandoned + " gave up",
            i === 1,
          ),
        )
        .join(""),
      pill("Within " + state.deadline + " s"),
    ) +
    panel(
      "Review the draft",
      "<p>" +
        esc(note.text) +
        "</p>" +
        entry(
          note.reply.machine + " · " + note.reply.problem,
          "Model output",
          pill(note.reply.minutes_down + " minutes"),
        ) +
        '<label>Minutes down for this machine<input id="minutes" type="number" min="0" max="10080" step="1" required value="' +
        esc(state[field] ?? note.reply.minutes_down) +
        '"></label><div class="actions"><button id="check" class="primary">Check draft</button><button id="reveal">Show answer</button></div><div id="feedback"></div>',
      pill("Note " + state.note),
    );
  $("minutes").oninput = () => {
    state[field] = $("minutes").value;
    delete state["checked" + state.note];
    $("feedback").innerHTML = "";
    delete report.review;
  };
  $("check").onclick = () => {
    if (!$("minutes").reportValidity()) return;
    const v = $("minutes").valueAsNumber,
      ok = v === note.expected.minutes_down;
    state[field] = v;
    state["checked" + state.note] = true;
    report.review = { minutes_down: v, matches: ok };
    $("feedback").innerHTML = notice(
      ok ? "Matches the reference" : "Needs review",
      ok
        ? "The duration matches the generated source facts."
        : "Read the current machine’s downtime again. A duration from a different incident can be valid JSON and still be wrong.",
      !ok,
    );
  };
  $("reveal").onclick = () => {
    $("minutes").value = note.expected.minutes_down;
    $("check").click();
  };
  if (state["checked" + state.note]) $("check").click();
}
state = { ...defaults };
draw();
