# Replica Watch demo

[Open the local replay](index.html). Start with **Slow replica**, trial **01** and a **250 ms** deadline. A replica is a copy of the prediction service. The Java router shares requests among the available Python copies. This replay uses recordings from a local test with simulated pump readings.

## 1. Watch the service slow down

Select **Watch incident**. Just before 8 seconds, three copies answer. The drill adds 200 milliseconds to each prediction on replica 1 for eight seconds. R1 turns orange. Its health checks still pass. The router sees it as available, but it now does very little work.

Select **R1** in the model. Its rate drops from 43.4 replies per second before the fault to 0.4 during it. Select R2 and R3 to see how the other copies pick up work. The numbers beside each stack count successful replies completed in the last half second. The comparison underneath the explanation uses averages over the two periods.

Choose **First retry**, then **Replay wait**. Request 726 has two attempts and gets a prediction from R2 after 320.13 ms. Watch the bar pass the deadline. The response carries HTTP 200, a success, but the caller waited 70.13 ms too long.

## 2. Compare the crash

Select **Compare crash**. Watch the route to R1 break. At 8.04 seconds in trial 1 the monitor first sees two copies in use. It sees three again at 8.97 seconds. Those are sampled observations. The exact moment the router changed its list is unknown.

Choose **First retry**. Request 722 has two attempts and R2 answers in 23.00 ms. It finishes before the monitor’s first sample showing two copies. A connection error can trigger a retry quickly. A slow request can keep waiting until the router’s 300 ms timeout, which already exceeds the caller’s 250 ms deadline. The request log records who ultimately replied and how many attempts occurred. It does not identify the first destination or time each attempt individually.

**Try Frozen replica.** The process hangs and connections stay open. In trial 1, the monitor first observes two replicas at 8.70 seconds. Request 722 finishes in 321.72 ms. The freeze and crash examples come from different recordings.

## 3. Take away the backup

Select **Crash with one copy**. The router has no other copy available when R1 goes down. Trial 1 has 29 errors. **First failure** shows request 245. HTTP 503 arrives in 17.01 ms, but the caller gets no prediction. Drag **Deadline** to 500 ms. The errors still count as misses.

Switch back to the slow scenario. At 500 ms the same 320.13 ms answer is now on time. Its response time has not changed. Changing the deadline is a way to test a different business requirement.

## 4. Explain the impact to a customer

“Did the caller get a usable prediction in time?” The goal in this lab was at least 99% within 250 ms. The top replay follows one trial. In the analysis below, choose **All** to see the combined results. Use **Export JSON** to save both the replay and the analysis settings.

| Three trials at 250 ms | Requests | Retried | Late replies | Failed requests |
|---|---:|---:|---:|---:|
| Slow replica | 8,079 | 136 | 145 | 0 |
| Crash | 8,079 | 3 | 0 | 0 |
| Frozen replica | 8,079 | 13 | 13 | 0 |
| Crash with one copy | 2,687 | 0 | 0 | 87 |

A retried request can be on time or late. Count a miss once, as either late or failed. The slow run allowed at most 80 misses and recorded 145. A team looking only at error counts would have missed the problem. A useful follow-up is to test whether avoiding unusually slow replicas improves on-time replies without overloading the others.

The three-copy drills offered 90 requests per second, and the one-copy drill offered 30. The runs shared a single host and used different revisions across some scenarios. These numbers describe the recorded trials. They cannot predict production availability.

## How to inspect the evidence

- Drag the model or use its arrow keys. Press 1, 2 or 3 to inspect a copy. Switch to **Top view** to separate the routes.
- Drag the response chart or use its left and right arrow keys. The vertical line shows replay time. The dashed line shows the deadline. Red marks at the bottom indicate failures. The moving lights illustrate traffic.
- Requests are numbered by planned start within a trial. Results appear on the chart at the planned start plus measured duration. Several requests can finish out of order. The first retry or failure stays visible briefly during playback. **Replay wait** follows the selected request at one tenth speed.
- In the distributed inference repository, `src/fleet/drill.py` schedules the fault, `cluster.py` targets R1, and `loadgen.py` records results. Each `results/<scenario>/` directory contains `requests.csv` and `drill.json`. The first timestamp is the planned start and the latency includes any delay leaving the load generator.
- In `studio`, `build_replay.py` checks the records against the original dashboard, `replay.js` looks up results at the playhead and `network.js` draws the 3D scene. The JSON export keeps the selected trial and request in `replay` and the overall comparison in `result`.
