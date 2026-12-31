# Changelog

## 0.8.0 — 2026-12-30
- Gate contract: the CI gate now validates its own parameters before
  scoring and refuses invalid ones by field name (`WellContractError`,
  CLI exit 3) — `max_gate_drop` integer ≥ 0 (non-bool),
  `max_p_upper_drop_pp` / `max_scheduled_people_drop_pct` finite ≥ 0
  (non-bool), `allow_protective_change` a real bool. Measured first on
  0.7.0, bars pre-registered (`scripts/gate_contract_benchmark.py`,
  `docs/gate-contract.json`): the gate validated both scenarios but not
  itself, so the full disarm (`max_gate_drop=NaN`,
  `max_p_upper_drop_pp=NaN`, `max_scheduled_people_drop_pct=inf`,
  `allow_protective_change="false"`) PASSED the regressed shipped
  candidate (safety bound removed, Safford p_upper 0.6613 → 0.5420)
  with 0 violations where defaults FAIL with 3; NaN/inf pp alone
  silently removed both p_upper violations (3 → 1); `"false"`/1
  suppressed the protective-change violation (3 → 2); a 25-case
  invalid-parameter grid was refused 0/25 (19 silently accepted, 6
  unnamed `TypeError` crashes); CLI `--max-p-upper-drop-pp nan` with
  `--allow-protective-change` printed `gate: PASS` exit 0. Horizon is
  now compared and reported at its effective value instead of
  `int()`-truncated: 60.9 → 60.0 days previously passed as 60 → 60,
  now flagged `horizon shortened 60.9->60`. After: full disarm refused
  by name, grid refused 25/25, CLI invalid thresholds exit 3 (6/6),
  controls unchanged (identical PASS, regressed FAIL with the same 3
  violations, explicit large finite thresholds + allow flag still PASS
  as a declared operator choice). Declared residual: large finite
  thresholds remain an explicit operator disable; headline
  model/backtest metrics not re-run (no model code touched).

## 0.7.0 — 2026-12-29
- Horizon completion: NAWBA schedules a job only if it finishes inside
  `horizon_days` (`done_day <= horizon_days`); 0.6.0 checked the start
  day only. Measured first on 0.6.0, bars pre-registered
  (`scripts/horizon_completion_benchmark.py`,
  `docs/horizon-completion.json`): 150/313 grid jobs finished after the
  horizon (worst overshoot 385 days); a 365-crew-day job in a 60-day
  horizon reported scheduled (`done_day 365`); a 50+50-day queue counted
  5,000 scheduled people; the CI gate counted 2,400 people for a
  year-long job. After: 0 finish after the horizon, queue counts 3,000,
  gate counts 0, infeasible jobs do not block shorter feasible ones,
  exact-horizon completion still counts. Controls unchanged (shipped
  example schedule/gates/p_upper and standard feasible plan identical).
  Declared losses: jobs that cannot finish in the horizon are now
  unscheduled (fewer scheduled people than start-in-horizon counting);
  equity pool falls back to other feasible work when no urgent-district
  ACT_NOW job can finish in time. Headline model/backtest metrics not
  re-run; no model code touched.

## 0.6.0 — 2026-12-27
- CI well-drying gate: `birgate gate --baseline --candidate` assesses
  both safety/crew configurations on the identical wells and decision
  date and fails by name (exit 1) when protection weakens — safety
  upper bound removed, crews lowered, horizon shortened, a well gate
  downgrades, p_upper drops >2pp, or scheduled people fall >2%
  (thresholds configurable; `--allow-protective-change` for deliberate
  changes). Scenario corruption/differing wells refused exit 3 by name.
  Legacy measured live on 0.5.0: `gate` invalid choice exit 2, and
  dropping safety on the real southwest-wells example cut Safford
  p_upper 0.6613 → 0.5420 with assess exit 0 either way; fixed gate
  FAILs that candidate with 3 named violations, identical PASSes
  (`scripts/ci_gate_benchmark.py`, `docs/ci-gate.json`; bars
  pre-registered). Composite GitHub Action gains baseline/candidate
  gate mode (assess mode unchanged); CI runs the shipped action on the
  passing pair and asserts the regressed pair fails. Residual declared:
  policy gate over one well-network scenario, operator thresholds.
  Headline metrics unchanged, declared not re-run.

