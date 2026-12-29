"""Provider-neutral declared model routing, deterministic subscription/free/local order.

This is metadata selection only: no network, live price discovery, model
qualification or payment authority. Actual calls require the separate gate.
Unknown providers/costs never become auto-selectable from a caller's labels.
"""
import copy
import math
import re
import time


class ProviderError(Exception):
    pass


_ZERO_COST_EXACT = {"openrouter/free"}
_FREE_ID = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._:-]+:free")


def is_zero_cost(model_id):
    """Recognise the declared free alias or syntactically valid free model ID.

    This is a conservative routing policy, not current provider-price evidence.
    Actual adapters must independently enforce their approved exact allowlist.
    """
    return isinstance(model_id,str) and (model_id in _ZERO_COST_EXACT or _FREE_ID.fullmatch(model_id) is not None)


_DEFAULT = [
    {"id":"opencode-go","tier":"subscription","paid":True,"in_subscription":True,
     "models":{"primary":"deepseek-v4.1-flash","advanced":"deepseek-v4-pro"},
     "caps":["text","tools","vision"],"quota_kinds":["rolling_5h","weekly","monthly"]},
    {"id":"openrouter-free","tier":"free","paid":False,"in_subscription":False,
     "models":{"primary":"openrouter/free"},"caps":["text","tools"]},
    {"id":"local","tier":"local","paid":False,"in_subscription":False,
     "models":{"primary":"local-model"},"caps":["text"]},
]
# Preserve the historical public configuration surface, but do not let a
# mutation of the exported object change future registry defaults.
DEFAULT_PROVIDERS = copy.deepcopy(_DEFAULT)
_KNOWN = {p["id"]:(p["tier"],p["paid"],p["in_subscription"]) for p in _DEFAULT}
_GO_MODELS = frozenset(_DEFAULT[0]["models"].values())


def _strings(values, *, name):
    if not isinstance(values,(list,tuple)) or not values or any(
        not isinstance(x,str) or not x or x!=x.strip() for x in values
    ) or len(set(values))!=len(values):
        raise ProviderError(name+" must contain unique nonempty strings")
    return list(values)


def _clock(value):
    if type(value) not in (int,float) or value<0 or value>10**15 or not math.isfinite(value):
        raise ProviderError("finite non-negative epoch time required")
    return float(value)


def _descriptor(p):
    required={"id","tier","paid","in_subscription","models","caps"}
    if not isinstance(p,dict) or not required<=set(p) or set(p)-required-{"quota_kinds"}:
        raise ProviderError("provider descriptor malformed")
    pid=p["id"]
    if not isinstance(pid,str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,127}",pid):
        raise ProviderError("provider identifier malformed")
    if not isinstance(p["tier"],str) or p["tier"] not in {"subscription","free","local","paid"}:
        raise ProviderError("provider tier malformed")
    if type(p["paid"]) is not bool or type(p["in_subscription"]) is not bool:
        raise ProviderError("provider economic fields must be booleans")
    if pid in _KNOWN and (p["tier"],p["paid"],p["in_subscription"])!=_KNOWN[pid]:
        raise ProviderError("known provider economic identity cannot be reclassified")
    models=p["models"]
    if not isinstance(models,dict) or "primary" not in models or set(models)-{"primary","advanced"}:
        raise ProviderError("provider models malformed")
    if any(not isinstance(m,str) or not m or m!=m.strip() or len(m)>256 or any(c.isspace() for c in m) for m in models.values()):
        raise ProviderError("provider model identifier malformed")
    out=copy.deepcopy(p)
    out["caps"]=_strings(p["caps"],name="provider capabilities")
    if "quota_kinds" in p:
        out["quota_kinds"]=_strings(p["quota_kinds"],name="quota kinds")
    return out


class ProviderRegistry:
    def __init__(self,providers=None,allow_paid_outside_subscription=False):
        if allow_paid_outside_subscription is not False:
            raise ProviderError("automatic paid usage outside existing subscription is disabled")
        supplied=_DEFAULT if providers is None else providers
        if not isinstance(supplied,list):
            raise ProviderError("provider configuration must be a list")
        self._providers=[_descriptor(p) for p in supplied]
        if len({p["id"] for p in self._providers})!=len(self._providers):
            raise ProviderError("duplicate provider identifier")
        self._cooldown_until={}

    @property
    def providers(self):
        return copy.deepcopy(self._providers)

    @property
    def cooldown_until(self):
        return dict(self._cooldown_until)

    @property
    def allow_paid_outside_subscription(self):
        return False

    def configure(self,pid,**kw):
        if set(kw)-{"models","caps","quota_kinds"}:
            raise ProviderError("provider identity and economic classification are immutable")
        for i,p in enumerate(self._providers):
            if p["id"]==pid:
                candidate=_descriptor(dict(p,**copy.deepcopy(kw)))
                self._providers[i]=candidate
                return copy.deepcopy(candidate)
        raise ProviderError("unknown provider")

    def available(self,now=None):
        now=_clock(time.time() if now is None else now)
        # Unregistered provider descriptors can be inspected/configured but not
        # selected. A separate verified adapter and policy are required.
        return [copy.deepcopy(p) for p in self._providers if p["id"] in _KNOWN and self._cooldown_until.get(p["id"],0)<=now]

    def mark_quota(self,pid,until):
        if not any(p["id"]==pid for p in self._providers):
            raise ProviderError("unknown provider")
        until=_clock(until)
        self._cooldown_until[pid]=max(self._cooldown_until.get(pid,0),until)

    def candidates(self,tier="primary",needs=("text",),now=None):
        """Filter declared capabilities and exact configured route policy.

        No fallback to a different undeclared model or unknown-cost provider.
        Selection does not prove that a real provider offers these capabilities.
        """
        if not isinstance(tier,str) or tier not in {"primary","advanced","free"}:
            raise ProviderError("unknown routing tier")
        needs=_strings(needs,name="requested capabilities")
        available=self.available(now=now)
        def chosen(p):
            models=p["models"]
            return models.get("advanced",models["primary"]) if tier=="advanced" else models["primary"]
        def eligible(p):
            if not all(c in p["caps"] for c in needs):
                return False
            pid=p["id"]; model=chosen(p)
            if pid=="opencode-go":
                return tier!="free" and model in _GO_MODELS
            if pid=="openrouter-free":
                return is_zero_cost(model)
            return pid=="local"
        valid=[p for p in available if eligible(p)]
        order=(["opencode-go"] if tier!="free" else [])+["openrouter-free","local"]
        return [{"provider":p["id"],"model":chosen(p),"tier":p["tier"],"paid":p["paid"]}
                for pid in order for p in valid if p["id"]==pid]
