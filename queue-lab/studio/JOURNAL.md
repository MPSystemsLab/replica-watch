# Queue lab

December 26, 2026. Engineering journal for [serving a local language model](index.html).

A local assistant has two separate jobs. It must answer while the caller is still waiting and extract the right facts. This project tests both on fictional shift notes and controlled traffic.

## Try the controls

Open the local `studio/index.html` in a browser. Switch between Overload and Recovery. In note 58, select Check draft, replace 180 with 30 and check again. Compare note 2. The portable demo uses captured model output and known synthetic answers. **Reset** restores the original settings. **Export JSON** saves the inputs and measured results for the current selection. The browser runs offline.

## Evidence from the experiment

At a ten-second limit, the short queue delivered 267 timely answers from 540 arrivals. The unlimited queue delivered 61. The short queue refused 273 requests. With unlimited waiting, 227 callers gave up.

The serving test used a 1.5B Q4 model. It got all four fields right on 53 of 100 notes in a separate quality test. For note 58, the model assigned a previous machine’s three-hour outage to a press that stopped for 30 minutes.

A valid JSON response can contain the wrong facts. Keep a human reviewer in the workflow and test representative, authorized data before considering production use.

## Reproduce the view

The baseline is `f80f587`. The sources are the [queue experiment](../results/wsl-overload/report.md) and [extraction quality](../results/wsl-quality/report.md). The builder joins two recorded replies with the synthetic facts from seed 11. The queue view counts finished streams separately from refusals and abandoned requests. A change to the traffic controls preserves the reviewed duration.

From this folder run `python3 build.py` and verify `git diff -- data.js` stays empty. The script only reads this repository’s existing results. No model training or deployment occurs. With Node, Playwright and Edge available, run `node check.cjs` to verify the browser controls and data exports at narrow and desktop widths.
