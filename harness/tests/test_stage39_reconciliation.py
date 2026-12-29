"""Validate the Stage 39 receipts without treating counts as acceptance."""
import hashlib
import json
from pathlib import Path
import unittest
from harness.programme_control import ProgrammeControlStore

ROOT = Path(__file__).resolve().parents[2]
PROGRAMME = ROOT / "programme"

def read(path):
    return json.loads(path.read_bytes())

class Stage39ReconciliationTests(unittest.TestCase):
    def test_directive_integrity(self):
        d=read(ROOT/"docs/historical/engineering-directives/DIRECTIVE_SOURCE_MANIFEST.json")
        self.assertEqual(len(d["sources"]),4)
        for source in d["sources"]:
            raw=(ROOT/source["path"]).read_bytes()
            self.assertEqual(len(raw),source["bytes"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(),source["sha256"])

    def test_candidate_links(self):
        from harness.crosswalk_evolution import BASELINE_PATH, verify
        source=ROOT/BASELINE_PATH
        d=read(PROGRAMME/"reconciliation/HANDOFF_REQUIREMENT_CANDIDATES.json")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),d["baseline_sha256"])
        ids={r["requirement_id"] for r in read(source)["requirements"]}
        self.assertEqual(ids, {r["requirement_id"] for r in verify(ROOT)["requirements"]})
        self.assertEqual(len(ids),620)
        loc=d["section_locators"]
        self.assertEqual(set(loc),{f"master:{i}" for i in range(1,103)}|{f"low-bit:{i}" for i in range(1,44)})
        self.assertTrue(set(d["candidate_requirements"])<=ids)
        self.assertEqual(d["distinct_candidate_requirement_ids"],len(d["candidate_requirements"]))
        for rid,anchors in d["candidate_requirements"].items():
            self.assertTrue(set(anchors)<=set(loc),rid)
        tasks={t["task_id"]:t for t in read(PROGRAMME/"TASKS.json")["tasks"]}
        for batch in d["existing_elaboration_batch_links"]:
            for rid,anchors in batch["candidate_source_links"].items():
                self.assertIn(rid,tasks[batch["task_id"]]["source_refs"])
                self.assertEqual(anchors,d["candidate_requirements"][rid])

    def test_task_receipt_and_evidence(self):
        receipt=read(PROGRAMME/"reconciliation/STAGE39-CONTROL-RECEIPT.json")
        state=read(PROGRAMME/"control-state/programme-control.json")
        journal=ProgrammeControlStore(str(PROGRAMME/"control-state")).journal()
        self.assertTrue(all(e["verified"] for e in journal))
        self.assertGreaterEqual(state["revision"],receipt["after"]["revision"])
        self.assertGreaterEqual(len(journal),receipt["after"]["journal_events"])
        self.assertTrue(set(receipt["new_task_ids"])<=set(state["tasks"]))
        for t in receipt["completed_this_stage"]:
            tid=t["task_id"]
            path=PROGRAMME/"control-state/evidence"/f"{tid}.json"
            digest="sha256:"+hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest,t["evidence_digest"])
            self.assertFalse(read(path)["independent_verification"])
            self.assertEqual(state["tasks"][tid]["body"]["completion"]["evidence_digest"],digest)
            self.assertTrue(any(e["event"]=="task_completed" and e["task_id"]==tid and
                                e["extra"]["evidence_digest"]==digest for e in journal))

if __name__=="__main__":
    unittest.main()
