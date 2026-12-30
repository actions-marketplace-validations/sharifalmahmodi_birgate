#!/usr/bin/env python3
"""Gate-contract benchmark (0.8.0 depth slice).

Gap hypothesis (measured first on 0.7.0, 2026-12-30): the CI gate
(0.6.0) validates both scenarios and refuses differing wells by name,
but never validates its *own* parameters.  On the shipped
examples/ci-gate pair (candidate drops the safety upper bound; Safford
p_upper 0.6613 -> 0.5420) the default gate FAILs with 3 violations,
yet a full disarm -- max_gate_drop=NaN, max_p_upper_drop_pp=NaN,
max_scheduled_people_drop_pct=inf, allow_protective_change="false"
(truthy) -- PASSED with 0 violations, because every NaN comparison is
False.  Single-parameter damage measured on 0.7.0: NaN/inf
max_p_upper_drop_pp silently removed both p_upper violations (3 -> 1);
allow_protective_change="false"/1 suppressed the protective-change
violation (3 -> 2); a 25-case invalid-parameter grid was refused
0/25 (19 silently accepted, 6 unnamed TypeError crashes); the CLI
accepted --max-p-upper-drop-pp nan and, with --allow-protective-change,
printed gate: PASS exit 0 for the regressed candidate.  Separately,
_run truncated horizon_days with int(), so a 60.9 -> 60.0 day horizon
shortening PASSED and was reported as 60 -> 60 while assess actually
used the fractional horizons.

Pre-registered bars (written before the fix):
  B1  The full-disarm parameter set is refused by name; the regressed
      candidate cannot pass through invalid gate parameters.
  B2  The 25-case invalid-parameter grid is refused 25/25 by field
      name (WellContractError), 0 unnamed crashes.
  B3  CLI invalid thresholds exit 3 (never PASS/FAIL on a disarmed
      gate): nan/inf/-1 pp, inf pct, negative gate drop.
  B4  Horizon is compared and reported at its effective value:
      60.9 -> 60.0 is flagged as a shortening, reported 60.9 -> 60.0.
  B5  Controls unchanged: identical pair PASSes, regressed pair FAILs
      with the same 3 violations at defaults, and explicit large
      finite thresholds + allow_protective_change=True still PASS
      (declared operator choice, not a silent disarm).

Run: PYTHONPATH=src python3 scripts/gate_contract_benchmark.py
Writes docs/gate-contract.json.
"""
import copy
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from birgate.contracts import WellContractError  # noqa: E402
from birgate.gate import compare_scenarios, load_scenario  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
NAN, INF = float("nan"), float("inf")

LEGACY_0_7_0 = {
    "regressed_default": {"passed": False, "violations": 3},
    "full_disarm": {"passed": True, "violations": 0},
    "nan_pp_violations": 1,
    "allow_false_string_violations": 2,
    "invalid_grid": {"cases": 25, "refused_by_name": 0,
                     "silently_accepted": 19, "unnamed_crashes": 6},
    "cli_nan_pp_with_allow": {"exit": 0, "verdict": "PASS"},
    "horizon_60_9_to_60_0": {"passed": True,
                             "reported": [60, 60]},
}

GRID = (
    [("max_gate_drop", v) for v in (NAN, INF, -1, True, 1.0, "0", None)]
    + [("max_p_upper_drop_pp", v)
       for v in (NAN, INF, -INF, -1, True, "2", None)]
    + [("max_scheduled_people_drop_pct", v)
       for v in (NAN, INF, -1, False, "2", None)]
    + [("allow_protective_change", v)
       for v in ("false", "true", 1, 0, None)]
)


