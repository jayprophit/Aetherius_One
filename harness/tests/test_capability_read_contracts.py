"""Reject self-consistent but wrong discovery, planning and work-package receipts."""
import hashlib
import json
import unittest
from copy import deepcopy

from harness.capability_result_contracts import validate_capability_result, PLAN_ROLES


def digest(value):
    return "sha256:" + hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def discover(rows, truncated=False):
    return {"files": rows, "count": len(rows), "truncated": truncated,
            "tree_digest": digest([[r["path"], r["bytes"], r["sha256"]] for r in rows])}


def make_test_inventory(paths, truncated=False):
    return {"tests": paths, "count": len(paths), "truncated": truncated, "tests_digest": digest(paths)}


def package_result(package):
    d = digest(package)
    return {"work_package": package, "work_package_digest": d, "work_package_id": "wp_" + d[7:23]}


class ReadContractTests(unittest.TestCase):
    def check(self, capability, result, payload, expected):
        self.assertEqual(validate_capability_result("engineering." + capability,
                         {"ok": True, "result": result}, payload)[0], expected)

    def setUp(self):
        self.row = {"path": "src/app.py", "bytes": 4, "sha256": hashlib.sha256(b"data").hexdigest()}
        self.plan_payload = {"goal": "Implement a safe test fixture", "acceptance_criteria": ["unit tests pass"]}
        self.plan = {**self.plan_payload, "steps": [
            {"idx": i, "role": role, "action": "bounded activity", "depends_on": [] if i == 0 else [i-1]}
            for i, role in enumerate(PLAN_ROLES)]}
        self.wp_payload = {"task_id":"T1", "requirement_id":"REQ-1", "goal":"Implement a safe test fixture",
                           "repository":"owner/repo", "base_commit":"1234567",
                           "allowed_paths":["tests","src"], "acceptance_criteria":["tests pass"],
                           "capabilities":["engineering.test_execute","engineering.discover"],
                           "budget":{"max_steps":5}, "deadline_seconds":120}
        self.wp = {**self.wp_payload, "allowed_paths":["src","tests"],
                   "capabilities":["engineering.discover","engineering.test_execute"],
                   "source_runtime":"Ergynth","protocol_version":"ergynth.engineering-capability/v1"}

    def test_discover_recomputes_digest(self):
        r = discover([self.row])
        self.check("discover", r, {"max_files": 2}, True)
        self.check("discover", dict(r, tree_digest="sha256:"+"0"*64), {"max_files":2}, False)

    def test_discover_rejects_duplicate_unsafe_and_excess_rows(self):
        self.check("discover", discover([self.row, self.row]), {"max_files":2}, False)
        self.check("discover", discover([dict(self.row, path="../secret")]), {"max_files":2}, False)
        self.check("discover", discover([self.row,dict(self.row,path="src/b.py")]), {"max_files":1}, False)

    def test_discover_invalid_metadata_and_truncation(self):
        self.check("discover", discover([dict(self.row, bytes=True)]), {}, False)
        self.check("discover", discover([dict(self.row, sha256=None)]), {}, False)
        self.check("discover", discover([self.row], True), {"max_files":2}, False)
        self.check("discover", discover([dict(self.row, bytes=250001, sha256=None)]), {}, True)

    def test_test_discover_digest_duplicates_and_path_type(self):
        r=make_test_inventory(["tests/test_app.py"])
        self.check("test_discover",r,{},True)
        self.check("test_discover",dict(r,tests_digest="sha256:"+"0"*64),{},False)
        self.check("test_discover",make_test_inventory(["tests/test_app.py"]*2),{},False)
        self.check("test_discover",make_test_inventory(["../test_app.py"]),{},False)
        self.check("test_discover",make_test_inventory(["src/app.py"]),{},False)

    def test_plan_goal_and_criteria_not_replaceable(self):
        self.check("plan",{"plan":self.plan,"plan_digest":digest(self.plan)},self.plan_payload,True)
        for change in ({"goal":"A different plan"}, {"acceptance_criteria":["skip tests"]}):
            r=dict(self.plan,**change)
            self.check("plan",{"plan":r,"plan_digest":digest(r)},self.plan_payload,False)

    def test_plan_dependency_order_is_required(self):
        r=deepcopy(self.plan)
        r["steps"][2]["depends_on"]=[3]
        self.check("plan",{"plan":r,"plan_digest":digest(r)},self.plan_payload,False)

    def test_work_package_canonical_content_id_and_digest(self):
        r=package_result(self.wp)
        self.check("work_package",r,self.wp_payload,True)
        self.check("work_package",dict(r,work_package_digest="sha256:"+"0"*64),self.wp_payload,False)
        self.check("work_package",dict(r,work_package_id="wp_"+"0"*16),self.wp_payload,False)

    def test_work_package_rejects_changed_authority_even_if_redigested(self):
        for change in ({"task_id":"T2"},{"repository":"other/repo"},{"allowed_paths":["src","secret"]},
                       {"budget":{"max_steps":50}},{"capabilities":["engineering.implement"]},
                       {"deadline_seconds":3600}):
            with self.subTest(change=change):
                self.check("work_package",package_result(dict(self.wp,**change)),self.wp_payload,False)

    def test_work_package_requires_embedded_bound_payload(self):
        self.check("work_package",{"work_package_id":"wp_"+"a"*16,"work_package_digest":"sha256:"+"a"*64},
                   self.wp_payload,False)


if __name__ == "__main__":
    unittest.main()
