// Times in the decoder are integer units of 0.01 ms. Preserve original planned order
// for request IDs, and index completions separately for scrubbing and rolling totals.
function decodeFleet(tape) {
  const bytes = Uint8Array.from(atob(tape.records), (c) => c.charCodeAt(0)),
    view = new DataView(bytes.buffer);
  const rows = [],
    counts = [[], [], []];
  let start = 0;
  for (let i = 0; i < bytes.length; i += 5) {
    start += view.getUint16(i, true) * 10;
    const duration = view.getUint16(i + 2, true),
      code = bytes[i + 4],
      replica = code >> 2;
    const row = {
      id: rows.length + 1,
      start,
      duration,
      replica,
      attempts: code & 3,
      end: start + duration,
    };
    rows.push(row);
    if (replica) counts[replica - 1].push(row.end);
  }
  for (const list of counts) list.sort((a, b) => a - b);
  const done = rows.slice().sort((a, b) => a.end - b.end);
  return {
    rows,
    counts,
    done,
    pool: tape.pool,
    example: rows.find((r) => !r.replica || r.attempts > 1),
    peak: rows.reduce(
      (a, r) => (r.replica && r.duration > a.duration ? r : a),
      rows.find((r) => r.replica),
    ),
    end: Math.max(3000000, done.at(-1).end),
  };
}
function fleetIndex(list, t) {
  let a = 0,
    b = list.length;
  while (a < b) {
    const j = (a + b) >> 1;
    if ((list[j].end ?? list[j]) <= t) a = j + 1;
    else b = j;
  }
  return a;
}
window.ReplicaWatch = (() => {
  const root = document.querySelector(".rw"),
    el = (s) => document.getElementById("rw-" + s);
  const set = (id, s) => {
    const e = el(id);
    if (e.textContent !== s) e.textContent = s;
  };
  const press = (e, v) => {
    if (e.getAttribute("aria-pressed") !== String(v)) e.setAttribute("aria-pressed", String(v));
  };
  const list = (s) => Array.from(root.querySelectorAll(s));
  const fmt = (n) => n.toLocaleString("en-US"),
    sec = (t) => (t / 100000).toFixed(3) + " s";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)"),
    cache = new Map();
  const network = replicaNetwork(el("network"), inspect);
  let state,
    name,
    trial,
    run,
    meta,
    t = 0,
    selected,
    focus = 0,
    flat = false,
    slow = false,
    frame = 0,
    playing = false,
    last = 0,
    finish,
    forced = false;
  let tracing = null,
    graphKey = "",
    summary,
    prevLimit;
  const chart = el("graph"),
    brush = chart.getContext("2d");
  function faultEnd() {
    return name === "slow" ? 1600000 : Math.round(run.pool.at(-1)[0] * 100000);
  }
  function stage() {
    return t < 800000 ? 0 : t < faultEnd() ? 1 : 2;
  }
  function pool() {
    return run.pool.findLast(([at]) => Math.round(at * 100000) <= t)?.[1] ?? null;
  }
  function status() {
    if (stage() !== 1) return "Ready";
    if (name === "slow") return "Slow";
    if (name === "freeze") return t < 1600000 ? "Frozen" : "Returning";
    return pool() === meta.size ? "Down" : "Restarting";
  }
  function counts() {
    return run.counts
      .slice(0, meta.size)
      .map((seq) => fleetIndex(seq, t) - fleetIndex(seq, t - 50000));
  }
  function inspect(i) {
    stop();
    focus = focus === i ? 0 : i;
    paint();
  }
  function graph() {
    if (!run) return;
    const w = chart.clientWidth,
      h = chart.clientHeight,
      scale = Math.min(2, devicePixelRatio || 1);
    const k = [name, trial, state.limit, w, h, scale].join("/");
    if (!w || k === graphKey) return;
    graphKey = k;
    chart.width = Math.round(w * scale);
    chart.height = Math.round(h * scale);
    brush.setTransform(scale, 0, 0, scale, 0, 0);
    const x = (n) => (w * n) / run.end,
      y = (ms) => h - 10 - (ms / Math.max(400, state.limit + 30)) * (h - 15);
    brush.fillStyle = "#eef3f9";
    brush.fillRect(0, 0, w, h);
    brush.fillStyle = "#e0e8f9";
    brush.fillRect(x(800000), 0, x(faultEnd() - 800000), h);
    brush.strokeStyle = "#a8bbd7";
    brush.setLineDash([4, 4]);
    brush.beginPath();
    brush.moveTo(0, y(state.limit));
    brush.lineTo(w, y(state.limit));
    brush.stroke();
    brush.setLineDash([]);
    let late = 0,
      fail = 0,
      retries = 0;
    for (const r of run.done) {
      if (r.attempts > 1) retries++;
      const miss = r.duration > state.limit * 100,
        px = x(r.end);
      if (!r.replica) {
        fail++;
        brush.fillStyle = "#c72d47";
        brush.fillRect(px - 1, h - 6, 2, 6);
        continue;
      }
      if (miss) late++;
      brush.fillStyle = miss ? "#c05000" : "#1664cf9e";
      brush.beginPath();
      brush.arc(px, y(r.duration / 100), miss ? 2.65 : 1.65, 0, 2 * Math.PI);
      brush.fill();
    }
    summary = { sent: run.rows.length, late, failed: fail, retried: retries };
    set("trial", "Trial 0" + (trial + 1) + " total");
    set(
      "counts",
      fmt(run.rows.length) +
        " requests · " +
        retries +
        " retried · " +
        late +
        " late · " +
        fail +
        " failed",
    );
    set("graphnote", "Dashed line = " + state.limit + " ms");
  }
  function explain(ready) {
    const s = stage(),
      other = meta.size === 1;
    const [title, copy] =
      s === 0
        ? [
            other ? "One copy handles every request" : "The router shares the work",
            other
              ? "Every prediction depends on R1. At eight seconds the test stops it."
              : "Each replica runs the same model. The router sends new requests to the least busy copy with room. Watch R1 at eight seconds.",
          ]
        : s === 2
          ? [
              name === "slow"
                ? "The extra delay is gone"
                : other
                  ? "The only copy is back"
                  : "All three copies are in use",
              name === "slow"
                ? "The test stopped adding 200 ms at 16 s. Earlier requests can still finish late. The router kept all three copies in use."
                : "At " +
                  run.pool.at(-1)[0].toFixed(2) +
                  " s the monitor saw " +
                  (other
                    ? "R1 in use again. The requests that already failed still count as misses."
                    : "three copies in use again. The returning copy can take new requests."),
            ]
          : name === "slow"
            ? [
                "Slow, but still in use",
                "R1 adds 200 ms to each prediction. It passes health checks, so the router keeps sending it work. A retry can succeed too late.",
              ]
            : name === "freeze"
              ? [
                  "R1 stops responding",
                  ready === 3
                    ? "Connections stay open. The router still lists three copies while calls wait for a timeout."
                    : t >= 1600000
                      ? "The freeze ended at 16 s. The monitor has not yet seen R1 return to the pool."
                      : "The router has stopped using R1. R2 and R3 can still answer while R1 is frozen.",
                ]
              : other
                ? [
                    "No backup can take over",
                    "R1 crashed. Until it restarts, callers can receive HTTP 503, meaning no prediction is available. A longer deadline cannot fix a failed request.",
                  ]
                : [
                    "Two copies cover the crash",
                    ready === 3
                      ? "R1 has crashed. The monitor has not yet sampled a smaller pool. A connection error can trigger a quick retry."
                      : "R1 is restarting. The router can send work to R2 and R3. In this drill, a fast retry kept callers within the original 250 ms deadline.",
                  ];
    set("title", title);
    set("copy", copy);
    set(
      "chapter",
      ["Before the fault", "Incident", "Recovery"][s] + "   /   TRIAL 0" + (trial + 1),
    );
    set(
      "pool",
      ready === null ? "Waiting for first sample" : ready + " of " + meta.size + " in use",
    );
    set("rate", meta.rate + " requests/s · Replies in last 0.5 s");
    list("[data-stage]").forEach((b) => press(b, Number(b.dataset.stage) === s));
  }
  function request() {
    const r = selected;
    el("follow").disabled = !r;
    set("follow", tracing ? "↻ Restart wait" : "▶ Replay wait");
    const valid = Boolean(r?.replica),
      fail = r && !valid,
      ms = r ? r.duration / 100 : 0;
    if (document.activeElement !== el("row")) el("row").value = r?.id ?? "";
    el("prev").disabled = !r || r.id === 1;
    el("next").disabled = r?.id === run.rows.length;
    if (tracing) {
      const elapsed = (t - r.start) / 100;
      set("status", "Waiting · 0.1×");
      set("ms", elapsed.toFixed(2) + " ms");
      set("result", elapsed > state.limit ? "Deadline passed" : "Waiting");
      set("route", "From planned start");
      set("limit-text", state.limit + " ms limit");
      el("bar").style.width = elapsed / 5 + "%";
      el("mark").style.left = state.limit / 5 + "%";
      el("request").dataset.outcome = elapsed > state.limit ? "late" : "ok";
      return;
    }
    set(
      "status",
      r
        ? "HTTP " +
            (fail ? "503" : "200") +
            " · " +
            r.attempts +
            (r.attempts === 1 ? " attempt" : " attempts")
        : "Awaiting a result",
    );
    set("ms", r ? ms.toFixed(2) + " ms" : "—");
    const diff = r ? r.duration - state.limit * 100 : 0;
    set(
      "result",
      !r
        ? ""
        : fail
          ? "No prediction"
          : diff > 0
            ? (diff / 100).toFixed(2) + " ms late"
            : "On time",
    );
    el("request").dataset.outcome = fail ? "failed" : diff > 0 ? "late" : "ok";
    el("bar").style.width = ms / 5 + "%";
    el("mark").style.left = state.limit / 5 + "%";
    set(
      "route",
      !r ? "No completed request" : fail ? "Service unavailable" : "Answered by R" + r.replica,
    );
    set("limit-text", state.limit + " ms limit");
    el("row").title = r
      ? "Planned at " +
        (r.start / 100000).toFixed(4) +
        " s. Result at " +
        (r.end / 100000).toFixed(5) +
        " s."
      : "Request number";
  }
  function paint() {
    const ready = pool(),
      totals = counts(),
      label = status();
    explain(ready);
    request();
    el("focus").hidden = !focus;
    if (focus) {
      const seq = run.counts[focus - 1];
      const before = fleetIndex(seq, 799999),
        during = fleetIndex(seq, faultEnd() - 1) - before;
      const per = (n, d) => (n / d).toFixed(1);
      set(
        "detail",
        "R" +
          focus +
          " replies/s · " +
          per(before, 8) +
          " before · " +
          per(during, (faultEnd() - 800000) / 100000) +
          " during fault",
      );
    }
    network.render({
      time: reduce.matches ? 235 : t / 100,
      counts: totals,
      status: label,
      size: meta.size,
      focus,
    });
    const desc = totals
      .map((v, j) => "R" + (j + 1) + " " + (j === 0 ? label : "Ready") + ", " + v + " replies")
      .join(". ");
    el("network").setAttribute("aria-label", "Replies in the last half second. " + desc);
    set("clock", sec(t));
    el("time").value = t;
    el("needle").style.left = (100 * t) / run.end + "%";
    el("time").setAttribute("aria-valuetext", sec(t) + " · " + el("title").textContent);
    if (!playing)
      set(
        "live",
        el("title").textContent +
          ". " +
          desc +
          (selected
            ? ". Request " +
              selected.id +
              ". " +
              el("ms").textContent +
              ". " +
              el("result").textContent
            : ""),
      );
    buttons();
  }
  function buttons() {
    set("toggle", playing ? "Ⅱ Pause" : t === run.end ? "↺ Replay" : "▷ Resume");
    press(el("toggle"), playing);
  }
  function stop() {
    cancelAnimationFrame(frame);
    playing = false;
    if (run) buttons();
  }
  function seek(time, r) {
    tracing = null;
    el("speed").disabled = false;
    t = Math.round(Math.max(0, Math.min(time, run.end)));
    selected = r ?? run.done[fleetIndex(run.done, t) - 1] ?? null;
    paint();
  }
  function pick(r) {
    stop();
    focus = 0;
    seek(r.end, r);
    el("row").value = r.id;
  }
  function jump(i) {
    stop();
    focus = 0;
    if (i === 0) seek(600000);
    else if (i === 2) seek(faultEnd() + 130000);
    else seek(name === "freeze" ? 890000 : 855000, run.example);
  }
  function advance(now) {
    if (!playing) return;
    if (document.hidden) {
      stop();
      return;
    }
    const dt = now - last;
    if (dt >= (reduce.matches ? 140 : 40)) {
      if (tracing) {
        t = Math.min(finish, t + Math.round(Math.min(200, dt) * 10));
        last = now;
        if (t === finish) {
          const row = tracing;
          stop();
          focus = row.replica;
          seek(finish, row);
        } else {
          paint();
          frame = requestAnimationFrame(advance);
        }
        return;
      }
      const rate = slow
        ? 0.25
        : t >= 785000 && t < 925000
          ? 0.55
          : name === "slow" || name === "freeze"
            ? 1.45
            : 1;
      const time = Math.min(finish, t + Math.max(0, Math.min(dt, 200)) * 100 * rate);
      last = now;
      if (time >= finish) stop();
      // Hold a retry or failure in the inspector long enough to read it.
      const row = run.example;
      seek(time, time >= row.end && time < row.end + 135000 ? row : null);
    }
    if (playing) frame = requestAnimationFrame(advance);
  }
  function play(start, end) {
    stop();
    finish = end;
    playing = true;
    last = performance.now();
    focus = 0;
    seek(start);
    frame = requestAnimationFrame(advance);
  }
  function scenario(id) {
    const keep = document.activeElement;
    const input = document.getElementById("incident");
    input.value = id;
    forced = true;
    input.dispatchEvent(new Event("change", { bubbles: true }));
    keep?.focus({ preventScroll: true });
  }
  function attach(s, draw) {
    state = s;
    const target = s.run === "all" ? 0 : Number(s.run.slice(-1)) - 1;
    const changed = name !== s.incident || target !== trial || forced;
    if (changed) {
      stop();
      forced = false;
      focus = 0;
      name = s.incident;
      trial = target;
      meta = FLEET_RUNS[name];
      const key = name + trial;
      if (!cache.has(key)) cache.set(key, decodeFleet(meta.trials[trial]));
      run = cache.get(key);
      el("time").max = run.end;
      el("row").max = run.rows.length;
      el("trial").title = "Replay of run " + (trial + 1);
      set("issue", name === "kill-single" ? "First failure" : "First retry");
      set(
        "other",
        name === "slow"
          ? "Compare crash →"
          : name === "kill-single"
            ? "Try 3 copies →"
            : "Compare slow →",
      );
      document.querySelector(".head h1").textContent = {
        slow: "What if one replica slows down?",
        kill: "What if one replica crashes?",
        freeze: "What if one replica freezes?",
        "kill-single": "What if the only replica crashes?",
      }[name];
      list("[data-fault]").forEach((b) => press(b, b.dataset.fault === name));
      list("[data-trial]").forEach((b) => press(b, Number(b.dataset.trial) === trial));
    }
    el("limit").value = s.limit;
    set("cut", s.limit + " ms");
    graph();
    if (changed) jump(1);
    else if (prevLimit !== s.limit) paint();
    prevLimit = s.limit;
    list("[data-trial]").forEach(
      (b) =>
        (b.onclick = () => {
          state.run = "run " + (Number(b.dataset.trial) + 1);
          forced = true;
          draw();
        }),
    );
  }
  list("[data-stage]").forEach((b) => (b.onclick = () => jump(Number(b.dataset.stage))));
  list("[data-fault]").forEach((b) => (b.onclick = () => scenario(b.dataset.fault)));
  el("clear").onclick = () => inspect(0);
  el("other").onclick = () => scenario(name === "slow" || name === "kill-single" ? "kill" : "slow");
  el("play").onclick = () => play(675000, faultEnd() + 177000);
  function follow(resume) {
    if (!selected) return;
    stop();
    tracing = selected;
    finish = selected.end;
    if (!resume) t = selected.start;
    focus = 0;
    playing = true;
    last = performance.now();
    el("speed").disabled = true;
    paint();
    frame = requestAnimationFrame(advance);
  }
  el("follow").onclick = () => follow(false);
  el("toggle").onclick = () => {
    if (playing) {
      stop();
      paint();
    } else if (tracing) follow(true);
    else play(t === run.end ? 0 : t, run.end);
  };
  el("speed").onclick = () => {
    slow = !slow;
    press(el("speed"), slow);
  };
  el("time").onpointerdown = stop;
  el("time").oninput = (e) => {
    stop();
    seek(e.target.valueAsNumber);
  };
  el("time").onkeydown = (e) => {
    if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
      e.preventDefault();
      stop();
      seek(t + (e.key === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 100000 : 10000));
    }
  };
  el("limit").oninput = (e) => {
    const main = document.getElementById("limit");
    main.value = e.target.value;
    main.dispatchEvent(new Event("input"));
  };
  el("prev").onclick = () => pick(run.rows[selected.id - 2]);
  el("next").onclick = () => pick(run.rows[selected?.id || 0]);
  el("row").onfocus = stop;
  el("row").onchange = (e) => {
    const i = e.target.valueAsNumber;
    pick(
      run.rows[
        Math.min(run.rows.length, Math.max(1, Number.isInteger(i) ? i : selected?.id || 1)) - 1
      ],
    );
  };
  el("row").onkeydown = (e) => {
    if (e.key === "Enter") e.target.blur();
  };
  el("issue").onclick = () => pick(run.example);
  el("peak").onclick = () => pick(run.peak);
  function view(v) {
    flat = v;
    network.view(flat);
    press(el("top"), flat);
    set("top", flat ? "3D view" : "Top view");
    set("hint", flat ? "Select a replica · Keys 1–3" : "Drag to rotate · Select a replica");
  }
  el("top").onclick = () => view(!flat);
  el("reset").onclick = () => view(false);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stop();
  });
  document.addEventListener(
    "click",
    (e) => {
      if (!e.target.closest(".rw")) stop();
      if (e.target.closest("#reset")) {
        forced = true;
        slow = false;
        press(el("speed"), false);
        view(false);
      }
    },
    true,
  );
  new IntersectionObserver(([v]) => {
    if (!v.isIntersecting && playing) stop();
  }).observe(root);
  new ResizeObserver(graph).observe(chart);
  return {
    attach,
    snapshot() {
      const r = selected;
      return {
        incident: name,
        trial: trial + 1,
        time_s: t / 100000,
        replicas_in_use: pool(),
        replies_last_500_ms: counts(),
        wait_elapsed_ms: tracing ? (t - tracing.start) / 100 : null,
        deadline_ms: state.limit,
        trial_totals: summary,
        request: r
          ? {
              id: r.id,
              planned_s: r.start / 100000,
              completed_s: r.end / 100000,
              latency_ms: r.duration / 100,
              attempts: r.attempts,
              answered_by: r.replica || null,
              status: r.replica ? 200 : 503,
              on_time: !!r.replica && r.duration <= state.limit * 100,
            }
          : null,
      };
    },
  };
})();
