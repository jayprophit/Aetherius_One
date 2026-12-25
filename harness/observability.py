"""Structured local observability: spans, metrics and alert rules (JSON export; no network)."""
import json, time, uuid

class ObservabilityError(Exception): pass

class Tracer:
    def __init__(self, service="aetherius"):
        self.service = service; self.spans = []; self.metrics = {}; self.alerts = []
    def start_span(self, name, attributes=None, parent_id=None):
        sid = "span-" + uuid.uuid4().hex[:12]
        span = {"id": sid, "name": name, "service": self.service, "parent_id": parent_id,
                "started_at": time.time(), "ended_at": None, "attributes": dict(attributes or {}),
                "status": "running", "events": []}
        self.spans.append(span); return span
    def end_span(self, span, status="ok", error=None):
        span["ended_at"] = time.time(); span["status"] = status
        span["duration_ms"] = round((span["ended_at"] - span["started_at"]) * 1000, 3)
        if error: span["error"] = str(error)
        return span
    def add_event(self, span, name, **fields):
        span["events"].append({"at": time.time(), "name": name, "fields": fields})
    def incr(self, name, value=1, labels=None):
        key = name + ("" if not labels else "{" + ",".join("%s=%s" % (k, labels[k]) for k in sorted(labels)) + "}")
        self.metrics[key] = self.metrics.get(key, 0) + value
    def observe(self, name, value, labels=None):
        key = name + ("" if not labels else "{" + ",".join("%s=%s" % (k, labels[k]) for k in sorted(labels)) + "}")
        self.metrics.setdefault(key, []).append(value)
    def check_alert(self, rule_name, value, threshold, op=">="):
        ok = (value >= threshold) if op == ">=" else (value > threshold if op == ">" else value <= threshold)
        if ok:
            alert = {"rule": rule_name, "value": value, "threshold": threshold, "at": time.time()}
            self.alerts.append(alert); return alert
        return None
    def export(self):
        return {"service": self.service, "spans": self.spans, "metrics": self.metrics, "alerts": self.alerts,
                "generated_at": time.time()}
    def write(self, path):
        tmp = path + ".tmp"
        json.dump(self.export(), open(tmp, "w", encoding="utf-8"), indent=2, sort_keys=True)
        import os; os.replace(tmp, path); return path
