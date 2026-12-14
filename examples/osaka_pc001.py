"""Replay two preparations at one measurement setting in the Osaka pc001 dataset.

Source: G. Drótos and A. Taoutioui, https://doi.org/10.5281/zenodo.10723401
"""

import argparse
import csv
from pathlib import Path

from rcc_refcert import bound_from_counts
from rcc_refcert.bounds.task_observations import render_task_observations
from rcc_refcert.workflows import from_task_counts, save_workflow_bundle


def run(bundle=None):
    path = Path(__file__).parent / "data/pm_umbrella_prepcert_counts_pc001.csv"
    selected = {"1": {}, "2": {}}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["x"] in selected and row["y"] == "1":
                selected[row["x"]][row["b"]] = int(row["count"])
    if any(sum(hist.values()) != 8192 for hist in selected.values()):
        raise ValueError("pc001 settings must each have 8,192 shots")
    obs = from_task_counts(
        {"pc001-x1-y1": selected["1"]},
        {"pc001-x2-y1": selected["2"]},
        bit_mapping={
            "axes": ["b"],
            "registers": [{"name": "outcome", "bits_lsb_first": ["b"]}],
        },
        event={"bit": "b", "equals": 1},
    )
    req = {
        "schema": "rcc-refcert.task-observation-request",
        "schema_version": 2,
        "observations": obs,
        "comparison": {
            "target_label": "pc001 preparation x=1 at y=1",
            "reference_label": "pc001 preparation x=2 at y=1",
            "pairs": [
                {
                    "pair_id": "pc001-y1",
                    "target": "pc001-x1-y1",
                    "reference": "pc001-x2-y1",
                }
            ],
        },
        "sampling": {
            "method": "paired_geometric_v1",
            "independent_unit": "pair",
            "independent_fixed_units": False,
            "selection_mode": "exploratory",
            "method_timing": "retrospective",
            "risk_per_tail": "1/20",
            "design_source": "Retrospective comparison of IBM Osaka pc001 counts at y=1",
        },
    }
    res = bound_from_counts(req)
    print("IBM Osaka pc001, measurement y=1, outcome b=1")
    for x, row in zip(("1", "2"), obs["tasks"]):
        print(f"Preparation x={x}: {row['hits']}/{row['shots']} shots.")
    print(render_task_observations(res), end="")
    if bundle:
        save_workflow_bundle(bundle, req, res)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path)
    run(p.parse_args().bundle)
