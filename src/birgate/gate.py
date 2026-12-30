"""CI well-drying gate (0.6.0): baseline vs candidate scenario.

`assess` cannot see a *config* regression: dropping the calibrated
safety upper bound (--no-safety) on the real southwest-wells example
cuts the Safford well's p_upper 0.6613 -> 0.5420 while assess still
exits 0 (measured on 0.5.0, where `gate` was an invalid choice). The
gate assesses both scenarios on the identical wells and decision date
and fails by name when protection weakens, a well gate downgrades,
p_upper drops, or scheduled people fall beyond thresholds. Only
no_safety / crews / horizon_days may differ.

0.8.0 gate contract: the gate validates its own parameters before
scoring.  Before 0.8.0 it validated the scenarios but not itself --
max_p_upper_drop_pp=NaN silently removed the p_upper check (every NaN
comparison is False), allow_protective_change="false" was truthy and
suppressed protective-change violations, and the full disarm
(NaN/NaN/inf/"false") passed the regressed shipped candidate with 0
violations; string thresholds crashed unnamed.  Invalid parameters
are now refused by field name (CLI exit 3).  Horizon is compared and
reported at its effective value, not int()-truncated (60.9 -> 60.0
previously passed as 60 -> 60).  Declared residual: large *finite*
thresholds plus an explicit allow flag still pass -- that is an
operator choice stated in the open, not a silent disarm
(scripts/gate_contract_benchmark.py, docs/gate-contract.json).
"""
from __future__ import annotations

import json
import math

from .contracts import WellContractError

_KEYS = {"input", "no_safety"}
_RANK = {"STABLE": 0, "WATCH": 1, "PREPARE": 2, "ACT_NOW": 3}
_IDENTICAL = ("wells", "as_of")


def load_scenario(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise WellContractError(f"scenario file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise WellContractError(
            f"scenario {path}: invalid JSON ({exc})") from None
    except OSError as exc:
        raise WellContractError(
            f"scenario {path}: cannot read ({exc.strerror or exc})") from None
    if not isinstance(data, dict) or set(data) - _KEYS:
        raise WellContractError(
            f"scenario {path}: expected object with only {sorted(_KEYS)}")
    if "input" not in data or not isinstance(data["input"], dict):
        raise WellContractError(
            f"scenario {path}: 'input' assessment object is required")
    sc = {"no_safety": False, **data}
    if not isinstance(sc["no_safety"], bool):
        raise WellContractError(f"scenario {path}: no_safety must be true/false")
    return sc


def _run(sc):
    from .cli import assess  # lazy: cli imports this module for `gate`
    result = assess(sc["input"], use_safety=not sc.get("no_safety", False))
    wells = {}
    for i, w in enumerate(result["wells"]):
        wells[f"{w['district']}/{w['name']}#{i}"] = {
            "gate": w["gate"], "p_upper": round(w["p_upper"], 4)}
    return {
        "no_safety": bool(sc.get("no_safety", False)),
        "crews": int(sc["input"].get("crews", 2)),
        # Effective value, not int()-truncated (0.8.0): assess plans on
        # the fractional horizon, so the gate must compare/report it.
        "horizon_days": float(sc["input"].get("horizon_days", 60)),
        "wells": wells,
        "scheduled_wells": sum(1 for w in result["wells"]
                               if w.get("done_day") is not None),
        "scheduled_people": sum(w["people"] for w in result["wells"]
                                if w.get("done_day") is not None),
    }


def _validate_gate_params(max_gate_drop, max_p_upper_drop_pp,
                          max_scheduled_people_drop_pct,
                          allow_protective_change):
    """Refuse invalid gate parameters by name before any scoring (0.8.0).

    A NaN threshold disables its check silently (all comparisons
    False), inf disables it explicitly-in-effect, a negative threshold
    fails wells that did not move, bool/str/None are type corruption,
    and a truthy non-bool allow flag suppresses protective-change
    violations.  None of these is an operator choice; large finite
    thresholds remain available as one.
    """
    if (isinstance(max_gate_drop, bool)
            or not isinstance(max_gate_drop, int) or max_gate_drop < 0):
        raise WellContractError(
            f"max_gate_drop: must be an integer >= 0, "
            f"got {max_gate_drop!r}")
    for field, value in (
            ("max_p_upper_drop_pp", max_p_upper_drop_pp),
            ("max_scheduled_people_drop_pct",
             max_scheduled_people_drop_pct)):
        if (isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value) or value < 0):
            raise WellContractError(
                f"{field}: must be a finite number >= 0, got {value!r}")
    if not isinstance(allow_protective_change, bool):
        raise WellContractError(
            f"allow_protective_change: must be true or false, "
            f"got {allow_protective_change!r}")


def compare_scenarios(base, cand, *, max_gate_drop=0,
                      max_p_upper_drop_pp=2.0,
                      max_scheduled_people_drop_pct=2.0,
                      allow_protective_change=False):
    _validate_gate_params(max_gate_drop, max_p_upper_drop_pp,
                          max_scheduled_people_drop_pct,
                          allow_protective_change)
    for field in _IDENTICAL:
        if base["input"].get(field) != cand["input"].get(field):
            raise WellContractError(
                f"baseline and candidate {field} differ; the gate compares "
                "safety/crew configurations on the identical wells and "
                "decision date only")
    b, c = _run(base), _run(cand)
    violations = []
    if not allow_protective_change:
        if c["no_safety"] and not b["no_safety"]:
            violations.append(
                "protective change: safety upper bound removed "
                "(no_safety false->true; calibrated kappa inflation dropped)")
        if c["crews"] < b["crews"]:
            violations.append(
                f"protective change: crews lowered {b['crews']}->{c['crews']}")
        if c["horizon_days"] < b["horizon_days"]:
            violations.append(
                "protective change: horizon shortened "
                f"{b['horizon_days']:g}->{c['horizon_days']:g} days")
    for name, bw in b["wells"].items():
        cw = c["wells"][name]
        if bw["gate"] in _RANK and cw["gate"] == "MEASURE_FIRST":
            violations.append(
                f"well gate lost {name}: {bw['gate']}->MEASURE_FIRST "
                "on the identical wells")
        elif bw["gate"] in _RANK and cw["gate"] in _RANK:
            drop = _RANK[bw["gate"]] - _RANK[cw["gate"]]
            if drop > max_gate_drop:
                violations.append(
                    f"well gate downgrade {name}: {bw['gate']}->{cw['gate']} "
                    f"on the identical wells (drop {drop} > {max_gate_drop})")
        pp = (bw["p_upper"] - cw["p_upper"]) * 100.0
        if pp > max_p_upper_drop_pp:
            violations.append(
                f"p_upper {name} {bw['p_upper']}->{cw['p_upper']} "
                f"(-{pp:.2f}pp > {max_p_upper_drop_pp}pp)")
    if b["scheduled_people"]:
        pct = ((b["scheduled_people"] - c["scheduled_people"])
               / b["scheduled_people"] * 100.0)
        if pct > max_scheduled_people_drop_pct:
            violations.append(
                f"scheduled people {b['scheduled_people']}->"
                f"{c['scheduled_people']} (-{pct:.2f}% > "
                f"{max_scheduled_people_drop_pct}%)")
    return {"passed": not violations, "violations": violations,
            "baseline": b, "candidate": c}
