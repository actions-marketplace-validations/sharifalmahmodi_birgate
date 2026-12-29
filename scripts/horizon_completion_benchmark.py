"""Horizon-completion benchmark (0.7.0 depth slice).

Gap hypothesis (0.6.0): NAWBA checks only that a job *starts* before
``horizon_days``; a job starting day 59 with 365 crew-days is reported
scheduled with done_day 424 inside a 60-day horizon, and the CI gate's
scheduled_people counts its people as protected. The allocate docstring
promises done_day is None if not in horizon, and the sheet says "not
scheduled in horizon" -- completion, not start, is the honest meaning.

Pre-registered bars (written before the fix, measured first on 0.6.0):
  B1  No scheduled job finishes after horizon_days, across a grid of
      horizons x crew_days x travel_days x queue lengths.
  B2  A job that cannot finish in the horizon does not block a shorter
      feasible job behind it (crew is not wasted / plan not truncated).
  B3  Controls unchanged: shipped southwest-wells example schedule and
      a standard feasible plan are identical to 0.6.0 behaviour.
  B4  Gate scheduled_people counts only wells finishing in horizon.

Run: PYTHONPATH=src python3 scripts/horizon_completion_benchmark.py
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from birgate.allocate import nawba_allocate  # noqa: E402
from birgate.cli import assess  # noqa: E402
from birgate.gate import compare_scenarios  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def well(name, people=1000, p=0.9, crew=3, travel=0, district="D"):
    return {"name": name, "district": district, "people": people,
            "p_cross": p, "days_to_critical": 90, "crew_days": crew,
            "travel_days": travel, "has_alternative": False}


def main():
    out = {}

    # B1 grid: single + queued jobs
    total = over = 0
    worst = 0.0
    for horizon in (10, 30, 60, 90):
        for crew_days in (1, 5, 20, 50, 100, 365):
            for travel in (0, 7, 30):
                for n in (1, 2, 4):
                    wells = [well(f"W{i}", crew=crew_days, travel=travel,
                                  district=f"D{i}") for i in range(n)]
                    sched, _ = nawba_allocate(wells, crews=1,
                                              horizon_days=horizon)
                    for s in sched:
                        total += 1
                        if s["done_day"] > horizon:
                            over += 1
                            worst = max(worst, s["done_day"] - horizon)
    out["B1"] = {"scheduled": total, "finish_after_horizon": over,
                 "worst_overshoot_days": worst}

    # Canonical cases
    sched, res = nawba_allocate(
        [well("Long", people=5000, crew=365)], crews=1, horizon_days=60)
    out["canonical_long"] = {"schedule": sched,
                             "done_day": res[0]["done_day"]}
    sched, res = nawba_allocate(
        [well("A", people=2000, crew=50), well("B", people=3000, crew=50,
                                              district="E")],
        crews=1, horizon_days=60)
    out["canonical_queue"] = {
        "schedule": [(s["well"], s["day"], s["done_day"]) for s in sched],
        "scheduled_people_counted": sum(r["people"] for r in res
                                        if r["done_day"] is not None)}

    # B2: infeasible long job ahead of feasible short job
    sched, res = nawba_allocate(
        [well("Huge", people=100000, crew=365),
         well("Short", people=500, crew=5, district="E")],
        crews=1, horizon_days=60)
    out["B2"] = {"schedule": [(s["well"], s["day"], s["done_day"])
                              for s in sched]}

    # B3 controls: shipped example + standard feasible plan
    with open(os.path.join(ROOT, "examples", "southwest-wells.json"),
              encoding="utf-8") as fh:
        payload = json.load(fh)
    result = assess(copy.deepcopy(payload))
    out["B3_example"] = {
        "schedule": [(s["well"], s["day"], s["done_day"])
                     for s in result["schedule"]],
        "gates": [(w["name"], w["gate"], round(w["p_upper"], 4))
                  for w in result["wells"]]}
    sched, _ = nawba_allocate(
        [well("A", people=2000, p=0.8, crew=4, travel=1),
         well("B", people=300, p=0.7, crew=3, district="South")],
        crews=1, horizon_days=60)
    out["B3_standard"] = [(s["well"], s["day"], s["done_day"]) for s in sched]

    # B4: gate scheduled_people on a payload whose only ACT well needs
    # 365 crew-days inside a 60-day horizon (example wells, crew_days
    # inflated on the declining well only -- wells identical both sides)
    gate_payload = copy.deepcopy(payload)
    for w in gate_payload["wells"]:
        w["crew_days"] = 365
    gate = compare_scenarios({"input": gate_payload},
                             {"input": copy.deepcopy(gate_payload)})
    out["B4_gate"] = {"passed": gate["passed"],
                      "baseline_scheduled_people":
                          gate["baseline"]["scheduled_people"],
                      "baseline_scheduled_wells":
                          gate["baseline"]["scheduled_wells"]}

    print(json.dumps(out, indent=2, ensure_ascii=False))
    b1 = out["B1"]["finish_after_horizon"] == 0
    b2 = [s[0] for s in out["B2"]["schedule"]] == ["Short"]
    b4 = out["B4_gate"]["baseline_scheduled_people"] == 0
    print(f"B1 no finish after horizon: {'PASS' if b1 else 'FAIL'} "
          f"({out['B1']['finish_after_horizon']}/{out['B1']['scheduled']} over)")
    print(f"B2 feasible short job not blocked: {'PASS' if b2 else 'FAIL'}")
    print(f"B4 gate counts only in-horizon completions: "
          f"{'PASS' if b4 else 'FAIL'}")
    return 0 if (b1 and b2 and b4) else 1


if __name__ == "__main__":
    sys.exit(main())
