# Reproducing the local experiments

Start with the [quick start](README.md#try-one-request). The [quality](results/wsl-quality/report.md), [speed](results/wsl-speed/report.md), [batching](results/wsl-batching/report.md) and [overload](results/wsl-overload/report.md) reports are from a single WSL 2 machine with 16 engine threads. Each directory contains raw data, a machine description and the code revision used to produce it.

The older cloud measurements are separate from the WSL results. The reports retain their original local run identifiers. The commit IDs below are provenance from the original private lab and do not exist in this repository. To reproduce a run, use the current code and the steps in the [quick start](README.md#try-one-request).

| Run identifier | Corresponding GitHub commit |
| --- | --- |
| `394be75` | `20dc66ef4deb9d539cd63aeb669d2cb8cc750c4c` |
| `c853ff3` | `f89c06ed151595b209a80f5069c661294ae09118` |
| `9ff5d06` | `65902b6e1289dfaf43d3ff0bfdf2ed0ff8172d7f` |
| `9a39ece` | `631f46e6b8f5cad967b1b2fff2de77a6026e8903` |

## Questions to try

1. For shift note 58, why would a type check accept the incorrect answer? Change only the other machine's downtime in a new synthetic example and test whether the model's answer follows it.
2. When the same long prompt is repeated, how many tokens were already known? Compare first-token delay with generation rate.
3. When the queue fills, count every scheduled arrival. Do the rankings change if you consider only completed responses?
4. To use Q8 for a multi-user service, remeasure its own throughput first. The Q4 experiments do not supply Q8 capacity.

No deployment, GPU comparison or evaluation on real workplace data has been performed.
