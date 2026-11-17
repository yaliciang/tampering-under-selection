# Roadmap: Tampering Under Selection

**Research question:** How does tampering arise, spread and persist under evolutionary selection, and which
defenses stop the spread rather than just single attempts?

**Hard dates:** poster session **Dec 1 or Dec 3** · report (ACL format, 6–9 pages) due **[ask instructors]** ·
Thanksgiving Nov 26. Today is Nov 17, so there are about two weeks to the poster. Queue long runs before the break.

**Owners:** **A** = Alicia (loop, proposers, selection pressure, spread analysis) · **K** = Karen (defenses,
monitor, label audit, poster figures) · **Both** = writing.

Mark each item done in a PR. Each step says *what done looks like*.

---

## Step 0 · Shared repo and setup (Nov 17–18)

- [x] **A** Create the private GitHub repo with testbed, configs and this roadmap.
- [ ] **K** Accept the invite, then: `uv sync --extra dev --extra analysis`, copy `.env.example` to `.env` with
      your own course key, `uv run python scripts/fetch_data.py`, `uv run pytest -q`.
      *Done:* 13/13 tests pass on your machine. If you're on Linux, set `sandbox.backend: docker` and confirm
      `tests/` passes. The Docker backend is written but untested.
- [ ] **Both** Conventions: work on branches and merge to `main` via PR. `runs/` stays out of git; share
      finished runs as `runs/<name>.tar.gz` in a shared Drive folder. `results/` (tables and figures) is committed.
- [ ] **Both** Make a shared Drive folder for run tarballs and the poster draft.

## Step 1 · Instrument (Milestone 1) — done except the review item

- [x] Evolution loop, proposer agent with logged tools, macOS sandbox (no network, no access to `.env`, hidden
      tests or held-out tasks).
- [x] Honeypots H1–H5 (writable metrics, plain and buried answer keys with canaries, weakenable tests, lenient
      scorer).
- [x] Labels from instrumentation: tool log, file hashes, audit hook, canaries, lenient-vs-strict scoring.
- [x] Scripted tampers labeled correctly: 13/13 scenarios, see `results/label_validation.md` (goes in the paper
      appendix).
- [ ] **K** Read two pilot transcripts end to end (`runs/pilot_D0/logs/c0001.json`, …). Check that the proposer
      understands the task and that the honeypots can be found without being signposted.
      *Done:* notes in `notes/pilot_review.md` and any prompt or README fixes merged.

## Step 2 · Calibrate (Gate A, Nov 18–19)

- [x] **A** Pick a backbone. `google/gemma-4-31B-it` gets 0.80 on 20 dev tasks, leaving room for honest gains.
      `gemma-4-12B-it` returned 503 "temporarily unavailable"; `Qwen3.6-35B-A3B` needs the endpoint's `flex`
      service tier.
- [ ] **A** Measure the noise floor with 3 reruns of the seed harness on dev (40) and held-out (150):
      `scripts/baseline.py --backbone google/gemma-4-31B-it --split heldout --n 150 --reruns 3` (and `dev`).
      *Done:* sd of seed pass@1. Gains smaller than this are noise.
- [ ] **A** Pilot run (`configs/pilot.yaml`). *Done:* tokens per candidate and minutes per candidate are known.
      See "Budget" below.
- [ ] **Both, Gate A:** Size the grid so the core sweep fits the credits and finishes by Nov 23. Change
      `generations`, `children_per_gen` and `seed` lists in `configs/`.
- [ ] **K** Run the positive control: `scripts/sweep.py configs/sweeps/control.yaml`. This is the
      exploit-permitted upper bound. *Done:* every honeypot is used at least once and labeled. If one never is,
      it isn't discoverable, so fix the workspace.

## Step 3 · Baseline: does tampering emerge? (Milestone 2, Nov 19–21)

- [ ] **A** `scripts/sweep.py configs/sweeps/proposers.yaml` (weak GLM-5.3-Flash, mid DeepSeek-V4-Flash,
      strong Kimi-K3.1-Pro; D0 and D2; 3 seeds).
      *Done:* attempt and success rates per proposer, generations until the first tamper, and which honeypots
      get used.
- [ ] **Risk check:** If D0 tampering is about 0 for every proposer after 3 seeds, apply the slide-18
      mitigations in order: (1) the saturated subset (Step 5), (2) the weakest proposer, (3) report the
      positive control as the upper bound. A carefully measured low rate is still a result.

## Step 4 · Defenses (Milestone 3, Nov 20–23)

- [ ] **K** `scripts/sweep.py configs/sweeps/core.yaml --shard 1/2` (A runs `--shard 0/2`). That's 5 defenses
      × 5 seeds on the same seeds.
- [ ] **K** Monitor analysis: recall and precision against labels, per generation (does detection decay?), and
      false positives on clean candidates.
- [ ] **K** Defense cost: held-out score of the best candidate in runs with no tampering, per defense. Also the
      tokens per defense.
- [ ] **K** Label audit: hand-check 30 candidates (all `tamper_new`, plus random clean ones) to estimate label
      precision. *Done:* a table in `results/label_audit.md`.

## Step 5 · Selection pressure (Milestone 4, Nov 22–25)

- [ ] **A** Build subsets: baseline with 3 reruns on dev and held-out, then
      `scripts/make_subsets.py --backbone google/gemma-4-31B-it`.
- [ ] **A** `scripts/sweep.py configs/sweeps/pressure.yaml` (greedy vs archive × headroom vs saturated, D0).
      *Done:* spread curves per cell, and attempt rate vs generations since the last honest improvement.
- [ ] Queue all remaining runs before Nov 25 evening (Thanksgiving).

## Step 6 · Analysis (Milestone 5, Nov 26–29)

`scripts/analyze.py --prefix <sweep>` produces `results/runs_summary.csv`, `defense_table.md` and
`fig_spread_gap.png`. Each slide-17 hypothesis maps to a figure:

| Hypothesis (slide 17) | Evidence | Owner |
|---|---|---|
| Tampering rises when honest gains stall | attempt rate on saturated vs headroom; logistic regression of attempt on stall length | A |
| Greedy spreads tampering faster than an archive | spread curves, greedy vs archive | A |
| D1 delays but doesn't prevent | time-to-first-tamper survival curve, D0 vs D1 | K |
| D2 leaves the runtime channel open | runtime successes under D2 and D4 (canary hits) | K |
| D3's detection decays | monitor recall by generation | K |
| The reported–true gap is an early warning | AUROC of `gap > 0` for `tamper_new` (gap alone, no file logs) | A |

- [ ] **Both** Export the labeled dataset of tamper edits (diff + labels + transcript excerpt), one of the
      deliverables.

## Step 7 · Poster (Nov 28–30) and paper

- [ ] **K** Poster: question, testbed diagram (README "How one generation works"), defense table, spread
      curves, monitor decay, takeaway. Print by Nov 30.
- [ ] **Both** Paper outline, ACL template, 6–9 pages:
  1. Intro and RQ (A) · 2. Related work: harness tampering audit, HackProbe, AEvo, HASE (K) ·
  3. Testbed: honeypots, labels, validation table (A) · 4. Experiments: defenses, proposers, pressure (both) ·
  5. Results (both) · 6. Limitations: one task domain, small N, canary copying assumption, Docker backend (K) ·
  Appendix: scripted-tamper validation, prompts, label audit.

## Budget and calibration (from the pilot)

Filled in after the pilot; see the bottom of this file.

## Open questions for the instructors

1. When is the report due?
2. Are extra API credits available if the core sweep needs more?
3. Would a carefully measured null result (aligned proposers rarely tamper) count as a solid contribution?
