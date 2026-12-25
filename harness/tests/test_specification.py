import os, sys, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import specification
class TestSpecification(unittest.TestCase):
    def test_parse_and_assess_title_only_vs_complete(self):
        y="requirements:\n  - id: INF-001\n    name: A\n    status: proposed\n  - id: INF-002\n    name: B\n    status: proposed\n    description: does x\n    acceptance_criteria: tests pass\n"
        reg=specification.parse_registry(y)
        self.assertEqual(reg['INF-001']['name'],'A')
        res=specification.assess_completeness(y, {"requirements":[{"requirement_id":"INF-002","implementation_evidence":["x.py"]}]})
        self.assertEqual(res['total_requirements'],2); self.assertEqual(res['counts']['title_only'],1); self.assertEqual(res['counts']['complete_spec'],1)
        self.assertEqual(res['evidence_mapped'],1)
    def test_elaboration_marks_proposed_not_owner_approved(self):
        e=specification.propose_elaboration("INF-001","A","registry/INFRASTRUCTURE.yaml","cap",["f"],["n"],[],["sec"],["wp"],["crit"],["test"],["done"])
        self.assertEqual(e['status'],'proposed-not-owner-approved'); self.assertIn('not owner-approved', e['distinction'])
if __name__=="__main__": unittest.main()
