"""Own JEV-equivalent: free, deterministic "System One" decision engine.

Answers *typed questions about a state* (bool / choice / number / text) from ordered rules —
no model call, no tokens, no cost, works offline. This is our free replacement for hosted
decision models (e.g. Jev on OpenCode Go's systemone endpoint); a hosted decision model can be
added later as an optional adapter behind the same interface, but is never required.

Rule shape (JSON-able):
  {"id": "r1", "when": {"path": "payments.failed_days", "op": "gte", "value": 3},
   "answer": true, "confidence": 0.95}
ops: eq, ne, gt, gte, lt, lte, in, not_in, contains, exists, truthy, falsy, matches (regex)
evaluate() returns {"answer", "type", "confidence", "rule", "unknown"}; unknown questions return
{"answer": None, "unknown": True} — never a guess.
"""
import re

OPS = {
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "gt": lambda a, b: a is not None and b is not None and a > b,
    "gte": lambda a, b: a is not None and b is not None and a >= b,
    "lt": lambda a, b: a is not None and b is not None and a < b,
    "lte": lambda a, b: a is not None and b is not None and a <= b,
    "in": lambda a, b: a in b,
    "not_in": lambda a, b: a not in b,
    "contains": lambda a, b: b in a if a is not None else False,
    "exists": lambda a, b: (a is not None) == bool(b),
    "truthy": lambda a, b: bool(a) == bool(b) if b is not None else bool(a),
    "falsy": lambda a, b: (not a) if b is None else (not a) == bool(b),
    "matches": lambda a, b: isinstance(a, str) and re.search(str(b), a) is not None,
}

class DecisionError(Exception): pass

def _get(state, path):
    cur = state
    for part in str(path).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None, False
    return cur, True

def _check(when, state):
    if not isinstance(when, dict) or "path" not in when or when.get("op") not in OPS:
        return False
    val, found = _get(state, when["path"])
    op = when["op"]
    if op not in ("exists",):
        if not found and op not in ("truthy", "falsy"):
            return None  # cannot evaluate — rule inapplicable
    try:
        res = OPS[op](val, when.get("value"))
    except TypeError:
        return None
    return bool(res)

def evaluate(state, question, rules):
    """question: {"id":..., "type": "bool|choice|number|text", "choices": optional [...]}"""
    qtype = question.get("type", "bool")
    for rule in rules or []:
        whens = rule.get("when")
        if isinstance(whens, dict):
            whens = [whens]
        if not isinstance(whens, list) or not whens:
            continue
        results = [_check(w, state) for w in whens]
        if any(r is False for r in results):
            continue
        if not results or all(r is None for r in results):
            continue
        ans = rule.get("answer")
        ok = True
        if qtype in ("bool", "noul"):
            ok = isinstance(ans, bool)
        elif qtype == "choice":
            ok = question.get("choices") is None or ans in question.get("choices", [])
        elif qtype == "number":
            ok = isinstance(ans, (int, float)) and not isinstance(ans, bool)
        elif qtype == "text":
            ok = isinstance(ans, str)
        if not ok:
            continue  # type-mismatched rule is skipped, never coerced
        conf = rule.get("confidence", 1.0)
        try:
            conf = max(0.0, min(1.0, float(conf)))
        except (TypeError, ValueError):
            conf = 1.0
        return {"answer": ans, "type": qtype, "confidence": conf, "rule": rule.get("id"), "unknown": False}
    return {"answer": None, "type": qtype, "confidence": 0.0, "rule": None, "unknown": True}

def run(state, questions, rules):
    """Answer a dict/list of questions. Returns {question_id: result}."""
    out = {}
    items = questions.values() if isinstance(questions, dict) else questions
    for q in items:
        if not isinstance(q, dict) or "id" not in q:
            continue
        out[str(q["id"])] = evaluate(state, q, rules)
    return out


# ── Laya: alternative soft-evidence decision engine (owner: Laya is an alternative to JEV) ──
# JEV-style evaluate() picks the FIRST matching rule (hard, ordered). Laya accumulates weighted
# evidence from every matching rule and answers only when one option clearly wins.
# Rule shape: {"id", "when": cond|[conds], "answer": any, "weight": float (may be negative),
#              "confidence": 0..1 optional multiplier}
def _score_rules(state, rules):
    scores = {}
    hits = []
    for rule in rules or []:
        whens = rule.get("when")
        if isinstance(whens, dict):
            whens = [whens]
        if not isinstance(whens, list) or not whens:
            continue
        results = [_check(w, state) for w in whens]
        if any(r is False for r in results) or all(r is None for r in results):
            continue
        try:
            w = float(rule.get("weight", 1.0))
        except (TypeError, ValueError):
            continue
        c = rule.get("confidence", 1.0)
        try:
            c = max(0.0, min(1.0, float(c)))
        except (TypeError, ValueError):
            c = 1.0
        key = repr(rule.get("answer"))
        cur = scores.get(key, {"answer": rule.get("answer"), "score": 0.0})
        cur["score"] += w * c
        scores[key] = cur
        hits.append(rule.get("id"))
    return scores, hits

def evaluate_laya(state, question, rules, margin=0.0):
    """Soft-evidence decision. Returns same result shape as evaluate(). Unknown if no positive
    score, or if best and second-best are within `margin` (default 0 → tie = unknown)."""
    qtype = question.get("type", "bool")
    raw, hits = _score_rules(state, rules)
    if qtype in ("bool", "noul") and not raw:
        raw = {repr(True): {"answer": True, "score": 0.0}, repr(False): {"answer": False, "score": 0.0}}
    elif qtype == "choice":
        for ch in question.get("choices") or []:
            raw.setdefault(repr(ch), {"answer": ch, "score": 0.0})
    # type filter
    vals = []
    for rec in raw.values():
        a = rec["answer"]
        ok = isinstance(a, bool) if qtype in ("bool", "noul") else (
            qtype == "choice" and (question.get("choices") is None or a in question.get("choices", [])) or
            qtype == "number" and isinstance(a, (int, float)) and not isinstance(a, bool) or
            qtype == "text" and isinstance(a, str))
        if ok:
            vals.append(rec)
    if not vals:
        return {"answer": None, "type": qtype, "confidence": 0.0, "rule": None, "unknown": True, "engine": "laya"}
    vals.sort(key=lambda r: r["score"], reverse=True)
    best = vals[0]; second = vals[1] if len(vals) > 1 else {"score": 0.0}
    total_pos = sum(v["score"] for v in vals if v["score"] > 0)
    if best["score"] <= 0 or total_pos <= 0 or (best["score"] - max(second["score"], 0.0)) <= margin:
        return {"answer": None, "type": qtype, "confidence": 0.0, "rule": None, "unknown": True, "engine": "laya", "scores": {k: v["score"] for k, v in raw.items()}}
    conf = round(best["score"] / total_pos, 4)
    return {"answer": best["answer"], "type": qtype, "confidence": conf, "rule": "laya-weighted", "unknown": False, "engine": "laya", "scores": {k: v["score"] for k, v in raw.items()}}
