"""Evaluation harness primitives for Genesis benchmarks (pure stdlib).

T0/T1: held-out bits-per-byte and perplexity from natural-log losses.
T2+: accuracy runners must pass the known-wrong self-test before a score is
publishable (see harness.datamanifest.score_gate).
"""
import math
from . import datamanifest

def bits_per_byte(total_nll_nats, byte_count):
    if not isinstance(total_nll_nats, (int, float)) or total_nll_nats < 0:
        raise ValueError("total_nll_nats must be >= 0")
    if not isinstance(byte_count, int) or byte_count <= 0:
        raise ValueError("byte_count must be a positive int")
    return total_nll_nats / (math.log(2) * byte_count)

def perplexity(bpb):
    if not isinstance(bpb, (int, float)) or bpb < 0:
        raise ValueError("bpb must be >= 0")
    return 2.0 ** bpb

def accuracy(correct, total):
    if not isinstance(correct, int) or not isinstance(total, int) or total <= 0 or correct < 0 or correct > total:
        raise ValueError("require ints 0 <= correct <= total, total > 0")
    return correct / total

def gated_benchmark(name, correct, total, wrong_correct, wrong_total,
                    threshold, self_test_limit=0.2, meta=None):
    """Return a publishable/blocked result dict. Fail-closed."""
    score = accuracy(correct, total)
    wrong = accuracy(wrong_correct, wrong_total)
    if not (0.0 <= self_test_limit < 1.0):
        raise ValueError("self_test_limit must be in [0, 1)")
    if not isinstance(threshold, (int, float)):
        raise ValueError("threshold must be numeric")
    if wrong > self_test_limit:
        publishable, reason = False, "runner scored a known-wrong answer too highly; benchmark untrusted"
    elif score < threshold:
        publishable, reason = True, "below threshold (honest low score)"
    else:
        publishable, reason = True, "above threshold"
    out = {"benchmark": name, "score": score, "wrong_baseline": wrong,
           "publishable": publishable, "reason": reason,
           "meta": dict(meta or {})}
    if not meta or not all(k in meta for k in ("checkpoint_sha256", "dataset_version", "date")):
        out["publishable"] = False
        out["reason"] = "missing provenance metadata (checkpoint_sha256, dataset_version, date)"
    return out

def heldout_report(total_nll_nats, byte_count, tokens=None, meta=None):
    bpb = bits_per_byte(total_nll_nats, byte_count)
    return {"bits_per_byte": bpb, "perplexity": perplexity(bpb),
            "bytes": byte_count, "tokens": tokens,
            "provenance_ok": bool(meta and all(k in meta for k in ("checkpoint_sha256", "dataset_version", "date"))),
            "meta": dict(meta or {})}
