const { chromium } = require("playwright"),
  assert = require("node:assert/strict"),
  fs = require("node:fs"),
  path = require("node:path"),
  { pathToFileURL } = require("node:url");
(async () => {
  const b = await chromium.launch({ headless: true, channel: process.env.PW_CHANNEL ?? "msedge" });
  try {
    const p = await b.newPage({ viewport: { width: 1370, height: 895 } }),
      errors = [];
    p.setDefaultTimeout(3900);
    p.on("pageerror", (e) => {
      console.log(e.message);
      errors.push(e.message);
    });
    const i = 5,
      base = __dirname,
      click = (s) => p.locator(s).first().click();
    const choose = (id, val) => p.selectOption("#" + id, val);
    const val = async (id, value) =>
      p.locator("#" + id).evaluate((el, v) => {
        el.value = v;
        el.dispatchEvent(new Event("input", { bubbles: true }));
      }, value);
    const exportData = async () => {
      const [file] = await Promise.all([p.waitForEvent("download"), click("#save")]);
      return JSON.parse(fs.readFileSync(await file.path(), "utf8")).result;
    };
    const has = async (t) => assert((await p.innerText("body")).includes(t), "missing " + t);
    await p.goto(pathToFileURL(path.join(base, "index.html")).href);
    await p.waitForSelector("#out .stats");
    for (const w of [320, 375, 430, 768, 821, 960, 1200, 1440]) {
      await p.setViewportSize({ width: w, height: 883 });
      const extra = await p.evaluate(() =>
        Math.max(
          document.documentElement.scrollWidth - innerWidth,
          ...Array.from(
            document.querySelectorAll("button,.card,.entry,.panel,.line,.head,.bar"),
          ).map((el) => el.scrollWidth - el.clientWidth),
        ),
      );
      assert(extra <= 1, "overflow at width " + w);
    }
    {
      const a = (await exportData()).checks;
      assert.deepEqual(
        a.map((r) => r.timely),
        [267, 61],
      );
      await click("#check");
      await has("Needs review");
      await click("#reveal");
      await has("Matches the reference");
      await click('[data-value="normal again"]');
      await has("54");
      assert.equal(await p.inputValue("#minutes"), "30");
      await val("deadline", 2);
      await click('[data-value="2"]');
      await click("#check");
      await has("Matches the reference");
    }
    await click("#guide");
    await p.keyboard.press("Escape");
    await click("#reset");
    assert.deepEqual(errors, []);
    console.log("PASSED");
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
