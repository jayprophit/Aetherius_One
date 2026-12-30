"""Standing policy fixture controls; never activates an owner's real policy."""
import copy
import tempfile
import unittest
from unittest.mock import patch

from harness.standing_policy import StandingPolicy, PolicyError, DEFAULT_LIMITS
from harness.requirements_authority import RequirementsAuthority


def policy(**limits):
    return {"schema":"standing-programme-policy/v1","policy_id":"POL-RCE-0001","status":"approved",
            "tools":["read_file"],"paid_fallback":False,"limits":dict(DEFAULT_LIMITS,**limits)}


class StandingPolicyIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=policy(max_aggregate_tokens=100,max_provider_requests_per_session=3,
                      max_aggregate_provider_requests=4,max_concurrent_workers=2,max_session_minutes=1)
        self.a=RequirementsAuthority(self.tmp.name)
        self.s=StandingPolicy(self.tmp.name,self.p,authority=self.a)

    def test_invalid_policy_values_fail_closed(self):
        for key,bad in [("max_aggregate_tokens",True),("max_aggregate_tokens",-1),
                        ("max_session_minutes",float("nan")),("max_concurrent_workers",1.5),
                        ("max_additional_cost_usd","0")]:
            with self.subTest(key=key,bad=bad):
                self.assertFalse(self.s.validate(policy(**{key:bad}))["ok"])
        for extra in ({"paid_fallback":0},{"schema":"unknown"},{"tools":{"allowed":["read_file"],"network":True}},{"providers":{"paid_fallback":True}}):
            self.assertFalse(self.s.validate(dict(self.p,**extra))["ok"])

    def test_negative_fractional_boolean_and_nonfinite_usage_do_not_mutate(self):
        sid=self.s.start_session()
        self.s.record(sid,requests=1,tokens=20,seconds=2)
        before=self.s.store.read()
        for kwargs in ({"requests":-1},{"requests":True},{"tokens":-10},{"tokens":0.5},
                       {"seconds":float("nan")},{"seconds":-1},{"seconds":True}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(PolicyError): self.s.record(sid,**kwargs)
                self.assertEqual(self.s.store.read(),before)

    def test_policy_substitution_and_original_mutation_rejected(self):
        sid=self.s.start_session()
        self.p["limits"]["max_aggregate_tokens"]=200
        self.assertEqual(self.s.record(sid,tokens=90)["aggregate"]["tokens"],90)
        with self.assertRaises(PolicyError): self.s.record(sid,tokens=20)
        with self.assertRaises(PolicyError): self.s.record(sid,tokens=1,policy=self.p)
        other=StandingPolicy(self.tmp.name,self.p,authority=self.a)
        with self.assertRaises(PolicyError): other.start_session()

    def test_active_worker_limit_shared_between_instances(self):
        sid=self.s.start_session()
        other=StandingPolicy(self.tmp.name,copy.deepcopy(self.p),authority=self.a)
        other.start_session()
        with self.assertRaises(PolicyError): self.s.start_session()
        self.s.close_session(sid)
        self.assertTrue(other.start_session())

    def test_wall_time_and_policy_expiry_refuse_new_work(self):
        with patch("harness.standing_policy.time.time",return_value=1000):
            sid=self.s.start_session()
        with patch("harness.standing_policy.time.time",return_value=1060):
            with self.assertRaises(PolicyError): self.s.record(sid,requests=1)
            with self.assertRaises(PolicyError): self.s.reserve_provider_request(sid,"P","T",10)
        with patch("harness.standing_policy.time.time",return_value=1000+24*3600):
            with self.assertRaises(PolicyError): self.s.start_session()

    def test_pending_estimates_count_toward_aggregate_and_invalid_estimates_refused(self):
        sid=self.s.start_session()
        for bad in (True,-1,1.5,0):
            with self.assertRaises(PolicyError): self.s.reserve_provider_request(sid,"P","T",bad)
        self.s.reserve_provider_request(sid,"P","T",80)
        before=self.s.store.read()
        with self.assertRaises(PolicyError): self.s.reserve_provider_request(sid,"P","T",21)
        self.assertEqual(self.s.store.read(),before)

    def test_reservations_bound_to_session_and_exact_settlement_idempotent(self):
        sid=self.s.start_session(); other=self.s.start_session()
        rid=self.s.reserve_provider_request(sid,"P","T",60)["reservation_id"]
        before=self.s.store.read()
        with self.assertRaises(PolicyError): self.s.settle_provider_request(other,rid,20)
        self.assertEqual(self.s.store.read(),before)
        first=self.s.settle_provider_request(sid,rid,20)
        again=self.s.settle_provider_request(sid,rid,20)
        self.assertEqual(again["settlement"],first["settlement"])
        self.assertEqual(again["aggregate"]["tokens"],20)
        with self.assertRaises(PolicyError): self.s.settle_provider_request(sid,rid,21)
        self.assertEqual(self.a.budget.status()["usage"]["global"],20)

    def test_settlement_of_existing_reservation_survives_session_close(self):
        sid=self.s.start_session()
        rid=self.s.reserve_provider_request(sid,"P","T",50)["reservation_id"]
        self.s.close_session(sid)
        self.assertEqual(self.s.settle_provider_request(sid,rid,25)["aggregate"]["tokens"],25)
        with self.assertRaises(PolicyError): self.s.reserve_provider_request(sid,"P","T",1)

    def test_corrupted_aggregate_and_unbound_reservations_are_refused(self):
        sid=self.s.start_session()
        rid=self.s.reserve_provider_request(sid,"P","T",30)["reservation_id"]
        def corrupt(doc):
            doc["standing_policy"]["aggregate"]["requests"]=0
        self.s.store.transact(corrupt,internal=True)
        with self.assertRaises(PolicyError): self.s.record(sid,tokens=1)
        with self.assertRaises(PolicyError): self.s.settle_provider_request(sid,rid,10)

    def test_actual_overrun_is_recorded_not_silently_discarded(self):
        sid=self.s.start_session()
        rid=self.s.reserve_provider_request(sid,"P","T",50)["reservation_id"]
        res=self.s.settle_provider_request(sid,rid,120)
        self.assertEqual(res["aggregate"]["tokens"],120)
        self.assertEqual(self.a.budget.status()["usage"]["global"],120)
        with self.assertRaises(PolicyError): self.s.reserve_provider_request(sid,"P","T",1)