def main():
    base = load_scenario(os.path.join(ROOT, "examples/ci-gate/baseline.json"))
    reg = load_scenario(os.path.join(ROOT, "examples/ci-gate/regressed.json"))
    out = {"legacy_0.7.0": LEGACY_0_7_0}

    # B1 full disarm refused by name
    try:
        r = compare_scenarios(base, reg, max_gate_drop=NAN,
                              max_p_upper_drop_pp=NAN,
                              max_scheduled_people_drop_pct=INF,
                              allow_protective_change="false")
        out["B1_full_disarm"] = {"passed": r["passed"],
                                "violations": r["violations"]}
        b1 = False
    except WellContractError as exc:
        out["B1_full_disarm"] = {"refused": str(exc)}
        b1 = True

    # B2 invalid grid refused by field name
    refused = accepted = crashes = 0
    for field, value in GRID:
        try:
            compare_scenarios(base, reg, **{field: value})
            accepted += 1
        except WellContractError as exc:
            if field in str(exc):
                refused += 1
            else:
                crashes += 1
        except Exception:  # noqa: BLE001 - unnamed crash is the failure mode
            crashes += 1
    out["B2_invalid_grid"] = {"cases": len(GRID), "refused_by_name": refused,
                              "silently_accepted": accepted,
                              "unnamed_crashes": crashes}
    b2 = refused == len(GRID) and accepted == 0 and crashes == 0

    # B3 CLI invalid thresholds exit 3
    env = {**os.environ, "PYTHONPATH": os.path.join(ROOT, "src")}
    cli_cases = {
        "nan_pp": ["--max-p-upper-drop-pp", "nan"],
        "inf_pp": ["--max-p-upper-drop-pp", "inf"],
        "neg_pp": ["--max-p-upper-drop-pp", "-1"],
        "inf_pct": ["--max-scheduled-people-drop-pct", "inf"],
        "neg_gate_drop": ["--max-gate-drop", "-1"],
        "nan_pp_with_allow": ["--max-p-upper-drop-pp", "nan",
                              "--allow-protective-change"],
    }
    out["B3_cli"] = {}
    for name, extra in cli_cases.items():
        r = subprocess.run(
            [sys.executable, "-m", "birgate", "gate",
             "--baseline", "examples/ci-gate/baseline.json",
             "--candidate", "examples/ci-gate/regressed.json", *extra],
            capture_output=True, text=True, env=env, cwd=ROOT)
        out["B3_cli"][name] = {"exit": r.returncode,
                               "stderr": r.stderr.strip()}
    b3 = all(v["exit"] == 3 for v in out["B3_cli"].values())

    # B4 horizon at effective value
    b = copy.deepcopy(base)
    b["input"]["horizon_days"] = 60.9
    c = copy.deepcopy(base)
    c["input"]["horizon_days"] = 60.0
    r = compare_scenarios(b, c)
    out["B4_horizon"] = {"passed": r["passed"], "violations": r["violations"],
                         "reported": [r["baseline"]["horizon_days"],
                                      r["candidate"]["horizon_days"]]}
    b4 = (not r["passed"]
          and out["B4_horizon"]["reported"] == [60.9, 60.0]
          and any("horizon shortened" in v for v in r["violations"]))

    # B5 controls
    identical = compare_scenarios(base, base)
    regressed = compare_scenarios(base, reg)
    operator = compare_scenarios(
        base, reg, max_gate_drop=3, max_p_upper_drop_pp=100.0,
        max_scheduled_people_drop_pct=100.0, allow_protective_change=True)
    out["B5_controls"] = {
        "identical_passed": identical["passed"],
        "regressed_passed": regressed["passed"],
        "regressed_violations": regressed["violations"],
        "explicit_operator_choice_passed": operator["passed"],
        "baseline_scheduled_people":
            regressed["baseline"]["scheduled_people"],
    }
    b5 = (identical["passed"] and not regressed["passed"]
          and len(regressed["violations"]) == 3 and operator["passed"])

    with open(os.path.join(ROOT, "docs/gate-contract.json"), "w",
              encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    print("BirGate gate-contract benchmark (0.8.0)")
    print(f"legacy 0.7.0: full disarm PASS 0 violations; invalid grid "
          f"refused 0/25 (19 accepted, 6 unnamed crashes); "
          f"CLI nan+allow PASS exit 0; horizon 60.9->60.0 PASS (60->60)")
    print(f"B1 full disarm refused by name: {'PASS' if b1 else 'FAIL'} "
          f"({out['B1_full_disarm']})")
    print(f"B2 invalid grid refused by name: {'PASS' if b2 else 'FAIL'} "
          f"({refused}/{len(GRID)}, accepted {accepted}, crashes {crashes})")
    print(f"B3 CLI invalid thresholds exit 3: {'PASS' if b3 else 'FAIL'} "
          f"({ {k: v['exit'] for k, v in out['B3_cli'].items()} })")
    print(f"B4 horizon effective value: {'PASS' if b4 else 'FAIL'} "
          f"({out['B4_horizon']['reported']}, {out['B4_horizon']['violations']})")
    print(f"B5 controls unchanged: {'PASS' if b5 else 'FAIL'} "
          f"(identical PASS, regressed FAIL x3, operator choice PASS)")
    return 0 if (b1 and b2 and b3 and b4 and b5) else 1


if __name__ == "__main__":
    sys.exit(main())
