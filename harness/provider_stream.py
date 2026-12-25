"""Budget-gated provider streaming wrapper (mocked/injected transport only; live calls disabled)."""
from . import streaming
from .provider_gate import ProviderGateError

class ProviderStreamError(Exception): pass

def run_gated_stream(gate, auth, *, project, task, agent, provider, model, system, user, max_output,
                     transport, max_output_chars=20000, max_tokens=2000, identity=None, approval=None):
    """Consume one-use ProviderGate authorisation, dispatch, stream chunks, settle exactly once.

    transport(request_id) -> iterable of dict/str chunks. On stream failure after dispatch the
    request is conservatively settled as uncertain (never silently marked successful).
    """
    reqid = auth.get("request_id")
    try:
        gate.consume(auth, project, task, agent, provider, model, system, user, max_output,
                     identity=identity, approval=approval)
        gate.dispatch(reqid)
    except Exception as e:
        raise ProviderStreamError("provider stream dispatch refused: %s" % e)
    settled = {"done": False}
    def on_settle(usage):
        if settled["done"]:
            return {"already_settled": True}
        settled["done"] = True
        return gate.settle(reqid, usage={"total_tokens": int(usage.get("total_tokens", 0))}, uncertain=False)
    bs = streaming.BudgetedStream(max_output_chars=max_output_chars, max_tokens=max_tokens, on_settle=on_settle)
    events = []
    try:
        for chunk in transport(reqid):
            ev = bs.consume(chunk)
            events.append(ev)
        if not bs.settled:
            bs.finish()
    except Exception as e:
        if not settled["done"]:
            settled["done"] = True
            try: gate.settle(reqid, usage=None, uncertain=True)
            except Exception: pass
        raise ProviderStreamError("provider stream failed after dispatch: %s" % e)
    return {"request_id": reqid, "events": events, "usage": {"total_tokens": bs.tokens, "chars": bs.chars},
            "settled": True}
