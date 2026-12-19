# UI-to-Code Visual-Parity Agent

Give it a UI screenshot. It writes HTML/CSS, renders it in headless Chromium, compares the render with the
screenshot (SSIM + a Vision-LLM judge), and keeps refining until the judge confirms visual parity, or it
stops on a plateau, an attempt limit, or a cost cap. Built on Claude (Anthropic API), LangGraph and Playwright.

```
mockup ─► generate ─► render ─► evaluate (SSIM + Vision-LLM judge) ─► decide ─┬─ parity / budget / max attempts / plateau ─► best attempt
              ▲                                                              └─ continue ─► refine (code + render + judge fixes) ─┐
              └──────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env                                     # add ANTHROPIC_API_KEY
python -m src.doctor --api                               # checks Chromium, data, key, and makes one ~$0.0001 call
python -m pytest                                         # 50 tests, no API key or money needed
```
One mockup: `python -m src.run --input data/mockups/simple/simple_01_login.png --max-iter 5`
Demo UI: `streamlit run app.py`

## Keeping the API bill small
You do **not** need all 50 mockups for every run. Subsets are stratified (spread across all three tiers and
all visual themes), deterministic, and cheap to rerun. Estimates below use Dec 2026 list prices and are
**+/-40%**; run `--dry-run` for your exact settings. Real cost is tracked per call and stored in every result.

| Goal | Command | Typical cost* |
|---|---|---|
| Check everything works | `--subset smoke --model claude-haiku-5-5 --judge-model claude-haiku-5-5` (3 mockups) | cents |
| Develop / tune prompts | `--subset dev` (12) on Haiku 5.5 | ~$0.10 |
| **Numbers for your resume** | `--subset lean` (24) on Sonnet 5.5, agent + ablation | ~$3.5 + ~$3.5 |
| Everything | `--subset full` (50) on Sonnet 5.5 | ~$7 (worst case ~$15) |

\*Haiku 5.5 is roughly 20x cheaper than Sonnet 5.5 and a good choice for development.
Other built-in guards: `--max-cost-usd` (whole run), per-mockup cap (default $1), plateau stop, resumable runs
(re-run the same command and finished mockups are skipped), and the loop's attempt 1 doubles as the
no-loop baseline, so you never pay for a separate baseline run.

## Recommended workflow
```bash
python -m eval.run_benchmark --subset lean --dry-run                          # 1. see the estimate (free)
python -m eval.run_benchmark --run-name dev --subset dev \
       --model claude-haiku-5-5 --judge-model claude-haiku-5-5                # 2. shake out bugs cheaply
python -m eval.run_benchmark --run-name final --subset lean                   # 3. real run (agent loop)
python -m eval.run_benchmark --run-name final --subset lean --mode agent_ssim # 4. ablation: SSIM + diff map, no judge
python -m eval.make_label_sheet --run final --n 40                            # 5. label pairs yourself (y/n) in eval/labels/final/labels.csv
python -m eval.validate_judge --run final                                     # 6. judge precision/recall/kappa vs your labels
python -m eval.analyze --runs final                                           # 7. tables + charts in eval/reports/final/
```
Custom size: `--per-tier 5` takes 5 evenly spaced mockups from each tier (15 total); it overrides `--subset`.
Model comparison: run step 3 with another `--run-name` and `--model`, then `python -m eval.analyze --runs final final_haiku`.

## Reading your first results (lessons from a real run)
* **Strict parity can be 0% while quality is high.** The judge's own `parity` flag means "a designer would request NO changes", which small models rarely grant. `eval.analyze` now prints a *graded fidelity* table (share of mockups reaching judge score >= 7/8/9, single shot vs loop) and *judge-flag diagnostics* showing how many attempts scored >= 8 but were not flagged. Quote the graded numbers, not a 0% parity.
* **Label with the strict rule** printed in `eval.make_label_sheet` (y only if you would ship it with no change requests) and fill `human_score` for every pair. The sheet is sampled across the judge's score range so it contains bad renders too. One-sided labels (e.g. 29 yes / 1 no) make precision/recall meaningless, and `validate_judge` now says so.
* **Pick the parity rule from labels, then confirm on fresh labels.** `PARITY_REQUIRE_FLAG=false` in `.env` defines parity as "scores clear the bars" only. Re-run under a new `--run-name` after changing it, and state the rule you used.
* **Ablation fairness:** compare `final_overall` (same judge scoring both modes). In `agent_ssim` the loop stops on an SSIM target, a different bar.
* **Truncated output:** `MAX_OUTPUT_TOKENS` now defaults to 16000; `--retry-errors` re-runs only errored mockups.

