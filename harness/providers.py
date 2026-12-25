"""Provider-neutral model/provider registry + deterministic free-first selection.
No network here: this module only decides *which* provider/model a task should use and
tracks quota cooldowns. Actual calls are made by adapters (today: the Pi extension gateway)."""
import time

class ProviderError(Exception): pass

_ZERO_COST_EXACT = {"openrouter/free"}

def is_zero_cost(model_id):
    """OpenRouter zero-cost policy (audit item 3): only 'openrouter/free' or ids ending ':free'
    are accepted as fallback. Anything else is unknown-cost and is rejected, never used."""
    return isinstance(model_id, str) and (model_id in _ZERO_COST_EXACT or model_id.endswith(":free"))

DEFAULT_PROVIDERS = [
    {"id": "opencode-go", "tier": "subscription", "paid": True, "in_subscription": True,
     "models": {"primary": "deepseek-v4.1-flash", "advanced": "deepseek-v4-pro"},
     "caps": ["text", "tools", "vision"], "quota_kinds": ["rolling_5h", "weekly", "monthly"]},
    {"id": "openrouter-free", "tier": "free", "paid": False, "in_subscription": False,
     "models": {"primary": "openrouter/free"}, "caps": ["text", "tools"]},
    {"id": "local", "tier": "local", "paid": False, "in_subscription": False,
     "models": {"primary": "local-model"}, "caps": ["text"]},
]

class ProviderRegistry:
    def __init__(self, providers=None, allow_paid_outside_subscription=False):
        self.providers = [dict(p) for p in (providers or DEFAULT_PROVIDERS)]
        self.allow_paid_outside_subscription = bool(allow_paid_outside_subscription)
        self.cooldown_until = {}

    def configure(self, pid, **kw):
        for p in self.providers:
            if p["id"] == pid:
                p.update(kw); return p
        raise ProviderError("unknown provider %s" % pid)

    def available(self, now=None):
        now = now or 0
        out = []
        for p in self.providers:
            if self.cooldown_until.get(p["id"], 0) > now:
                continue
            if p.get("paid") and not p.get("in_subscription") and not self.allow_paid_outside_subscription:
                continue  # never auto-select paid usage outside the subscription
            out.append(p)
        return out

    def mark_quota(self, pid, until):
        self.cooldown_until[pid] = until

    def candidates(self, tier="primary", needs=("text",), now=None):
        """Ordered candidate list for a task. tier: primary|advanced|free.
        Free-first when tier=free; otherwise subscription first, then free, then local.
        Paid outside-subscription providers are never returned."""
        avail = self.available(now=now)
        def has(p): return all(c in p.get("caps", []) for c in needs)
        def model_for(p):
            m = p.get("models", {})
            if p["id"] == "openrouter-free":
                return m.get("advanced") if (tier == "advanced" and m.get("advanced")) else m.get("primary")
            if tier == "advanced":
                return m.get("advanced") or m.get("primary")
            return m.get("primary")
        ok = [p for p in avail if has(p) and (p["id"] != "openrouter-free" or is_zero_cost(model_for(p)))]
        order = []
        if tier == "free":
            order = [p for p in ok if not p.get("paid") and p.get("tier") != "local"] + [p for p in ok if p.get("tier") == "local"]
        else:
            order = [p for p in ok if p.get("in_subscription")] + [p for p in ok if not p.get("paid") and p.get("tier") != "local"] + [p for p in ok if p.get("tier") == "local"]
        return [{"provider": p["id"], "model": model_for(p), "tier": p.get("tier"), "paid": p.get("paid")} for p in order]
