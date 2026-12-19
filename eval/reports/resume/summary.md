# Results: resume

30 mockup runs. Parity = judge says parity and scores clear the configured bars.

## Agent loop vs single shot (attempt 1 = single shot)

| tier | n | parity_no_loop | parity_with_loop | overall_no_loop | overall_with_loop | overall_lift | ssim_no_loop | ssim_with_loop | avg_attempts | avg_attempts_to_parity | cost_per_mockup_usd | seconds_per_mockup |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| simple | 5 | 0% | 20% | 7.20 | 8.20 | +14% | 0.77 | 0.91 | 3.20 | 2.00 | 0.0061 | 35 |
| medium | 5 | 0% | 0% | 6.00 | 7.80 | +30% | 0.70 | 0.88 | 3.80 | n/a | 0.0098 | 55 |
| complex | 5 | 0% | 0% | 5.40 | 7.60 | +41% | 0.70 | 0.82 | 4.40 | n/a | 0.0190 | 106 |
| ALL | 15 | 0% | 7% | 6.20 | 7.87 | +27% | 0.72 | 0.87 | 3.80 | 2.00 | 0.0117 | 65 |

## Graded fidelity: share of mockups reaching a judge score (single shot vs loop)

Strict parity needs the judge's parity flag; this table shows quality without it. Errors count as misses.

| tier | n | score>=7 single shot | score>=7 with loop | score>=8 single shot | score>=8 with loop | score>=9 single shot | score>=9 with loop |
|---|---|---|---|---|---|---|---|
| simple | 5 | 4/5 | 5/5 | 4/5 | 5/5 | 0/5 | 1/5 |
| medium | 5 | 3/5 | 5/5 | 2/5 | 4/5 | 0/5 | 0/5 |
| complex | 5 | 2/5 | 5/5 | 0/5 | 3/5 | 0/5 | 0/5 |
| ALL | 15 | 9/15 | 15/15 | 6/15 | 12/15 | 0/15 | 1/15 |

## Reached judge score >= 8 within k attempts

| attempts_allowed | reached score>=8 |
|---|---|
| 1 | 6/15 |
| 2 | 8/15 |
| 3 | 11/15 |
| 4 | 12/15 |
| 5 | 12/15 |

## Why strict parity passed or failed (judge-flag diagnostics)

If many attempts score >= 8 but the flag is rarely true, the judge's flag is stricter than its scores; validate against your own labels before choosing a parity rule.

| measure | value |
|---|---|
| judged attempts | 57 |
| judge parity flag = true | 1/57 |
| attempts with overall >= 8 | 27/57 |
|   ...of those, flag = true | 1/27 |
|   ...of those, min dimension >= 6 | 27/27 |

## Run / mode comparison (use for the SSIM-only ablation and model comparison)

`final_overall` is the SAME judge scoring the final render in both modes, so compare that column. In `agent_ssim` the loop stops when SSIM reaches the target, a different bar, so its `loop_success`/stop reason is not comparable.

| run | mode | n | final_parity | final_overall | final_ssim | attempts | cost_per_mockup_usd | generator |
|---|---|---|---|---|---|---|---|---|
| resume | agent | 15 | 7% | 7.87 | 0.87 | 3.80 | 0.0117 | claude-haiku-5-5 |
| resume | agent_ssim | 15 | 0% | 7.33 | 0.89 | 2.67 | 0.0071 | claude-haiku-5-5 |

## Parity rate within k attempts

| attempts_allowed | parity_rate |
|---|---|
| 1 | 0% |
| 2 | 7% |
| 3 | 7% |
| 4 | 7% |
| 5 | 7% |

## Why runs stopped

| mode | stop_reason | count |
|---|---|---|
| agent | max_iterations | 5 |
| agent | parity | 1 |
| agent | plateau | 9 |
| agent_ssim | max_iterations | 2 |
| agent_ssim | parity | 11 |
| agent_ssim | plateau | 2 |

## Mockups that did not reach parity (read these for your limitations section)

| run | mode | id | final_overall | final_ssim | stop_reason |
|---|---|---|---|---|---|
| resume | agent | simple_01_login | 8 | 0.92 | plateau |
| resume | agent | simple_05_contact | 8 | 0.90 | plateau |
| resume | agent | simple_11_settings_toggles | 8 | 0.95 | max_iterations |
| resume | agent | simple_15_profile_card | 8 | 0.92 | plateau |
| resume | agent | medium_16_dashboard | 8 | 0.91 | plateau |
| resume | agent | medium_21_landing_light | 7 | 0.83 | max_iterations |
| resume | agent | medium_26_faq_footer | 8 | 0.81 | plateau |
| resume | agent | medium_30_schedule | 8 | 0.88 | plateau |
| resume | agent | medium_35_blog_list | 8 | 0.97 | plateau |
| resume | agent | complex_36_saas_landing | 7 | 0.81 | plateau |
| resume | agent | complex_40_calendar_view | 8 | 0.91 | max_iterations |
| resume | agent | complex_43_news_portal | 8 | 0.94 | max_iterations |
| resume | agent | complex_46_crm_table | 7 | 0.55 | plateau |
| resume | agent | complex_50_analytics_dense | 8 | 0.90 | max_iterations |
| resume | agent_ssim | simple_01_login | 8 | 0.91 | parity |
| resume | agent_ssim | simple_05_contact | 8 | 0.90 | parity |
| resume | agent_ssim | simple_08_team_4 | 8 | 0.91 | parity |
| resume | agent_ssim | simple_11_settings_toggles | 8 | 0.93 | parity |
| resume | agent_ssim | simple_15_profile_card | 8 | 0.93 | parity |
| resume | agent_ssim | medium_16_dashboard | 8 | 0.95 | parity |
| resume | agent_ssim | medium_21_landing_light | 7 | 0.85 | plateau |
| resume | agent_ssim | medium_26_faq_footer | 7 | 0.92 | parity |
| resume | agent_ssim | medium_30_schedule | 8 | 0.92 | parity |
| resume | agent_ssim | medium_35_blog_list | 8 | 0.92 | parity |
| resume | agent_ssim | complex_36_saas_landing | 7 | 0.86 | max_iterations |
| resume | agent_ssim | complex_40_calendar_view | 6 | 0.72 | max_iterations |
| resume | agent_ssim | complex_43_news_portal | 7 | 0.92 | parity |
| resume | agent_ssim | complex_46_crm_table | 8 | 0.90 | plateau |
| resume | agent_ssim | complex_50_analytics_dense | 4 | 0.91 | parity |

## Charts

![parity_by_tier](parity_by_tier.png)
![score_by_attempt](score_by_attempt.png)
![cost_per_mockup](cost_per_mockup.png)
