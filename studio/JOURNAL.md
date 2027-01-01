# Replica watch

December 26, 2026. Engineering journal for [measuring a slow inference service](index.html).

A dashboard that counts HTTP errors can miss a service problem. A caller who needs a prediction within 250 milliseconds may receive a successful response too late to use it.

## Try the controls

Open the local `studio/index.html` in a browser. In Slow replica, pick R1 and replay the wait for request 726. Compare the crash retry in trial 01. Both requests succeeded, but only one met the 250 ms deadline. Try Crash with one copy to see what happens without a backup. **Reset** restores the original settings. **Export JSON** saves the inputs and measured results for the current selection. The browser runs offline.

## Evidence from the experiment

Across three trials with a slow replica, all 8,079 requests succeeded but 145 missed the 250 ms deadline. The on-time rate was 98.2%, below the 99% target. With a crashed replica, all 8,079 requests completed on time.

The slow scenario retried 136 requests. The crash scenario retried three. These figures make the cost of additional work visible alongside the time callers waited.

The three-replica drills offered 90 requests per second. The single-replica drill offered 30. A controlled follow-up would hold traffic constant and test retry policies across independent hosts.

## Reproduce the view

The baseline is `e648d53`. The sources are the [slow service](../results/slow/report.md), [crash](../results/kill/report.md), [freeze](../results/freeze/report.md) and [single replica](../results/kill-single/report.md). The builder rounds successful latencies up to integer milliseconds before counting them. This keeps comparisons exact at whole-millisecond deadlines. Unsuccessful requests always count as misses.

From `studio` in the project repository run `python3 build.py` and `python3 build_replay.py`. Verify `git diff -- data.js recordings.js` stays empty. The script only reads this repository’s existing results. No model training or deployment occurs. With Node, Playwright and Edge available, run `node check.cjs` and `node replica.cjs` to check the dashboard, playback, deadlines, exports and responsiveness.

## Interactive demonstration

Move the deadline across the three trial distributions. Each ridge uses 5 ms groups with square root height. The response distributions exclude errors. The replay shows the time to an error separately. The miss count includes them. Selecting a trial changes the calculation and the export.

## Replay the incident

[Follow the demo](WALKTHROUGH.md). The distributions summarize outcomes but hide the order of events. The replay uses the original planned starts, elapsed times, HTTP results, attempt counts, final responders and sampled router pool. One row takes five bytes before base64 encoding. Arrival times are stored as differences in planned start time and a duration. The viewer sorts a separate completion index so request numbers stay in planned order.

At 8.55 s of the first slow trial, the router still lists three copies, but R1 has only one successful reply in the preceding half second. Across the eight seconds before and during the fault its rate falls from 43.4 to 0.4 replies per second. In the crash trial R1 is out of the pool at 8.55 s. The remaining two copies still produce timely answers. Select the slow retry and compare 320.13 ms with the crash retry at 23.00 ms. Only the final responder is known. Traffic lights are illustrative.

The renderer caches static geometry and redraws moving traffic only during playback or interaction. Leaving the replay or hiding the tab pauses playback. The data comes from previously recorded experiments. No device power or production impact was measured.
