"""CI well-drying gate (0.6.0): baseline vs candidate scenario.

`assess` cannot see a *config* regression: dropping the calibrated
safety upper bound (--no-safety) on the real southwest-wells example
cuts the Safford well's p_upper 0.6613 -> 0.5420 while assess still
exits 0 (measured on 0.5.0, where `gate` was an invalid choice). The
gate assesses both scenarios on the identical wells and decision date
and fails by name when protection weakens, a well gate downgrades,
p_upper drops, or scheduled people fall beyond thresholds. Only
no_safety / crews / horizon_days may differ.
"""
from __future__ import annotations

import json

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
        "horizon_days": int(sc["input"].get("horizon_days", 60)),
        "wells": wells,
        "scheduled_wells": sum(1 for w in result["wells"]
                               if w.get("done_day") is not None),
        "scheduled_people": sum(w["people"] for w in result["wells"]
                                if w.get("done_day") is not None),
    }


def compare_scenarios(base, cand, *, max_gate_drop=0,
                      max_p_upper_drop_pp=2.0,
                      max_scheduled_people_drop_pct=2.0,
                      allow_protective_change=False):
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
                f"{b['horizon_days']}->{c['horizon_days']} days")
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
