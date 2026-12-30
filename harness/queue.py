"""Durable cooperating local JSON work queue with fenced bounded leases.

The historical max_retries field denotes maximum claims (including the first).
A retry requires a current lease token. The first claim on the same instance
can use the historical ack/nack(qid) shorthand; after reissue pass lease_id.
No distributed broker or exactly-once external side effects are claimed.
"""
import json
import threading
import time
import uuid
from .local_json_state import LocalJsonState,LocalStateError,canonical,text,finite_time


class QueueError(Exception): pass


def _default():
    return {"items":{},"order":[],"keys":{}}


def _claims(value):
    if type(value) is not int or not 1<=value<=10000:
        raise LocalStateError("max_retries must be a positive bounded integer")
    return value


def _validate(data):
    if type(data) is not dict or set(data)!={"items","order","keys"}:
        raise LocalStateError("queue schema malformed")
    items,order,keys=data["items"],data["order"],data["keys"]
    if type(items) is not dict or type(order) is not list or type(keys) is not dict:
        raise LocalStateError("queue index malformed")
    if not all(isinstance(x,str) for x in order) or len(order)!=len(set(order)) or set(order)!=set(items):
        raise LocalStateError("queue order mismatch")
    expected={}
    leases=set()
    required={"id","payload","state","attempts","max_retries","client_key","created_at"}
    optional={"worker_id","lease_id","lease_expires","leased_at","done_at","failed_at","last_error"}
    for qid,it in items.items():
        text(qid,"queue ID")
        if type(it) is not dict or not required<=set(it) or set(it)-required-optional or it["id"]!=qid:
            raise LocalStateError("queue item malformed")
        state=it["state"]; attempts=it["attempts"]; limit=_claims(it["max_retries"])
        if state not in ("queued","leased","done","failed") or type(attempts) is not int or not 0<=attempts<=1000000:
            raise LocalStateError("queue lifecycle malformed")
        if state in ("queued","leased") and attempts>limit:
            raise LocalStateError("active legacy queue exceeds claim limit")
        finite_time(it["created_at"])
        for key in ("lease_expires","leased_at","done_at","failed_at"):
            if key in it:finite_time(it[key])
        if "worker_id" in it:text(it["worker_id"],"worker ID")
        if "last_error" in it and it["last_error"] is not None:text(it["last_error"],"last error",max_length=200,allow_empty=True)
        if state=="leased":
            if attempts<1 or not {"worker_id","lease_id","leased_at","lease_expires"}<=set(it):
                raise LocalStateError("legacy or malformed active lease; explicit operator reconciliation required")
            lease=text(it["lease_id"],"lease ID")
            if lease in leases or it["lease_expires"]<=it["leased_at"]:
                raise LocalStateError("invalid or duplicated lease")
            leases.add(lease)
        elif "lease_id" in it:
            raise LocalStateError("inactive queue item retains active lease")
        if it["client_key"] is not None:
            key=text(it["client_key"],"client key")
            if key in expected:raise LocalStateError("duplicate queue client key")
            expected[key]=qid
    if keys!=expected:
        raise LocalStateError("queue key index mismatch")


def _as_queue(fn):
    try:return fn()
    except LocalStateError as exc:raise QueueError(str(exc)) from None


class DurableQueue:
    def __init__(self,path):
        self.path=path
        if path is None:raise QueueError("durable queue path required")
        self._store=_as_queue(lambda:LocalJsonState(path,_default,_validate))
        self._claimed={}
        self._local=threading.RLock()

    @property
    def data(self):
        return _as_queue(self._store.read)

    def enqueue(self,payload,client_key=None,max_retries=3):
        def op():
            limit=_claims(max_retries)
            if client_key is not None:text(client_key,"client key")
            payload_bytes=canonical(payload)
            payload_snapshot=json.loads(payload_bytes)
            def change(d):
                if client_key is not None and client_key in d["keys"]:
                    item=d["items"][d["keys"][client_key]]
                    if canonical(item["payload"])!=payload_bytes or item["max_retries"]!=limit:
                        raise LocalStateError("client key conflicts with existing queue work")
                    return item
                qid="q-"+uuid.uuid4().hex
                if qid in d["items"]:raise LocalStateError("queue ID collision")
                item={"id":qid,"payload":payload_snapshot,"state":"queued","attempts":0,"max_retries":limit,
                      "client_key":client_key,"created_at":finite_time(time.time())}
                d["items"][qid]=item;d["order"].append(qid)
                if client_key is not None:d["keys"][client_key]=qid
                return item
            return self._store.mutate(change)
        return _as_queue(op)

    @staticmethod
    def _expire(item,now):
        active=item["state"]=="leased"
        if active and now<item["lease_expires"]:
            return
        if active:item.pop("lease_id",None)
        if item["state"] in ("queued","leased"):
            if item["attempts"]>=item["max_retries"]:
                item.update(state="failed",failed_at=now,lease_expires=0)
            elif active:
                item.update(state="queued",lease_expires=0)

    def reserve(self,worker_id,lease_seconds=30):
        def op():
            text(worker_id,"worker ID")
            duration=finite_time(lease_seconds,positive=True)
            if duration>86400:raise LocalStateError("lease duration exceeds one day")
            def change(d):
                now=finite_time(time.time())
                # Reap all expired work, even if no item is eligible.
                for qid in d["order"]:self._expire(d["items"][qid],now)
                for qid in d["order"]:
                    item=d["items"][qid]
                    if item["state"]=="queued":
                        item.update(state="leased",worker_id=worker_id,attempts=item["attempts"]+1,
                                    lease_id="lease-"+uuid.uuid4().hex,leased_at=now,lease_expires=now+duration)
                        return item
                return None
            with self._local:
                item=self._store.mutate(change)
                if item is not None:
                    self._claimed[item["id"]]=item["lease_id"]
                return item
        return _as_queue(op)

    def _finish(self,qid,lease_id,error,success):
        def op():
            text(qid,"queue ID")
            if lease_id is not None:text(lease_id,"lease ID")
            def change(d):
                item=d["items"].get(qid)
                now=finite_time(time.time())
                if not item or item["state"]!="leased" or now>=item["lease_expires"] or now<item["leased_at"]:
                    raise LocalStateError("queue lease inactive or expired")
                # Backwards-compatible first-claim shorthand for a local
                # synchronous owner only. Retries must carry the exact token.
                token=lease_id
                if token is None and item["attempts"]==1:
                    token=self._claimed.get(qid)
                if token is None or token!=item["lease_id"]:
                    raise LocalStateError("current lease token required")
                item.pop("lease_id")
                item["lease_expires"]=0
                if success:item.update(state="done",done_at=now)
                else:
                    if item["attempts"]>=item["max_retries"]:item.update(state="failed",failed_at=now)
                    else:item["state"]="queued"
                    item["last_error"]="worker reported failure" if error is not None else None
                return item
            with self._local:
                item=self._store.mutate(change)
                self._claimed.pop(qid,None)
                return item
        return _as_queue(op)

    def ack(self,qid,lease_id=None):
        return self._finish(qid,lease_id,None,True)

    def nack(self,qid,error=None,lease_id=None):
        return self._finish(qid,lease_id,error,False)

    def stats(self):
        data=self.data
        counts={}
        for item in data["items"].values():counts[item["state"]]=counts.get(item["state"],0)+1
        return {"counts":counts,"total":len(data["items"]),"backend":"local-json"}
