"""CLI: birgate assess input.json [--json] [--no-safety]
       birgate gate --baseline B.json --candidate C.json (0.6.0 CI gate)"""
import argparse
import json
import sys

from .allocate import AllocationInputError, nawba_allocate
from .contracts import WellContractError, validate_payload
from .features import derive
from .model import (ModelContractError, load_model, model_fingerprint,
                    predict_proba, safety_upper)
from .report import render


def assess(payload, use_safety=True, as_of=None):
    # Whole-payload contract first (0.5.0): structural corruption is
    # refused by field name before any well is scored; genuine
    # insufficient/stale histories still return MEASURE_FIRST below.
    as_of = validate_payload(payload, as_of=as_of)
    model = load_model()
    regional = float(model["regional_slope_m_yr"])  # validated on load (0.4.0)
    judged, unjudged = [], []
    for w in payload.get("wells", []):
        base = {"name": w["name"], "district": w["district"],
                "people": int(w["people"]),
                "crew_days": w.get("crew_days", 3),
                "travel_days": w.get("travel_days", 0),
                "has_alternative": bool(w.get("has_alternative", False))}
        try:
            feats, extras = derive(w["readings"], float(w["critical_depth_m"]),
                                   regional_slope=regional, as_of=as_of)
        except (ValueError, KeyError) as exc:
            unjudged.append({**base, "gate": "MEASURE_FIRST", "p_cross": 0.0,
                             "p_upper": 0.0, "done_day": None,
                             "reason": str(exc)})
            continue
        p = predict_proba(feats, model)
        p_upper = safety_upper(p, model) if use_safety else p
        judged.append({**base, "p_cross": p, "p_upper": p_upper,
                       "days_to_critical": extras["days_to_critical"],
                       "depth_now_m": extras["depth_now_m"],
                       "critical_m": extras["critical_m"],
                       "forecast_180_m": extras["forecast_180_m"],
                       "recession_slope_m_yr": extras["recession_slope_m_yr"],
                       "last_reading": extras["last_reading"],
                       "reading_age_days": extras["reading_age_days"],
                       "features": feats})
    alloc_input = [{**j, "p_cross": j["p_upper"]} for j in judged]
    schedule, allocated = nawba_allocate(
        alloc_input, crews=payload.get("crews", 2),
        horizon_days=payload.get("horizon_days", 60))
    # Identity by position, not name: two wells may share a name across
    # districts (0.2.0 keyed by name and collapsed them into one result).
    wells_out = []
    for j, a in zip(judged, allocated):
        wells_out.append({**j, "gate": a["gate"], "score": a["score"],
                          "start_day": a["start_day"], "done_day": a["done_day"]})
    return {"as_of": as_of.isoformat(),
            "model_fingerprint": model_fingerprint(model),
            "crews": payload.get("crews", 2),
            "horizon_days": payload.get("horizon_days", 60),
            "wells": wells_out + unjudged, "schedule": schedule}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="birgate", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("assess", help="assess a set of wells from a JSON file")
    a.add_argument("input")
    a.add_argument("--json", action="store_true",
                   help="print JSON instead of the sheet")
    a.add_argument("--as-of", default=None,
                   help="decision date YYYY-MM-DD (default: payload as_of, "
                        "else today); wells last read >180 days before it "
                        "return MEASURE_FIRST")
    a.add_argument("--no-safety", action="store_true",
                   help="gate on raw probability instead of the safety upper bound")
    g = sub.add_parser("gate", help="CI gate: fail if a candidate safety/crew "
                       "config weakens well-drying protection vs a baseline "
                       "on the identical wells")
    g.add_argument("--baseline", required=True)
    g.add_argument("--candidate", required=True)
    g.add_argument("--max-gate-drop", type=int, default=0)
    g.add_argument("--max-p-upper-drop-pp", type=float, default=2.0)
    g.add_argument("--max-scheduled-people-drop-pct", type=float, default=2.0)
    g.add_argument("--allow-protective-change", action="store_true")
    g.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    if args.cmd == "gate":
        from .gate import compare_scenarios, load_scenario
        try:
            result = compare_scenarios(
                load_scenario(args.baseline), load_scenario(args.candidate),
                max_gate_drop=args.max_gate_drop,
                max_p_upper_drop_pp=args.max_p_upper_drop_pp,
                max_scheduled_people_drop_pct=(
                    args.max_scheduled_people_drop_pct),
                allow_protective_change=args.allow_protective_change)
        except (WellContractError, AllocationInputError,
                ModelContractError) as exc:
            print(f"birgate gate: refusing scenario: {exc}", file=sys.stderr)
            return 3
        if args.format == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            b, c = result["baseline"], result["candidate"]
            print(f"baseline:  scheduled_people {b['scheduled_people']} "
                  f"gates {[w['gate'] for w in b['wells'].values()]}")
            print(f"candidate: scheduled_people {c['scheduled_people']} "
                  f"gates {[w['gate'] for w in c['wells'].values()]}")
            for v in result["violations"]:
                print(f"VIOLATION: {v}")
            print("gate: PASS" if result["passed"] else "gate: FAIL")
        return 0 if result["passed"] else 1
    try:
        with open(args.input, encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"birgate: cannot read input: {exc}", file=sys.stderr)
        return 2
    try:
        result = assess(payload, use_safety=not args.no_safety,
                        as_of=args.as_of)
    except WellContractError as exc:
        print(f"birgate: invalid well input: {exc}", file=sys.stderr)
        return 2
    except AllocationInputError as exc:
        print(f"birgate: invalid allocation input: {exc}", file=sys.stderr)
        return 2
    except ModelContractError as exc:
        print(f"birgate: invalid model artifact: {exc}", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
