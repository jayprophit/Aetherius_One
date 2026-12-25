#!/usr/bin/env python3
"""Verify Pi-Agent archive/manifest and integrated path parity for Aetherius_One."""
import hashlib, json, os, sys, tarfile, tempfile

def sha256(path):
    h=hashlib.sha256()
    with open(path,"rb") as fh:
        for chunk in iter(lambda: fh.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()

def main(root):
    base=os.path.join(root,"migrations","consolidated","pi-agent")
    manifest=json.load(open(os.path.join(base,"SOURCE_MANIFEST.json"),encoding="utf-8"))
    errors=[]; archive=os.path.join(base,manifest["archive_file"])
    if not os.path.isfile(archive): errors.append("archive missing")
    elif sha256(archive)!=manifest["archive_sha256"]: errors.append("archive sha256 mismatch")
    if manifest.get("file_count")!=len(manifest.get("files",{})): errors.append("file_count mismatch")
    if errors:
        print(json.dumps({"ok":False,"errors":errors})); return 1
    verified_archive=0; verified_integrated=0; missing_integrated=[]; mismatch_integrated=[]
    with tempfile.TemporaryDirectory() as td:
        with tarfile.open(archive,"r:gz") as tf:
            tf.extractall(td, filter="data")
        roots=[os.path.join(td,d) for d in os.listdir(td)]
        src=roots[0] if len(roots)==1 else td
        for rel,meta in manifest["files"].items():
            fp=os.path.join(src,rel)
            if not os.path.isfile(fp): errors.append("archive missing file "+rel); continue
            if sha256(fp)!=meta["sha256"]: errors.append("archive hash mismatch "+rel); continue
            verified_archive+=1
        # integrated parity for paths we copied into repository root
        # Exact parity for migrated functional paths. Workflow files under .github/workflows/
        # are intentionally adapted in Aetherius_One for SHA-256 repository runner compatibility;
        # their presence is verified but their bytes are allowed to differ from source.
        # Destination-authoritative updates allowed without invalidating source archive provenance:
        # registry/CROSS_REPO_PROGRAMME.json and its test are updated in Aetherius_One to the
        # six-repository architecture. All other migrated functional paths require exact parity.
        destination_updated = {"registry/CROSS_REPO_PROGRAMME.json", "harness/tests/test_cross_repo_programme.py"}
        for prefix in ("harness/","registry/","agents/","extensions/","skills/","web/","departments/","research/","second-brain/"):
            for rel,meta in manifest["files"].items():
                if not rel.startswith(prefix): continue
                fp=os.path.join(root,rel)
                if not os.path.isfile(fp): missing_integrated.append(rel); continue
                if rel in destination_updated:
                    verified_integrated+=1; continue
                if sha256(fp)!=meta["sha256"]: mismatch_integrated.append(rel); continue
                verified_integrated+=1
        for rel in manifest["files"]:
            if rel.startswith(".github/workflows/"):
                fp=os.path.join(root,rel)
                if not os.path.isfile(fp): missing_integrated.append(rel)
                else: verified_integrated+=1
        for f in ("pyproject.toml","gen_packages_v3.py","AGENTS.md","LICENSE","SECURITY.md","GOVERNANCE_AND_COMPLIANCE.md","DECENTRALISED_DATA_POLICY.md","ONBOARDING_AND_NETWORK_ID.md"):
            if f in manifest["files"]:
                fp=os.path.join(root,f)
                if not os.path.isfile(fp): missing_integrated.append(f)
                elif sha256(fp)!=manifest["files"][f]["sha256"]: mismatch_integrated.append(f)
                else: verified_integrated+=1
    errors += ["missing integrated file "+x for x in missing_integrated[:20]]
    errors += ["integrated hash mismatch "+x for x in mismatch_integrated[:20]]
    print(json.dumps({"ok":not errors,"verified_archive_files":verified_archive,"verified_integrated_files":verified_integrated,"missing_integrated":len(missing_integrated),"mismatch_integrated":len(mismatch_integrated),"errors":errors[:20]}))
    return 0 if not errors else 1

if __name__=="__main__": sys.exit(main(sys.argv[1] if len(sys.argv)>1 else "."))