## 0.5.0 — 2026-12-26
- Well-input contract: whole payload validated before scoring,
  structural corruption refused by field name (`WellContractError`,
  CLI exit 2, no sheet; unreadable/invalid input file also exit 2).
  Measured 38 one-field corruptions of the real example payload:
  legacy 25 harmful sheets + 5 crashes (negative depth STABLE
  p_upper 0.661→0.043; `has_alternative: "false"` discounted;
  `crew_days: true` = 1 day; missing district `"-"`; missing wells
  empty sheet) → fixed refuses 38/38, clean identical,
  MEASURE_FIRST preserved (`scripts/well_input_benchmark.py`,
  `docs/well-input.json`; bars pre-registered). Headline metrics
  unchanged, declared not re-run.

## 0.4.0 — 2026-12-25
- Artifact contract: model.json validated whole on load (and for caller-
  passed dicts), refused by field name (`ModelContractError`, CLI exit 3).
  Missing safety_kappa/regional_slope no longer silently default;
  features must match FEATURES exactly; embedded sha256 catches
  schema-valid-but-wrong values. Sheet shows model fingerprint + as_of
  validity. Measured 26 mutations on the real Safford well: legacy
  silently scored 21/26 (8 harmful, 5 unnamed crashes) → fixed refuses
  26/26 (schema 22 + checksum 4). Clean p/p_upper identical; headline
  metrics unchanged, declared not re-run.

## 0.3.0 — 2026-12-24
- Equity-floor integrity: the NAWBA equity pool now admits only the
  ACT_NOW wells themselves of districts whose ACT_NOW work has not
  started, and a district counts as started only when ACT_NOW work
  begins. 0.2.0 admitted any job from such a district, so a large
  PREPARE well could consume the district's equity slot while its
  ACT_NOW well waited. Measured on 1,739 seeded district scenarios
  (disclosed synthetic mixes): equity bypass 67.0% → 0.0%, first
  ACT_NOW start after the day-12 deadline 72.3% → 17.8%, mean first
  ACT_NOW start 24.1 → 10.6 days (`scripts/equity_floor_benchmark.py`,
  `docs/equity-floor.json`; bars pre-registered before measuring).
- Allocation input contract: impossible inputs (p_cross outside [0, 1]
  or NaN, negative people/travel, non-positive crew_days, empty
  name/district, crews < 1, horizon ≤ 0) raise `AllocationInputError`
  (CLI exit 2) instead of being silently clamped or accepted — negative
  travel previously produced `done_day < 0` and a complex score.
  Non-finite depth readings and non-positive critical depth return
  MEASURE_FIRST.
- Duplicate well names across districts no longer collapse into one
  result in `assess()` (identity by position, not name).
- Model and headline crossing metrics unchanged.

## 0.2.0 — 2026-12-24
- Staleness refusal: `as_of` decision date (payload field, `--as-of`, else
  today). A well whose last reading is >180 days before `as_of` — past the
  model's own horizon — returns MEASURE_FIRST with an explicit stale
  reason instead of a gate computed as if the old reading were today.
  Measured on 966/958 real USGS wells at 180/365-day decision ages: the
  0.1.0 gate said STABLE/WATCH for 6.8%/7.3% of wells that then crossed
  critical, sat below the fresh-data gate for 18.5%/19.4%, and overstated
  days-to-critical by 160/289 days on average (`scripts/staleness_benchmark.py`,
  `docs/staleness.json`; bars pre-registered before measuring).
- Within the window, days-to-critical and forecast extras are aged to
  `as_of`; readings after `as_of` are truncated (backtest semantics);
  report shows reading age. Model, NAWBA and headline metrics unchanged.

## 0.1.0 — 2026-12-20
- First release. Crossing-probability model (GB stumps from scratch)
  trained on 1,609 USGS Southwest wells / 31,477 samples; grouped
  leave-well-out AUC 0.883, temporal holdout 0.898.
- Adapted Maillet recession (Huber + EB shrinkage + asymmetric blend),
  before/after measured.
- NAWBA allocation algorithm (original) with equity floor; historical
  policy backtest vs five coordinator-plausible orders.
- Arabic well sheet, MEASURE_FIRST refusal, GitHub Action, CI matrix.
