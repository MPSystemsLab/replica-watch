// Run with Playwright and Edge in studio or the portfolio, or set SITE to the extracted site.
const { chromium } = require("playwright");
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const dir = process.env.SITE || __dirname;
const site = fs.existsSync(path.join(dir, "p4"));
const url = process.argv.includes("--local")
  ? "http://127.0.0.1:8780/p4/index.html?portfolio"
  : pathToFileURL(path.join(dir, site ? "p4" : "", "index.html")).href + (site ? "?portfolio" : "");
(async () => {
  const b = await chromium.launch({ channel: process.env.PW_CHANNEL ?? "msedge", headless: true });
  try {
    const p = await b.newPage({ viewport: { width: 1380, height: 998 } });
    p.setDefaultTimeout(5100);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    const snapshot = () => p.evaluate(() => ReplicaWatch.snapshot());
    const click = (s) => p.locator(s).click();
    const text = (id) => p.innerText("#rw-" + id);
    const change = (id, value) =>
      p.locator("#" + id).evaluate((e, n) => {
        e.value = n;
        e.dispatchEvent(new Event("input", { bubbles: true }));
      }, value);
    const fault = (s) => click('[data-fault="' + s + '"]');
    const view = async () => p.locator("#rw-network").evaluate((c) => c.toDataURL());
    await p.goto(url);
    await p.waitForSelector("#rw-title");
    const all = await p.evaluate(() => {
      let n = 0;
      for (const [id, m] of Object.entries(FLEET_RUNS))
        m.trials.forEach((tape, k) => {
          const trace = decodeFleet(tape),
            stats = DATA[id][k],
            bins = {};
          for (const r of trace.rows) {
            n++;
            if (r.replica > m.size || r.attempts > 2 || r.end < r.start)
              throw Error("Invalid row " + id);
            if (r.replica) {
              const t = Math.ceil(r.duration / 100);
              bins[t] = (bins[t] || 0) + 1;
            }
          }
          if (
            JSON.stringify(bins) !== JSON.stringify(stats.histogram) ||
            stats.sent !== trace.rows.length ||
            trace.rows.filter((r) => r.attempts > 1).length !== stats.retried
          )
            throw Error("Trial mismatch " + id + " " + k);
        });
      return n;
    });
    assert.equal(all, 26924);
    for (const [id, amounts, size] of [
      ["slow", [49, 48, 48], 3],
      ["kill", [0, 0, 0], 2],
      ["freeze", [5, 4, 4], 2],
      ["kill-single", [29, 22, 36], 0],
    ]) {
      await fault(id);
      for (const [trial, n] of amounts.entries()) {
        await click('[data-trial="' + trial + '"]');
        const s = await snapshot();
        assert.equal(s.trial, trial + 1);
        assert.equal(s.incident, id);
        assert.equal(s.replicas_in_use, size);
        assert.equal(s.trial_totals.failed + s.trial_totals.late, n);
        if (!size) assert.equal(s.request.status, 503);
        else assert.equal(s.request.attempts, 2);
        if (id !== "slow") assert.equal(s.replies_last_500_ms[0], 0);
        await click('[data-stage="0"]');
        assert.match(await text("chapter"), /BEFORE/i);
        await click('[data-stage="2"]');
        assert.match(await text("chapter"), /RECOVERY/i);
        assert.equal((await snapshot()).replicas_in_use, id === "kill-single" ? 1 : 3);
      }
    }
    await click("#reset");
    assert.equal((await snapshot()).request.id, 726);
    assert.equal((await snapshot()).request.latency_ms, 320.13);
    await click("#rw-follow");
    await p.waitForFunction(() => ReplicaWatch.snapshot().wait_elapsed_ms > 15);
    await click("#rw-toggle");
    const paused = await snapshot();
    await p.waitForTimeout(190);
    assert.deepEqual(await snapshot(), paused);
    await click("#rw-toggle");
    await p.waitForFunction(
      () => document.getElementById("rw-result").textContent === "Deadline passed",
    );
    await p.waitForFunction(() => ReplicaWatch.snapshot().wait_elapsed_ms === null);
    assert.equal(await text("result"), "70.13 ms late");
    assert.equal((await snapshot()).request.answered_by, 2);
    await change("rw-limit", 500);
    assert.equal(await text("result"), "On time");
    assert.equal(await p.inputValue("#limit"), "500");
    assert.equal((await snapshot()).request.latency_ms, 320.13);
    await change("limit", 250);
    assert.equal((await snapshot()).trial_totals.late, 49);
    await click("#rw-other");
    assert.equal((await snapshot()).request.id, 722);
    assert.equal((await snapshot()).request.latency_ms, 23);
    assert.equal(await text("result"), "On time");
    await click("#rw-issue");
    assert.equal((await snapshot()).time_s, 8.023);
    await change("rw-time", 804000);
    assert.equal((await snapshot()).replicas_in_use, 2);
    await change("rw-time", 897000);
    assert.equal((await snapshot()).replicas_in_use, 3);
    await p.locator("#rw-time").press("ArrowRight");
    assert.equal((await snapshot()).time_s, 9.07);
    await p.fill("#rw-row", "722");
    await p.locator("#rw-row").press("Enter");
    await click("#rw-next");
    assert.equal((await snapshot()).request.id, 723);
    await click("#rw-prev");
    assert.equal((await snapshot()).request.id, 722);
    const [download] = await Promise.all([p.waitForEvent("download"), click("#save")]);
    const out = JSON.parse(fs.readFileSync(await download.path(), "utf8"));
    assert.deepEqual(out.replay, await snapshot());
    assert.equal(out.settings.incident, "kill");
    await fault("kill-single");
    await change("rw-limit", 500);
    assert.equal((await snapshot()).request.on_time, false);
    assert.equal((await snapshot()).trial_totals.failed, 29);
    await click("#rw-peak");
    assert.equal((await snapshot()).request.latency_ms, 63.47);
    await click("#reset");
    const first = await view();
    await p.locator("#rw-network").press("ArrowRight");
    assert.ok(first !== (await view()));
    await click("#rw-top");
    assert.ok(first !== (await view()));
    await click("#rw-reset");
    await p.locator("#rw-network").press("1");
    assert.match(await text("detail"), /R1 replies/);
    await click("#rw-clear");
    const box = await p.locator("#rw-network").boundingBox();
    await p.mouse.click(box.x + box.width * 0.61, box.y + box.height * 0.21);
    assert.ok(await p.isVisible("#rw-focus"));
    await click("#rw-clear");
    await p.mouse.move(box.x + box.width * 0.23, box.y + 100);
    await p.mouse.down();
    await p.mouse.move(box.x + box.width * 0.49, box.y + 50, { steps: 6 });
    await p.mouse.up();
    assert.ok(first !== (await view()));
    await click("#rw-reset");
    await fault("kill");
    await click("#rw-play");
    await p.waitForFunction(() => ReplicaWatch.snapshot().replicas_in_use === 2);
    await p.waitForFunction(() => ReplicaWatch.snapshot().replicas_in_use === 3);
    await p.waitForFunction(
      () => document.getElementById("rw-toggle").getAttribute("aria-pressed") === "false",
    );
    await p.emulateMedia({ reducedMotion: "reduce" });
    await fault("slow");
    assert.equal(await p.getAttribute("#rw-toggle", "aria-pressed"), "false");
    await click("#rw-speed");
    await click("#rw-play");
    await p.waitForFunction(() => ReplicaWatch.snapshot().time_s > 6.76);
    await p.setViewportSize({ width: 970, height: 480 });
    await p.locator("footer").scrollIntoViewIfNeeded();
    await p.waitForFunction(
      () => document.getElementById("rw-toggle").getAttribute("aria-pressed") === "false",
    );
    await click("#reset");
    for (const width of [320, 360, 390, 430, 745, 768, 821, 875, 900, 960, 1080, 1380]) {
      await p.setViewportSize({ width, height: 900 });
      for (const id of ["slow", "kill-single"]) {
        await fault(id);
        const bad = await p.evaluate(() =>
          [
            document.documentElement,
            ...document.querySelectorAll(".rw,button,.line,.entry,.card,.head"),
          ]
            .filter((e) => e.clientWidth && e.scrollWidth > e.clientWidth + 1)
            .map((e) => e.outerHTML.slice(0, 64)),
        );
        assert.deepEqual(bad, [], width + "px " + id + " overflow " + bad);
      }
    }
    assert.deepEqual(errors, []);
    console.log(
      "Replica Watch passed all 26,924 results, 12 trials, 12 widths, timing, retries, failures, rotation, pause, recovery, export and deadlines.",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
