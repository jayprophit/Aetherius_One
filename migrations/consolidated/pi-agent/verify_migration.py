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
    with open(os.path.join(base,"DESTINATION_EVOLUTION.json"),encoding="utf-8") as f:
        evolution=json.load(f)
    if evolution.get("schema")!="aetherius.pi-agent-destination-evolution/v1" or not isinstance(evolution.get("entries"),dict):
        print(json.dumps({"ok":False,"errors":["destination evolution ledger invalid"]})); return 1
    declared=evolution["entries"]
    verified_archive=0; verified_integrated=0; verified_evolved=[]; missing_integrated=[]; mismatch_integrated=[]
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
        # Preserve source parity separately from exact declared evolved bytes.
        prefixes=("harness/","registry/","agents/","extensions/","skills/","web/","departments/","research/","second-brain/",".github/workflows/")
        fixed=("pyproject.toml","gen_packages_v3.py","AGENTS.md","LICENSE","SECURITY.md","GOVERNANCE_AND_COMPLIANCE.md","DECENTRALISED_DATA_POLICY.md","ONBOARDING_AND_NETWORK_ID.md")
        integrated={rel:meta for rel,meta in manifest["files"].items() if rel.startswith(prefixes) or rel in fixed}
        for rel,meta in integrated.items():
            fp=os.path.join(root,rel)
            if not os.path.isfile(fp): missing_integrated.append(rel); continue
            actual=sha256(fp)
            if actual==meta["sha256"]:
                verified_integrated+=1
                if rel in declared: errors.append("stale evolution entry "+rel)
                continue
            entry=declared.get(rel)
            if (isinstance(entry,dict) and entry.get("source_sha256")==meta["sha256"]
                    and entry.get("destination_sha256")==actual
                    and isinstance(entry.get("destination_snapshot"),str)
                    and isinstance(entry.get("disposition"),str) and entry["disposition"]):
                verified_evolved.append(rel)
            else:
                mismatch_integrated.append(rel)
        for rel in set(declared)-set(integrated):
            errors.append("unknown evolution entry "+rel)
    errors += ["missing integrated file "+x for x in missing_integrated[:20]]
    errors += ["integrated hash mismatch "+x for x in mismatch_integrated[:20]]
    print(json.dumps({"ok":not errors,"verified_archive_files":verified_archive,"verified_integrated_files":verified_integrated,"verified_evolved_files":len(verified_evolved),"evolved_paths":verified_evolved,"missing_integrated":len(missing_integrated),"mismatch_integrated":len(mismatch_integrated),"errors":errors[:20]}))
    return 0 if not errors else 1

if __name__=="__main__": sys.exit(main(sys.argv[1] if len(sys.argv)>1 else "."))
