"""Rebuilds the numbers quoted in registry/prereg.md from the study modules' JSON output (Task 15, review round).

Every function here re-shapes saved output or calls a study module's own function. No score file is read, and no
number is typed in by hand. The CLI writes the same text files that registry/results/ holds:

  crossings   the H3 smallest difference with 80% power (power_h3.smallest_difference_80) and the option B crossing
  natural     the natural-world tables (A, B, C; one-sided and TOST; truth in points)
  pivots      the imposed-grid pivot tables (A, B, C) and the H3 table
  null        the exact null-boundary false alarms (power.exact_power)
  combine     the registry JSON files (camera and H3 rows assembled in one file each)
  mix         the PAD unit mix terms from the unit counts
  milk        the MILK10k metadata column names and any patient-like column (header line only)
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
from pathlib import Path

from triage.study import power as pw
from triage.study import power_h3

ALPHAS = (0.05, 0.05 / 3)
TYPES = ("MEL", "BCC", "SCC")


def _rows_from_files(paths) -> list[dict]:
    rows: list[dict] = []
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for r in data["rows"]:
            r = dict(r)
            r["file"] = os.path.basename(str(path))
            rows.append(r)
    return rows


def b_crossing(rows, alpha: float, option: str = "B", kind: str = "none"):
    """Imposed excess (points) at which the one-sided power of `option` first falls below 0.80, linearly
    interpolated between grid points, or None if the grid never crosses. Rows: option, rule, alpha, kind,
    g_label, g_points, power."""
    pts = sorted(((float(r["g_points"]), float(r["power"])) for r in rows
                  if r["option"] == option and r["rule"] == "one_sided" and r["g_label"] == "grid"
                  and r.get("kind", kind) == kind and abs(float(r["alpha"]) - alpha) < 1e-9),
                 key=lambda x: x[0])
    for (g0, p0), (g1, p1) in zip(pts, pts[1:]):
        if p0 >= 0.8 > p1:
            return g0 + (p0 - 0.8) * (g1 - g0) / (p0 - p1)
    return None


def smallest_differences(h3_rows) -> list[dict]:
    """Per (rho, s0, alpha) group of the alternative grid: the smallest DINOv2-minus-PanDerm true miss-rate difference
    with 80% power, by power_h3.smallest_difference_80. Rows: d_dino, rho, s0, alpha, power, truth_diff_dino."""
    groups: dict = {}
    for r in h3_rows:
        if not str(r.get("scenario", "alternative")).startswith("alternative"):
            continue
        key = (round(float(r["rho"]), 3), round(float(r["s0"]), 3), round(float(r["alpha"]), 6))
        groups.setdefault(key, []).append({"d": float(r["d_dino"]), "power": float(r["power"]),
                                           "truth_diff": float(r["truth_diff_dino"])})
    out = []
    for key in sorted(groups):
        d_star, diff_star = power_h3.smallest_difference_80(groups[key])
        out.append({"rho": key[0], "s0": key[1], "alpha": key[2], "d_star": d_star,
                    "truth_diff": diff_star})
    return out


def null_boundary() -> list[dict]:
    """Exact one-sided false alarms at the null boundary (true rate beta = 0.05): all eligible cancers and melanoma."""
    out = []
    for label, n in (("all eligible cancers", 3287), ("melanoma alone", 216)):
        for alpha in ALPHAS:
            out.append({"label": label, "n": n, "alpha": alpha,
                        "k_reject": pw.rejection_threshold(n, beta=0.05, alpha=alpha),
                        "null_boundary_false_alarm": pw.exact_power(n, 0.05, alpha=alpha)})
    return out


def unit_mix(counts: dict, s: dict, mr: dict) -> float:
    """sum_t (pi_t - s_t) * mr_t, with pi_t the share of the counts (the mix term with source rates at both ends)."""
    total = float(sum(counts[t] for t in TYPES))
    return float(sum((counts[t] / total - s[t]) * mr[t] for t in TYPES))


def milk_header_check(header_line: str) -> dict:
    """Column names of a metadata header, and any patient-like column (labels only; no row is read)."""
    columns = [c.strip() for c in header_line.strip().split(",")]
    patient_like = [c for c in columns if "patient" in c.lower() or "subject" in c.lower()]
    return {"columns": columns, "patient_like": patient_like}


def assemble_camera(paths) -> dict:
    """The camera grid cells from several job files, one header and rows sorted by (shift, rho)."""
    paths = sorted(paths)
    rows = _rows_from_files(paths)
    rows.sort(key=lambda r: (r["camera_shift_sd"], r["rho"]))
    first = json.loads(Path(paths[0]).read_text(encoding="utf-8"))
    meta = {k: first[k] for k in ("basis", "runs", "rounds", "seed") if k in first}
    return {**meta, "cells": len(rows), "rows": rows}


def _pivot(rows, option, rule, alpha, label) -> str:
    sel = [r for r in rows if r["option"] == option and r["rule"] == rule and abs(r["alpha"] - alpha) < 1e-9]
    apps: list = []
    for r in sel:
        if r["appearance"] not in apps:
            apps.append(r["appearance"])
    grid = sorted({r["g_points"] for r in sel if r["g_label"] == "grid"})
    lines = [f"{label} | option {option} | rule {rule} | alpha {alpha:.4f}",
             "appearance".ljust(14) + "".join(f"{g:>8.1f}" for g in grid) + f"{'B=+1':>8}"]
    for app in apps:
        cells = []
        for g in grid:
            hit = [r for r in sel if r["appearance"] == app and r["g_label"] == "grid" and r["g_points"] == g]
            cells.append(f"{hit[0]['power']:>8.3f}" if hit else f"{'-':>8}")
        hit = [r for r in sel if r["appearance"] == app and r["g_label"] == "B=+1"]
        cells.append(f"{hit[0]['power']:>8.3f}" if hit else f"{'-':>8}")
        lines.append(app.ljust(14) + "".join(cells))
    return "\n".join(lines)


def imposed_pivots(rows, scale_label: str) -> str:
    """Imposed-grid pivots for each option at both alphas (one-sided), plus the TOST maxima."""
    lines = [f"### {scale_label}"]
    for alpha in ALPHAS:
        for option in ("A", "B", "C"):
            lines.append(_pivot(rows, option, "one_sided", alpha, "one-sided"))
    for alpha in ALPHAS:
        lines.append(f"TOST maximum power over all cells, alpha {alpha:.4f}: " + " ".join(
            f"{o}={max(r['power'] for r in rows if r['option'] == o and r['rule'] == 'tost' and abs(r['alpha'] - alpha) < 1e-9):.4f}"
            for o in ("A", "B", "C")))
    return "\n".join(lines)


def natural_table(rows, scale_label: str = "") -> str:
    """Natural-world table: rows are appearances; power by option, rule and alpha; truth in points (A, B, C)."""
    apps: list = []
    for r in rows:
        if r["appearance"] not in apps:
            apps.append(r["appearance"])
    cols = [("A", "one_sided", 0.05), ("B", "one_sided", 0.05), ("C", "one_sided", 0.05),
            ("A", "one_sided", 0.05 / 3), ("B", "one_sided", 0.05 / 3), ("C", "one_sided", 0.05 / 3),
            ("A", "tost", 0.05), ("B", "tost", 0.05), ("C", "tost", 0.05)]
    out = [f"### natural world {scale_label}".rstrip(),
           "power = pass rate; truth = mean true statistic (points) at the repaired threshold"]
    head = f"{'appearance':<12}"
    for o, rule, a in cols:
        head += f"{o + ' ' + ('1s' if rule == 'one_sided' else 'T') + ' a' + ('.05' if abs(a - 0.05) < 1e-9 else '/3'):>12}"
    head += f"{'truthA':>9}{'truthB':>9}{'truthC':>9}"
    out.append(head)
    for app in apps:
        line = f"{app:<12}"
        for o, rule, a in cols:
            hit = [r for r in rows if r["appearance"] == app and r["option"] == o and r["rule"] == rule
                   and abs(r["alpha"] - a) < 1e-9]
            line += f"{hit[0]['power']:>12.3f}"
        for o in ("A", "B", "C"):
            hit = [r for r in rows if r["appearance"] == app and r["option"] == o and r["rule"] == "one_sided"
                   and abs(r["alpha"] - 0.05) < 1e-9]
            line += f"{100 * hit[0]['truth_mean']:>9.2f}"
        out.append(line)
    return "\n".join(out)


def patient_summary(composition) -> dict:
    """Patients, patients holding two or more cancer types, and units by type, from the patient composition (labels)."""
    types = ("MEL", "BCC", "SCC")
    two = sum(1 for p in composition if sum(1 for t in types if p["counts"][t] > 0) >= 2)
    units = {t: int(sum(p["counts"][t] for p in composition)) for t in types}
    return {"patients": len(composition), "patients_with_two_types": two, "units_by_type": units}


def _main_cli(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--task", required=True,
                   choices=("crossings", "natural", "pivots", "null", "combine", "mix", "milk", "patient", "patientsim"))
    p.add_argument("--runs", type=int, default=10000)
    p.add_argument("--seed", type=int, default=20261223)
    p.add_argument("--in-dir", required=True, help="folder with the study JSON output")
    p.add_argument("--out", required=True, help="output text or JSON file")
    p.add_argument("--header-line", default="", help="metadata header line (task milk)")
    args = p.parse_args(argv)
    d = Path(args.in_dir)
    if args.task == "crossings":
        h3 = _rows_from_files(sorted(glob.glob(str(d / "h3_alt_d*.json"))))
        lines = ["H3 smallest difference with 80% power (DINOv2 minus PanDerm, true miss-rate points)"]
        for r in smallest_differences(h3):
            lines.append(f"rho={r['rho']} s0={r['s0']} alpha={r['alpha']:.4f}: " + (
                "no grid point reaches 0.80" if r["d_star"] is None else
                f"d*={r['d_star']:.3f}  miss-rate difference={100 * r['truth_diff']:.2f} points"))
        lines.append("OPTION B, no appearance: excess (points) where one-sided power crosses 0.80")
        for scale in ("1", "152", "300"):
            rows = _rows_from_files([d / f"repair_scale{scale}.json"])
            for alpha in ALPHAS:
                c = b_crossing(rows, alpha)
                lines.append(f"scale={scale} alpha={alpha:.4f}: " + (
                    "no crossing on grid" if c is None else f"{c:.2f} points"))
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif args.task == "natural":
        blocks = []
        for scale in ("1", "152", "300", "600"):
            rows = _rows_from_files([d / f"repair_natural_scale{scale}.json"])
            blocks.append(natural_table(rows, scale_label=f"scale {scale}"))
        Path(args.out).write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    elif args.task == "pivots":
        blocks = []
        for scale in ("1", "152", "300"):
            rows = _rows_from_files([d / f"repair_scale{scale}.json"])
            blocks.append(imposed_pivots(rows, f"imposed grid, scale {scale}"))
        Path(args.out).write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    elif args.task == "null":
        Path(args.out).write_text(json.dumps(null_boundary(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    elif args.task == "combine":
        cam = assemble_camera(glob.glob(str(d / "camera_r*.json")))
        Path(args.out).write_text(json.dumps(cam, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    elif args.task == "mix":
        units = json.loads((d / "pad_units.json").read_text(encoding="utf-8"))
        s, mr = units["source_shares"], units["source_miss_rates"]
        out = {"units": {k: unit_mix(v, s, mr) for k, v in
                         {"clusters": units["units"]["clusters"]["by_type"],
                          "lesion_keys": units["units"]["lesion_keys"]["by_type"],
                          "patients": units["units"]["patients"]["by_type"],
                          "images_eligible": units["units"]["images"]["by_type"],
                          "images_brief": units["metadata_all_confirmed"]["images_by_type"]}.items()}}
        Path(args.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    elif args.task == "patient":
        pjson = json.loads((d / "pad_units.json").read_text(encoding="utf-8"))
        summary = patient_summary(pjson["patient_composition"])
        rows = _rows_from_files([d / "repair_patient_scale1.json"])
        text = natural_table(rows, scale_label="patient resampling, 639 patients, scale 1.0")
        Path(args.out).write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n" + text + "\n", encoding="utf-8")
    elif args.task == "patientsim":
        from triage.study import power_repair as pr

        pj = json.loads((d / "pad_units.json").read_text(encoding="utf-8"))
        comp = [p["counts"] for p in pj["patient_composition"]]
        pi_counts = {t: int(pj["units"]["clusters"]["by_type"][t]) for t in TYPES}
        df = pr.simulate_patient_natural(args.runs, args.seed, pi_counts, comp)
        payload = {"basis": "INVENTED Beta source curves (labelled); target resampled by patient (639 patients); Wald form with the patient variance; not the registered bootstrap", "runs": args.runs, "seed": args.seed, "pi_counts": pi_counts, "rows": df.to_dict(orient="records")}
        Path(args.out).write_text(json.dumps(payload, indent=1, sort_keys=True, default=float), encoding="utf-8")
    elif args.task == "milk":
        Path(args.out).write_text(json.dumps(milk_header_check(args.header_line), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main_cli())
