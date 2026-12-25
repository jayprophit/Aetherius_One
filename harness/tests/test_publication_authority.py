import hashlib, json, os, tempfile, unittest
from harness import evidence
from harness.publication_policy import (PUBLICATION_POLICY_V2, PublicationAuthority,
                                        _canonical_digest)

NOW = 1797984000.0  # 2026-12-23T00:00:00Z, inside POL-PUB-0002 window
HEAD = "1e64b5b3b0a6e20f9eff4a9cf3135fd5bff95a08"

class TestPublicationAuthority(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        self.pkg = os.path.join(self.root, "pkg"); self.ev = os.path.join(self.root, "evidence")
        os.makedirs(self.pkg); os.makedirs(self.ev)
        files = {"harness/a.py": b"print('a')\n", "harness/tests/t.py": b"ok\n"}
        self.manifest = {}
        for rel, data in files.items():
            fp = os.path.join(self.pkg, rel); os.makedirs(os.path.dirname(fp), exist_ok=True)
            open(fp, "wb").write(data)
            self.manifest[rel] = "sha256:" + hashlib.sha256(data).hexdigest()
        self.digest = _canonical_digest({"files": self.manifest})
        self.records = []
        for gate in PUBLICATION_POLICY_V2["required_gates"]:
            rel = gate + ".json"
            fp = os.path.join(self.ev, rel)
            body = {"gate": gate, "status": "passed", "exit_code": 0,
                    "command": "python3 -m unittest", "passed": True,
                    "manifest_digest": self.digest, "expected_head": HEAD}
            raw = json.dumps(body, sort_keys=True).encode(); open(fp, "wb").write(raw)
            self.records.append({"gate": gate, "path": rel, "size": len(raw),
                                 "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                                 "kind": "gate-evidence"})
        self.package = {"repo": "jayprophit/Pi-Agent", "branch": "foundation-hardening",
                        "operation": "push", "expected_head": HEAD,
                        "manifest_digest": self.digest, "package_root": self.pkg,
                        "package_manifest": self.manifest,
                        "changed_files": list(self.manifest),
                        "gate_evidence": self.records}
        self.auth = PublicationAuthority(self.ev, now=NOW)

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_package_authorised_only_with_authentic_head_and_evidence(self):
        a = self.auth.verify(self.package, lambda r, b: HEAD)
        self.assertTrue(a["ok"], a["reasons"])
        self.assertIn("does not bypass", a["authority_boundary"])

    def test_forged_boolean_gate_claims_rejected(self):
        p = dict(self.package); p["gates"] = {g: True for g in PUBLICATION_POLICY_V2["required_gates"]}
        p["gate_evidence"] = []
        self.assertFalse(self.auth.verify(p, lambda r, b: HEAD)["ok"])

    def test_tampered_gate_evidence_rejected(self):
        fp = os.path.join(self.ev, self.records[0]["path"])
        open(fp, "wb").write(open(fp, "rb").read().replace(b"passed", b"failed"))
        self.assertFalse(self.auth.verify(self.package, lambda r, b: HEAD)["ok"])

    def test_revoked_or_expired_or_wrong_schema_policy_rejected(self):
        revoked = PublicationAuthority(self.ev, revocation_log={"POL-PUB-0002": "owner revoked"}, now=NOW)
        self.assertFalse(revoked.verify(self.package, lambda r, b: HEAD)["ok"])
        expired = PublicationAuthority(self.ev, now=1893456000.0)  # 2030
        self.assertFalse(expired.verify(self.package, lambda r, b: HEAD)["ok"])
        bad = dict(PUBLICATION_POLICY_V2); bad["valid_until"] = "2026-12-21T00:00:00Z"
        self.assertFalse(PublicationAuthority(self.ev, policy=bad, now=NOW).verify(self.package, lambda r, b: HEAD)["ok"])
        bad2 = dict(PUBLICATION_POLICY_V2); bad2["revoked"] = True
        self.assertFalse(PublicationAuthority(self.ev, policy=bad2, now=NOW).verify(self.package, lambda r, b: HEAD)["ok"])

    def test_stale_head_changed_manifest_changed_content_rejected(self):
        self.assertFalse(self.auth.verify(self.package, lambda r, b: "0" * 40)["ok"])
        open(os.path.join(self.pkg, "harness/a.py"), "wb").write(b"mutated\n")
        self.assertFalse(self.auth.verify(self.package, lambda r, b: HEAD)["ok"])
        p = dict(self.package); p["manifest_digest"] = "sha256:" + "0" * 64
        self.assertFalse(self.auth.verify(p, lambda r, b: HEAD)["ok"])

    def test_unauthorised_repo_protected_branch_and_private_state_rejected(self):
        p = dict(self.package); p["repo"] = "other/repo"
        self.assertFalse(self.auth.verify(p, lambda r, b: HEAD)["ok"])
        p = dict(self.package); p["branch"] = "main"
        self.assertFalse(self.auth.verify(p, lambda r, b: HEAD)["ok"])
        p = dict(self.package); p["changed_files"] = list(self.manifest) + ["qual-state/private.json"]
        self.assertFalse(self.auth.verify(p, lambda r, b: HEAD)["ok"])
        p = dict(self.package); p["force_push"] = True
        self.assertFalse(self.auth.verify(p, lambda r, b: HEAD)["ok"])

if __name__ == "__main__":
    unittest.main()
