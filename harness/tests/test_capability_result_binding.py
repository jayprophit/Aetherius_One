"""Adversarial checks for effect/identity binding, independently of transport success."""
import hashlib
import json
import unittest

from harness.capability_result_contracts import validate_capability_result


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def canon(value):
    return "sha256:" + sha(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False))


def envelope(result):
    return {"ok": True, "result": result}


class ResultBindingTests(unittest.TestCase):
    def setUp(self):
        self.edit = {"edits": [{"path": "src/a.py", "content": "new\n"}], "allowed_paths": ["src"]}
        self.row = {"path": "src/a.py", "existed": True,
                    "before_sha256": sha("old\n"), "after_sha256": sha("new\n")}
        self.cp_payload = {"task_id": "T1", "note": "snapshot", "files": ["src/a.py"]}
        self.cp = {"schema": "ergynth.engineering-checkpoint/v1", "checkpoint_id": "cp_T1_20260101T000000Z",
                   "task_id": "T1", "note": "snapshot", "file_digests": {"src/a.py": sha("new\n")},
                   "agent_id": "worker", "created_at": "2026-01-01T00:00:00Z"}

    def check(self, capability, result, payload, expected):
        self.assertEqual(validate_capability_result("engineering." + capability, envelope(result), payload)[0], expected)

    def edit_result(self, rows):
        return {"changed": rows, "files_changed": len(rows),
                "diff_digest": canon([[r["path"], r["before_sha256"], r["after_sha256"]] for r in rows])}

    def checkpoint(self, body):
        return {"checkpoint": dict(body, digest=canon(body))}

    def test_source_read_path_and_content_bound(self):
        r = {"path": "src/a.py", "content": "new\n", "bytes": 4, "sha256": sha("new\n"), "truncated": False}
        self.check("source_read", r, {"path": "src/a.py"}, True)
        self.check("source_read", r, {"path": "src/other.py"}, False)
        self.check("source_read", r, {"path": "src/a.py", "max_bytes": 1}, False)
        self.check("source_read", dict(r, bytes=True), {"path": "src/a.py"}, False)

    def test_edit_wrong_path_even_with_valid_digest(self):
        self.check("implement", self.edit_result([self.row]), self.edit, True)
        self.check("implement", self.edit_result([dict(self.row, path="src/other.py")]), self.edit, False)

    def test_edit_wrong_digest_and_requested_content(self):
        r = self.edit_result([self.row])
        self.check("implement", dict(r, diff_digest="sha256:" + "0" * 64), self.edit, False)
        self.check("implement", self.edit_result([dict(self.row, after_sha256=sha("wrong"))]), self.edit, False)
        self.check("implement", dict(r, files_changed=True), self.edit, False)

    def test_edit_duplicate_and_invalid_digest(self):
        self.check("implement", self.edit_result([self.row, self.row]), self.edit, False)
        self.check("implement", self.edit_result([dict(self.row, before_sha256="bad")]), self.edit, False)
        self.check("implement", self.edit_result([dict(self.row, existed=False)]), self.edit, False)

    def test_checkpoint_task_and_digest_bound(self):
        self.check("checkpoint", self.checkpoint(self.cp), self.cp_payload, True)
        self.check("checkpoint", self.checkpoint(dict(self.cp, task_id="T2")), self.cp_payload, False)
        r = self.checkpoint(self.cp)
        r["checkpoint"]["note"] = "tampered"
        self.check("checkpoint", r, self.cp_payload, False)

    def test_checkpoint_requested_file_and_note_bound(self):
        self.check("checkpoint", self.checkpoint(dict(self.cp, file_digests={})), self.cp_payload, False)
        self.check("checkpoint", self.checkpoint(dict(self.cp, note="different")), self.cp_payload, False)
        self.check("checkpoint", self.checkpoint(dict(self.cp, file_digests={"src/a.py": "bad"})), self.cp_payload, False)


if __name__ == "__main__":
    unittest.main()
