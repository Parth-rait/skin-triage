"""Splitting the excess miss rate into mix, appearance and source slack (plan 3.5).

  MR(target) - beta = mix + appearance + source_slack
  mix          = sum_s (mix_t[s] - mix_s[s]) * (mr_s[s] + mr_t[s]) / 2
  appearance   = sum_s (mix_t[s] + mix_s[s]) / 2 * (mr_t[s] - mr_s[s])
  source_slack = MR(source) - beta, with MR(source) = sum_s mix_s[s] * mr_s[s]
  excess       = MR(target) - beta
"""
from __future__ import annotations


def _check_keys(*dicts: dict) -> None:
    keys = set(dicts[0])
    for d in dicts[1:]:
        if set(d) != keys:
            raise ValueError(f"type keys differ: {sorted(keys)} vs {sorted(d)}; a missing type is never zero")


def _check_mix(mix: dict, name: str) -> None:
    total = sum(mix.values())
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"{name} must sum to 1, got {total}")


def standardise(mr_by_type: dict, mix: dict) -> float:
    _check_keys(mr_by_type, mix)
    _check_mix(mix, "mix")
    return float(sum(mix[s] * mr_by_type[s] for s in mix))


def decompose(mix_s: dict, mix_t: dict, mr_s: dict, mr_t: dict, beta: float = 0.05) -> dict:
    _check_keys(mix_s, mix_t, mr_s, mr_t)
    _check_mix(mix_s, "mix_s")
    _check_mix(mix_t, "mix_t")
    types = list(mix_s)
    mix_term = sum((mix_t[s] - mix_s[s]) * (mr_s[s] + mr_t[s]) / 2 for s in types)
    appearance = sum((mix_t[s] + mix_s[s]) / 2 * (mr_t[s] - mr_s[s]) for s in types)
    source_slack = standardise(mr_s, mix_s) - beta
    excess = standardise(mr_t, mix_t) - beta
    return {
        "mix": float(mix_term),
        "appearance": float(appearance),
        "source_slack": float(source_slack),
        "excess": float(excess),
    }
