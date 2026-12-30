"""Deterministic declared routing fixtures only, no provider transport."""
import copy
import unittest
from unittest.mock import patch

from harness.providers import ProviderRegistry, ProviderError, DEFAULT_PROVIDERS, is_zero_cost


class ProviderRegistryBoundaryTests(unittest.TestCase):
    def test_explicit_empty_registry_does_not_restore_defaults(self):
        self.assertEqual(ProviderRegistry(providers=[]).candidates(),[])

    def test_default_and_configured_snapshots_are_detached(self):
        reg=ProviderRegistry()
        exposed=reg.providers
        exposed[0]["models"]["primary"]="substituted"
        exposed[0]["caps"].clear()
        self.assertEqual(reg.candidates()[0]["model"],"deepseek-v4.1-flash")
        self.assertEqual(ProviderRegistry().candidates()[0]["model"],"deepseek-v4.1-flash")
        configured=copy.deepcopy(DEFAULT_PROVIDERS)
        reg=ProviderRegistry(configured)
        configured[0]["models"]["primary"]="alias"
        self.assertEqual(reg.candidates()[0]["model"],"deepseek-v4.1-flash")

    def test_available_and_configuration_results_are_detached(self):
        reg=ProviderRegistry()
        available=reg.available()
        available[0]["models"]["primary"]="substituted"
        out=reg.configure("local",models={"primary":"local-fixture"})
        out["models"]["primary"]="different"
        self.assertEqual(reg.candidates()[0]["model"],"deepseek-v4.1-flash")
        self.assertEqual(reg.candidates()[-1]["model"],"local-fixture")

    def test_economic_identity_cannot_be_reclassified(self):
        reg=ProviderRegistry()
        for kw in ({"id":"local"},{"paid":False},{"tier":"free"},{"in_subscription":False}):
            with self.subTest(kw=kw), self.assertRaises(ProviderError):
                reg.configure("opencode-go",**kw)
        self.assertNotIn("opencode-go",[r["provider"] for r in reg.candidates("free")])
        disguised=copy.deepcopy(DEFAULT_PROVIDERS[0]); disguised.update(paid=False,tier="free",in_subscription=False)
        with self.assertRaises(ProviderError): ProviderRegistry([disguised])

    def test_unregistered_provider_is_never_selected_as_free(self):
        fake={"id":"unknown-api","tier":"free","paid":False,"in_subscription":False,"models":{"primary":"unverified"},"caps":["text"]}
        self.assertEqual(ProviderRegistry([fake]).candidates("free"),[])

    def test_malformed_policy_and_capability_inputs_fail_closed(self):
        for bad in ("false",1,None,True):
            with self.subTest(bad=bad), self.assertRaises(ProviderError):
                ProviderRegistry(allow_paid_outside_subscription=bad)
        reg=ProviderRegistry()
        for kwargs in ({"tier":"typo"},{"needs":"text"},{"needs":[]},{"needs":["text","text"]},{"now":float("nan")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ProviderError): reg.candidates(**kwargs)
        for bad in ({"caps":"text"},{"models":{"primary":None}},{"caps":["text","text"]}):
            with self.subTest(bad=bad), self.assertRaises(ProviderError): reg.configure("local",**bad)

    def test_duplicate_provider_id_and_malformed_descriptors_refused(self):
        for entries in ([DEFAULT_PROVIDERS[0],DEFAULT_PROVIDERS[0]], [None], [{"id":"local"}]):
            with self.subTest(entries=entries), self.assertRaises(ProviderError): ProviderRegistry(entries)

    def test_clock_default_and_cooldown_expiry_monotonic(self):
        reg=ProviderRegistry()
        reg.mark_quota("opencode-go",100)
        with patch("harness.providers.time.time",return_value=50):
            self.assertNotIn("opencode-go",[r["provider"] for r in reg.candidates()])
        reg.mark_quota("opencode-go",80)
        reg.cooldown_until["opencode-go"]=0
        with patch("harness.providers.time.time",return_value=90):
            self.assertNotIn("opencode-go",[r["provider"] for r in reg.candidates()])
        with patch("harness.providers.time.time",return_value=101):
            self.assertEqual(reg.candidates()[0]["provider"],"opencode-go")
        for until in (False,-1,float("inf"),float("nan")):
            with self.subTest(until=until), self.assertRaises(ProviderError): reg.mark_quota("opencode-go",until)
        with self.assertRaises(ProviderError): reg.mark_quota("unknown",100)

    def test_declared_capabilities_and_model_name_bounds(self):
        reg=ProviderRegistry()
        self.assertEqual([x["provider"] for x in reg.candidates(needs=["vision"])],["opencode-go"])
        self.assertEqual(reg.candidates("free",needs=["vision"]),[])
        reg.configure("opencode-go",models={"primary":"unapproved","advanced":"unapproved"})
        self.assertNotIn("opencode-go",[r["provider"] for r in reg.candidates()])
        for model in (":free"," name/model:free","name/model:free\n","name/:free"):
            self.assertFalse(is_zero_cost(model))
        self.assertTrue(is_zero_cost("name/model:free"))