## Design decisions (worth explaining in interviews)
* **Tiled images.** Pages taller than 900px are sent as 1280x900 tiles, so the API never downscales them and body text stays legible to the judge.
* **Content-masked SSIM.** Plain SSIM gave **0.95 to a completely wrong page** on a mostly-white mockup (we measured it). `ssim` therefore averages only over regions where either image has content; `ssim_global` is kept for reference. This is also why an LLM judge is needed at all.
* **Forced tool-use judge.** The judge returns schema-validated JSON (six 0-10 scores, a parity flag, up to six concrete fixes) via a forced tool call; the client retries with `tool_choice=auto` if a model rejects forcing.
* **Parity is strict.** The judge's flag AND overall >= 8 AND every dimension >= 6 (and optional `ssim_min`).
* **Best attempt, not last.** Refinement can regress; the highest-scoring attempt is returned. Stop order: parity, budget, max attempts, plateau (no gain >= 0.25 for 2 attempts).
* **Untrusted output is sandboxed.** Generated HTML renders with JavaScript off and all http(s) requests blocked, animations frozen, so renders are deterministic and the page cannot run code or phone home.
* **Fatal vs recoverable errors.** Bad output, truncation, or one failed call ends that mockup cleanly and the benchmark continues; an auth failure aborts the run immediately instead of burning through every sample.
* **SDK-version tolerant.** The newest Anthropic SDK (2.x) removed `temperature` from `messages.create`; the client only sends it if the installed SDK accepts it. Tests run the real SDK against a mocked HTTP transport.

## Configuration
All in `src/config.py`, overridable via `.env`: models, `MAX_OUTPUT_TOKENS`, `max_iterations`, plateau settings, parity thresholds, tile size, prices (`src/cost.py`, verify them at https://platform.claude.com/docs/en/about-claude/pricing).
Calibrate `ssim_min` after your first run: look at the SSIM of attempts the judge accepts vs rejects, then raise it.

## Layout
```
src/    config, llm (Anthropic client), generator, judge, metrics, renderer, graph (LangGraph), pipeline, run (CLI), estimate, doctor
data/   build_benchmark.py, mockups/ (50 PNGs), ground_truth/ (HTML that produced them; never shown to the agent), benchmark.json
eval/   run_benchmark, analyze, make_label_sheet, validate_judge   (outputs: eval/runs, eval/reports, eval/labels)
tests/  50 tests; the LLM is faked (tests/fakes.py), the real SDK is exercised against a mock HTTP server
app.py  Streamlit demo        Dockerfile, Makefile, .github/workflows/ci.yml
```

## What has and has not been verified
Verified in development (all in an automated test suite): renderer determinism and sandboxing, metrics, tiling, cost
math and budget stops, the judge's parsing and parity rules, every loop stop condition, error handling,
resume, subset selection, cost estimation, analysis outputs, judge-validation math, the CLI, the Streamlit
app end to end (with a fake model), and the exact HTTP requests the Anthropic SDK produces.

**Not verified:** calls to the live Anthropic API (no key was available while building), so expect to spend a
little time on the first real run; the Docker image build; CI on GitHub; Windows. `python -m src.doctor --api`
is the first thing to run, since it costs a fraction of a cent. Model output quality and the resulting
numbers are unknown until you run the benchmark. Do not quote any figure you have not measured.

## Known limitations
* The 50 mockups are synthetic (one component library), so they are cleaner than real-world designs.
* Images, icons and custom fonts are approximated with gradients/blocks and system font stacks.
* Fixed 1280px viewport only; no responsive or interactive states.
* Newer models ignore sampling controls, so runs are not bit-for-bit repeatable; judge noise is part of what `validate_judge` measures.
* The generator/judge may be the same model family, which can inflate agreement; validating against your own labels is the check.
