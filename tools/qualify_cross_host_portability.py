#!/usr/bin/env python3
"""Synthetic-only, digest-bound Linux-to-Windows evidence handoff.

Producer runs the actual controlled local test process and exports an encrypted
fixture artifact. Consumer imports on another runner, checks source identity,
the prior manifest receipt from the producer job output, exact file bytes and
process receipt, and exercises negative controls. A per-run fixture-only
passphrase is derived from public run metadata; NEVER use this tool for real
data or as a proof of confidential credential transfer or independent review.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import vault
from harness.implementation_executor import replay_completed_execution
from harness.local_json_state import canonical

MANIFEST_SCHEMA = "aetherius.synthetic-portability-transfer/v2"
REPORT_SCHEMA = "aetherius.synthetic-cross-host-portability-report/v2"
IDENTITY_KEYS = {"commit", "archive_sha256", "run_id", "run_attempt"}
ROLES = {"journal": "checkpoints", "raw_response": "raw", "record": "records"}
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def identity(env):
    value = {"commit": env["GITHUB_SHA"], "archive_sha256": env["SOURCE_ARCHIVE_SHA"],
             "run_id": env["GITHUB_RUN_ID"], "run_attempt": env["GITHUB_RUN_ATTEMPT"]}
    require(re.fullmatch(r"[0-9a-f]{64}", value["commit"]) and
            re.fullmatch(r"[0-9a-f]{64}", value["archive_sha256"]) and
            all(re.fullmatch(r"[1-9][0-9]{0,19}", value[k]) for k in ("run_id", "run_attempt")),
            "invalid exact workflow identity")
    return value


def fixture_phrase(workflow):
    # Synthetic only, derived from public metadata; no actual credentials.
    return "synthetic-nonsecret-" + hashlib.sha256(canonical(workflow)).hexdigest()


def artifact_paths(task):
    require(isinstance(task, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", task),
            "invalid fixture task")
    return {role: directory + "/" + task + (".jsonl" if role == "journal" else ".json")
            for role, directory in ROLES.items()}


def hashes(store, task):
    return {role: sha((store / path).read_bytes()) for role, path in artifact_paths(task).items()}


def produce(out, workflow):
    require(platform.system() == "Linux", "producer must be Linux")
    from harness.tests.test_authoritative_process_receipt import AuthoritativeProcessReceiptTests
    out = Path(out)
    out.mkdir()  # fresh directory only
    fixture = AuthoritativeProcessReceiptTests(methodName="test_actual_success_is_bound_to_raw_result_and_replay")
    try:
        fixture.setUp()
        fixture.patch("VALUE = 1", "VALUE = 2")
        rc, observed = fixture.apply("run_tests", {"target": "tests/test_app.py"})
        require(rc == 0, "fixture process failed")
        receipt = observed["observation"]["observation"]["process_receipt"]
        require(receipt["passed"] is True and receipt["process_returncode"] == 0, "fixture process did not pass")
        rc, finished = fixture.cli("finish", fixture.state, fixture.payload({"summary": "synthetic portable process"}))
        require(rc == 0, "fixture finish failed")
        output = finished["summary"]["output_digest"]
        replay = replay_completed_execution(fixture.store, fixture.task_id)
        require(replay["output_digest"] == output and replay["read_only"] is True and
                [x["receipt_digest"] for x in replay["process_receipts"]] == [receipt["receipt_digest"]],
                "fixture replay mismatch")
        # Exercise the actual selective exporter, against a source with
        # unrelated synthetic state. Never upload a whole-programme snapshot.
        (fixture.store / "state").mkdir(exist_ok=True)
        (fixture.store / "state" / "unrelated.json").write_text('{"fixture_only":true}', encoding="utf-8")
        phrase = fixture_phrase(workflow)
        exported = subprocess.run([sys.executable, str(ROOT / "tools/export_portable_evidence.py"),
                                   str(fixture.store), str(out / "fixture.a1bk"), fixture.task_id, output],
                                  input=phrase + "\n", text=True, capture_output=True, timeout=45)
        require(phrase not in exported.stdout + exported.stderr, "synthetic passphrase unexpectedly emitted")
        require(exported.returncode == 0, "selective exporter failed")
        export = json.loads(exported.stdout)["export"]
        require(export["roundtrip_verified"] is True and export["other_state_exported"] is False and
                export["artifact_count"] == 3 and export["artifact_sha256"] == hashes(fixture.store, fixture.task_id)
                and export["process_receipt_digests"] == [receipt["receipt_digest"]],
                "selective export differs from observed fixture")
        manifest = {"schema": MANIFEST_SCHEMA, "workflow": workflow,
                    "producer_platform": platform.system(), "fixture_only": True,
                    "task_id": fixture.task_id, "archive_digest": export["archive_digest"],
                    "output_digest": output, "artifact_sha256": export["artifact_sha256"],
                    "process_receipt_digests": [receipt["receipt_digest"]],
                    "export_digest": export["export_digest"], "archive_member_count": 3}
        (out / "manifest.json").write_bytes(canonical(manifest))
        return sha(canonical(manifest))
    finally:
        fixture.doCleanups()


def checked_manifest(transfer, expected_digest, workflow):
    require(isinstance(expected_digest, str) and DIGEST.fullmatch(expected_digest), "prior manifest receipt required")
    data = (transfer / "manifest.json").read_bytes()
    require(len(data) <= 16384 and sha(data) == expected_digest, "transfer manifest receipt mismatch")
    m = json.loads(data)
    require(canonical(m) == data and set(m) == {"schema", "workflow", "producer_platform", "fixture_only",
            "task_id", "archive_digest", "output_digest", "artifact_sha256", "process_receipt_digests",
            "export_digest", "archive_member_count"},
            "manifest schema differs")
    require(m["schema"] == MANIFEST_SCHEMA and m["workflow"] == workflow and
            m["fixture_only"] is True and m["producer_platform"] == "Linux", "manifest identity differs")
    artifact_paths(m["task_id"])
    require(type(m["archive_member_count"]) is int and m["archive_member_count"] == 3 and
            set(m["artifact_sha256"]) == set(ROLES) and len(m["process_receipt_digests"]) == 1 and
            all(isinstance(d, str) and DIGEST.fullmatch(d) for d in
                [m["archive_digest"], m["output_digest"], m["export_digest"], *m["artifact_sha256"].values(), *m["process_receipt_digests"]]),
            "manifest digest fields invalid")
    require(set(p.name for p in transfer.iterdir()) == {"fixture.a1bk", "manifest.json"},
            "unexpected transfer artifact member")
    archive = transfer / "fixture.a1bk"
    require(archive.is_file() and archive.stat().st_size <= vault.MAX_CONTAINER + 1024 and
            sha(archive.read_bytes()) == m["archive_digest"], "transfer archive receipt mismatch")
    return m


def consume(transfer, expected_digest, workflow, *, same_host_rehearsal=False):
    consumer = platform.system()
    require(consumer == ("Linux" if same_host_rehearsal else "Windows"), "unexpected consumer platform")
    transfer = Path(transfer).resolve()
    m = checked_manifest(transfer, expected_digest, workflow)
    phrase = fixture_phrase(workflow)
    task = m["task_id"]
    archive = transfer / "fixture.a1bk"
    require(vault.verify_archive(archive, phrase)["verified_files"] == m["archive_member_count"],
            "archive contains unexpected additional members")

    def cli(destination, output=m["output_digest"], source=archive, digest=m["archive_digest"]):
        proc = subprocess.run([sys.executable, str(ROOT / "tools/portable_evidence.py"),
                               str(source), str(destination), task, digest, output],
                              input=phrase + "\n", text=True, capture_output=True, timeout=45)
        require(phrase not in proc.stdout + proc.stderr, "synthetic passphrase unexpectedly emitted")
        return proc.returncode, json.loads(proc.stdout)

    with tempfile.TemporaryDirectory(prefix="a1-cross-host-consumer-") as tmp:
        root = Path(tmp).resolve()
        dest = root / "portable"
        rc, out = cli(dest)
        require(rc == 0 and out["ok"] is True, "portable CLI import failed")
        report = out["import"]
        require(report["fresh_destination_verified"] is True and report["artifact_count"] == 3 and
                report["live_state_imported"] is False and report["tools_reexecuted"] is False and
                report["independent_acceptance"] is False and report["archive_digest"] == m["archive_digest"] and
                report["output_digest"] == m["output_digest"] and
                report["artifact_sha256"] == m["artifact_sha256"] and
                report["process_receipt_digests"] == m["process_receipt_digests"],
                "import report differs from trusted producer manifest")
        require(hashes(dest, task) == m["artifact_sha256"] and
                {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()} ==
                set(artifact_paths(task).values()), "portable evidence bytes or scope mismatch")
        replay = subprocess.run([sys.executable, str(ROOT / "tools/live_implementation_cli.py"),
                                  "replay", str(dest), task, m["output_digest"]],
                                 text=True, capture_output=True, timeout=45)
        require(replay.returncode == 0, "operator replay failed")
        result = json.loads(replay.stdout)["replay"]
        require(result["read_only"] is True and result["independent_acceptance"] is False and
                result["output_digest"] == m["output_digest"] and
                [p["receipt_digest"] for p in result["process_receipts"]] == m["process_receipt_digests"] and
                all(p["passed"] is True and p["process_returncode"] == 0 for p in result["process_receipts"]),
                "portable operator replay receipt mismatch")
        wrong_dest = root / "wrong-output"
        rc, invalid = cli(wrong_dest, output="sha256:" + "0"*64)
        require(rc != 0 and not invalid["ok"] and not wrong_dest.exists(), "wrong output receipt accepted")
        rc, duplicate = cli(dest)
        require(rc != 0 and not duplicate["ok"] and hashes(dest, task) == m["artifact_sha256"],
                "existing destination modified")
        bad = root / "altered.a1bk"
        raw = archive.read_bytes()
        bad.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        bad_dest = root / "bad"
        rc, invalid = cli(bad_dest, source=bad, digest=sha(bad.read_bytes()))
        require(rc != 0 and not invalid["ok"] and not bad_dest.exists(), "reauthenticated tampered archive accepted")
    evidence = {"schema": REPORT_SCHEMA, "workflow": workflow, "fixture_only": True,
                "qualification_scope": "same-host-linux-rehearsal" if same_host_rehearsal else "linux-to-windows-hosted-artifact",
                "producer_platform": m["producer_platform"], "consumer_platform": consumer,
                "manifest_digest": expected_digest, "archive_digest": m["archive_digest"],
                "output_digest": m["output_digest"], "artifact_sha256": m["artifact_sha256"],
                "process_receipt_digests": m["process_receipt_digests"],
                "export_digest": m["export_digest"], "archive_member_count": m["archive_member_count"],
                "checks": {"trusted_manifest": True, "exact_archive": True, "selective_export": True, "selective_import": True,
                           "exact_evidence_bytes": True, "operator_replay": True,
                           "process_receipt_preserved": True, "wrong_output_refused": True,
                           "existing_destination_unchanged": True, "tampered_archive_refused": True},
                "independent_acceptance": False}
    evidence["report_digest"] = sha(canonical(evidence))
    return evidence


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    workflow = identity(os.environ)
    if len(argv) == 2 and argv[0] == "produce":
        print(produce(argv[1], workflow))
    elif len(argv) == 4 and argv[0] == "consume":
        report = consume(argv[1], argv[2], workflow)
        Path(argv[3]).write_bytes(canonical(report))
        print("Synthetic cross-host portability checks passed:", len(report["checks"]))
    else:
        raise SystemExit("produce OUT or consume TRANSFER EXPECTED_MANIFEST_DIGEST REPORT")


if __name__ == "__main__":
    main()
