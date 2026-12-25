#!/usr/bin/env python3
"""Verify IDE-Workspace archive chunks and integrated source parity (MIG-018/019 style)."""
import hashlib,json,os,sys,tarfile,tempfile
def main(root):
 base=os.path.join(root,"migrations","consolidated","ide-workspace")
 m=json.load(open(os.path.join(base,"SOURCE_MANIFEST.json"),encoding="utf-8"))
 errors=[]; digest=hashlib.sha256(); total=0
 for ch in m["archive_chunks"]:
  p=os.path.join(base,ch["path"])
  if not os.path.isfile(p): errors.append("missing chunk "+ch["path"]); continue
  data=open(p,"rb").read(); total+=len(data)
  if len(data)!=ch["bytes"]: errors.append("chunk size mismatch "+ch["path"])
  if hashlib.sha256(data).hexdigest()!=ch["sha256"]: errors.append("chunk hash mismatch "+ch["path"])
  digest.update(data)
 if total!=m["archive_bytes"]: errors.append("archive byte count mismatch")
 if digest.hexdigest()!=m["archive_sha256"]: errors.append("reconstructed archive digest mismatch")
 if m.get("file_count")!=len(m.get("files",{})): errors.append("file_count mismatch")
 verified_archive=0; verified_integrated=0; missing=[]; mismatch=[]
 with tempfile.TemporaryDirectory() as td:
  arc=os.path.join(td,"ide.tar.gz")
  with open(arc,"wb") as out:
   for ch in m["archive_chunks"]:
    p=os.path.join(base,ch["path"])
    if os.path.isfile(p): out.write(open(p,"rb").read())
  try:
   with tarfile.open(arc,"r:gz") as tf:
    tf.extractall(td+"/src",filter="data")
   top=os.path.join(td,"src"); roots=[os.path.join(top,x) for x in os.listdir(top)]
   src=roots[0] if len(roots)==1 else top
   for rel,meta in m["files"].items():
    p=os.path.join(src,rel)
    if not os.path.isfile(p): errors.append("archive missing "+rel); continue
    if hashlib.sha256(open(p,"rb").read()).hexdigest()!=meta["sha256"]: errors.append("archive hash mismatch "+rel); continue
    verified_archive+=1
  except Exception as exc: errors.append("archive extract error: %s" % exc)
 # functional integrated tree parity for non-visual files
 for rel,meta in m["files"].items():
  if rel.startswith("references/visuals/"): continue
  p=os.path.join(root,"ide",rel)
  if not os.path.isfile(p): missing.append(rel); continue
  if hashlib.sha256(open(p,"rb").read()).hexdigest()!=meta["sha256"]: mismatch.append(rel); continue
  verified_integrated+=1
 errors += ["missing integrated "+x for x in missing[:20]] + ["integrated mismatch "+x for x in mismatch[:20]]
 print(json.dumps({"ok":not errors,"verified_archive_files":verified_archive,"verified_integrated_files":verified_integrated,"archive_digest_ok":digest.hexdigest()==m["archive_sha256"],"errors":errors[:20]}))
 return 0 if not errors else 1
if __name__=="__main__": sys.exit(main(sys.argv[1] if len(sys.argv)>1 else "."))
