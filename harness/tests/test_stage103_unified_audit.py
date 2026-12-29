import json, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import unified_implementation_audit as audit


class UnifiedAuditTests(unittest.TestCase):
    def test_real_repo_counts_match_authoritative_registries(self):
        r = audit.audit(ROOT)
        o = r["original_requirements"]
        register = json.loads((ROOT / "programme/verification/ACCEPTANCE_DECISIONS.v1.json").read_text())
        crosswalk = json.loads((ROOT / "registry/REQUIREMENT_CROSSWALK.json").read_text())
        active = [d for d in register["decisions"] if d["state"] == "current"
                  and d["active"] and d["decision"] in ("accepted", "accepted_with_conditions")]
        mapped = sum(bool(r.get("implementation_evidence")) for r in crosswalk["requirements"])
        self.assertEqual(o["total"], 620)
        self.assertEqual(o["accepted"], len(active))
        self.assertEqual(o["criteria_mapped"], register["summary"]["requirements_with_criteria"])
        self.assertEqual(o["evidence_mapped"], mapped)
        self.assertEqual(o["unmapped_or_unverified"], 620 - mapped)
        self.assertEqual(o["accepted_percent"], round(100 * len(active) / 620, 2))
        t = r["registered_tasks"]
        self.assertEqual(t["total"], 173); self.assertEqual(t["completed"], 14); self.assertEqual(t["remaining"], 159)
        self.assertEqual(t["by_project"]["Aetherius-OS"]["total"], 56)
        self.assertEqual(t["by_priority"]["P1"]["total"], 120)
        self.assertGreaterEqual(r["verified_engineering_increments"]["total"], 8)
        self.assertEqual(r["mode"], "read_only_no_registry_mutation")

    def test_audit_does_not_mutate_and_is_deterministic_except_timestamp(self):
        files = [ROOT / "registry/REQUIREMENT_CROSSWALK.json", ROOT / "programme/TASKS.json", ROOT / "programme/verification/ACCEPTANCE_DECISIONS.v1.json"]
        before = {str(f): f.read_bytes() for f in files}
        a = audit.audit(ROOT); b = audit.audit(ROOT)
        self.assertEqual({k: v for k, v in a.items() if k != "generated_at"}, {k: v for k, v in b.items() if k != "generated_at"})
        for f in files: self.assertEqual(f.read_bytes(), before[str(f)])

if __name__ == "__main__": unittest.main()
