// The diagram and the dashboard share one result. Only the camera and inspection
// controls are local to the diagram. All scenario changes use the app's own actions.
window.depthView = (() => {
  const fmt = (n) => n.toLocaleString("en-US", { maximumFractionDigits: 2 });
  const primary = "var(--d-main)",
    warn = "var(--d-warn)",
    muted = "var(--d-fade)";
  let host,
    handles,
    previous = "";
  const text = (x, y, str, anchor = "middle") =>
    `<text x="${x}" y="${y}" text-anchor="${anchor}">${str}</text>`;
  function show({ height, scene, key, title, detail, tip, actions, slider, onSelect }) {
    if (!host) {
      host = document.createElement("section");
      host.className = "depth";
      host.setAttribute("aria-label", key);
      host.innerHTML =
        '<div class="depth-model"></div><div class="depth-copy"><small class="depth-key"></small><h2></h2><p></p><div class="depth-tools"></div><small class="depth-tip"></small></div>';
      const summary = document.getElementById("summary");
      if (summary) summary.after(host);
      else document.querySelector(".studioNav,.layout").before(host);
      host.addEventListener("click", (event) => {
        const part = event.target.closest("[data-part]");
        if (part) {
          handles(part.dataset.part);
          if (part.tagName === "BUTTON" && part.isConnected) part.focus({ preventScroll: true });
        }
      });
    }
    host.hidden = false;
    const el = (s) => host.querySelector(s);
    handles = onSelect;
    el(".depth-model").innerHTML =
      `<svg viewBox="0 0 600 ${height}" aria-hidden="true">${scene}</svg>`;
    el(".depth-key").textContent = key;
    el("h2").textContent = title;
    el("p").textContent = detail;
    el(".depth-tip").textContent = tip;
    const layout = JSON.stringify([actions.map(([id, name]) => [id, name]), slider?.slice(0, 4)]);
    if (previous !== layout) {
      const tools = el(".depth-tools");
      tools.replaceChildren();
      if (slider) {
        const label = document.createElement("label"),
          range = document.createElement("input");
        range.type = "range";
        const [name, min, max, step] = slider;
        Object.assign(range, { min, max, step });
        range.oninput = () => handles("slider", range.valueAsNumber);
        label.append(name, range);
        tools.append(label);
      }
      for (const [id, name] of actions) {
        const b = document.createElement("button");
        b.type = "button";
        b.dataset.part = id;
        b.textContent = name;
        tools.append(b);
      }
      previous = layout;
    }
    if (slider) el("input").value = slider[4];
    host.querySelectorAll(".depth-tools button").forEach((b, i) => {
      const active = actions[i][2];
      if (active !== undefined) b.setAttribute("aria-pressed", String(active));
      else b.removeAttribute("aria-pressed");
    });
  }

  // Project three recorded latency distributions onto parallel time axes.
  // The threshold can only move by 5 ms, so no bin straddles it.
  return (state, report, data) => {
    const rows = data[state.incident].map((run) => {
      const bins = Array(100).fill(0);
      for (const [time, n] of Object.entries(run.histogram))
        bins[Math.max(0, Math.ceil(Number(time) / 5) - 1)] += n;
      return { trial: run.trial, bins };
    });
    const maximum = Math.max(1, ...rows.flatMap((r) => r.bins));
    const X = (j, t) => 85 + (2 - j) * 38 + 0.84 * t,
      Y = (j) => 100 + j * 59;
    let scene = "";
    rows.forEach(({ trial, bins }, j) => {
      const y = Y(j),
        x = X(j, 0),
        active = state.run === "all" || state.run === trial;
      scene += `<g data-part="${j}" opacity="${active ? 1 : 0.36}"><path d="M${x} ${y}h420l-30 44h-420Z" fill="${muted}" opacity=".09"/>
    <path d="M${x} ${y}h420" stroke="${muted}" opacity=".65"/>
    ${text(68, y, "Trial " + (j + 1), "end")}`;
      bins.forEach((n, i) => {
        if (!n) return;
        const h = 80 * Math.sqrt(n / maximum),
          start = X(j, i * 5);
        scene += `<g color="${(i + 1) * 5 <= state.limit ? primary : warn}"><title>${fmt(n)} replies in (${i * 5}, ${i * 5 + 5}] ms</title><rect x="${start}" y="${y - h}" width="3.8" height="${h}"/><path d="M${start} ${y - h}l2 -3h3.8l-2 3Z" opacity=".6"/></g>`;
      });
      scene += "</g>";
    });
    const front = X(2, state.limit),
      back = X(0, state.limit);
    scene += `<path d="M${front} 218v-91L${back} 9V100Z" fill="${warn}" fill-opacity=".13" stroke="${warn}" stroke-width="1.7" pointer-events="none"/>
  ${text(85, 249, "0 ms")}${text(295, 249, "250 ms")}${text(505, 249, "500 ms")}`;
    const r = report.scenarios[state.incident],
      miss = r.sent - r.onTime;
    show({
      height: 262,
      scene,
      key: "Arrival times  /  " + (state.run === "all" ? "All trials" : state.run),
      title: `${fmt(miss)} misses at ${state.limit} ms`,
      detail: `${fmt(r.late)} replies arrived late. ${fmt(r.failed)} requests failed. Moving the deadline can only help the late replies.`,
      tip: "Each ridge shows a trial in 5 ms groups. Heights use a square root scale. The plane marks your deadline.",
      actions: [
        ["all", "All", state.run === "all"],
        ...rows.map(({ trial }, i) => [String(i), "Trial " + (i + 1), state.run === trial]),
      ],
      slider: ["Deadline (ms)", 25, 500, 5, state.limit],
      onSelect: (id, n) => {
        if (id === "slider") {
          const input = document.getElementById("limit");
          input.value = n;
          input.dispatchEvent(new Event("input"));
          return;
        }
        const run = id === "all" ? id : rows[Number(id)].trial;
        document.querySelector('#controls [data-key="run"][data-value="' + run + '"]').click();
      },
    });
  };
})();
