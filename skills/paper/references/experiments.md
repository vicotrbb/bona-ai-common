# Experiments

## Stop and ask first

Record the answer in `[ethics]` before any work. The agent may gather facts but may not decide that a
study is exempt.

- Contact with, observation of or experiments on people: surveys, crowdwork, A/B tests, rating studies.
- Data about identifiable people, scraped public posts included, or links that could identify them.
- Missing, conflicting or restrictive licences and terms of service.
- Offensive security on systems you do not own, a new vulnerability, biological or chemical design, weapons.
- Spending beyond the cap, publishing, or contacting anyone.
- Data the plan needs is unavailable. The outcome is `blocked`. Never make a stand-in.

## The plan

- **Problem first, model second.** Fix question, metric, data and baselines before training anything. Fix the
  method and its settings before opening the test set.
- **Baselines:** the strongest current one and a simple one, with the same tuning budget as yours. A number
  copied from another paper is marked as copied, because its tuning is unknown.
- **Benchmarks:** the whole suite, or a reason for each part left out. Show where the method should not make
  things worse as well as where it should help.
- **How many runs:** from a power calculation. There is no standard number of seeds. One worked reference point is 29
  paired runs, to detect that A beats B 75% of the time with 5% false negatives
  ([Bouthillier et al.](https://arxiv.org/pdf/2103.03098)). With three to five runs, show every point and an
  interval, and do not claim to be better.
- **What varies:** data splits usually matter more than initial weights. Vary both.
- **The family:** `comparisons` lists every comparison the correction covers. Anything else is exploratory.
- **The scorer** lives apart from the method, and takes its timing from a parent process when speed is measured.

## Which analysis

| Situation | Use |
|---|---|
| Two systems, paired runs | Bootstrap interval on the paired difference |
| Two ML pipelines | Share of runs where A beats B, with an interval. Ask for both above chance and above a useful size, such as 0.75 |
| Two methods, many datasets | Wilcoxon signed-rank |
| Several methods, many datasets | Friedman, then post-hoc tests |
| Three to five datasets | Per-dataset comparison with correction. The two tests above have too little power |
| LLM evaluation | Paired differences per question, standard errors clustered by question group |
| JIT or garbage-collected runtime | Intervals over separate processes, startup apart from steady state. Never best of N |
| Several comparisons | Holm over the planned family |

Compute all of it with a statistics library inside an `analysis` run. Say what each error bar is (SD, standard
error or interval) and what varied. Give absolute values as well as ratios. If ratios need one summary number,
use the geometric mean and say so.

## Leakage to rule out

Preprocessing or feature selection fitted on test data, duplicates or near-duplicates across the split, the same
person or unit on both sides, random splits of data with time or place in it, and features that stand in for the answer.
For LLM benchmarks, compare the benchmark's release date with the model's training cutoff. For simulations, give a
validation table, use different inputs for calibration and evaluation, and vary the assumptions that drive the headline.

## Which check catches what

`paper.py` refuses a confirmatory run without a signed plan and clean commit, and any run beyond the planned
count. It marks a run `tampered` if the plan, scorer or data changed while it ran. It does **not** sandbox the command: it sets
a time limit, and nothing for disk, network or money. Use a container for code you do not trust.

Artifact rules differ by venue. A Zenodo or Software Heritage deposit satisfies the ones that refuse GitHub. Include a
licence, exact dependencies, and one script per table or figure.
