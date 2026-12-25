import base64, hashlib, importlib.util, json, os, stat, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("hv2", os.path.join(HERE, "history_restore_verify_v2.py"))
HV = importlib.util.module_from_spec(spec); spec.loader.exec_module(HV)

def sha1_blob(data): return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
def tree_sha(entries):
    raw=b"".join(("%s %s\0" % (e["mode"], e["name"])).encode()+bytes.fromhex(e["sha"]) for e in sorted(entries,key=lambda x:(x["name"]+("/" if x["mode"]=="40000" else "")).encode()))
    return hashlib.sha1(b"tree %d\0" % len(raw)+raw).hexdigest()

def write_backup(d, branch_names=("main",), mode="100644", extra_blob=None):
    files={"README.md": b"hello"}
    if extra_blob: files[extra_blob[0]]=extra_blob[1]
    blobs={}
    for data in files.values():
        s=sha1_blob(data); blobs[s]={"sha":s,"size":len(data),"encoding":"base64","content":base64.b64encode(data).decode()}
    entries=[{"path":p,"mode":mode,"type":"blob","sha":sha1_blob(data)} for p,data in files.items()]
    tsha=tree_sha([{"name":p,"mode":mode,"sha":sha1_blob(data)} for p,data in files.items()])
    trees={tsha:{"sha":tsha,"tree":entries,"truncated":False}}
    commits={"c"*40:{"sha":"c"*40,"tree":{"sha":tsha},"parents":[],"message":"init","author":{"name":"A","email":"a@b","date":"2026-01-01T00:00:00Z"},"committer":{"name":"A","email":"a@b","date":"2026-01-01T00:00:00Z"}}}
    refs=[{"ref":"refs/heads/"+b,"object":{"sha":"c"*40,"type":"commit"}} for b in branch_names]
    branches=[{"name":b,"commit":{"sha":"c"*40}} for b in branch_names]
    meta={"repository":{"full_name":"jayprophit/Test"}}
    integrity={"schema":"git-object-backup-integrity/v1","repository":"jayprophit/Test","refs":len(refs),"branches":len(branches),"commits":1,"trees":1,"blobs":len(blobs),"commit_errors":[],"tree_errors":[],"blob_errors":[],"blob_hash_verified":len(blobs),"blob_hash_failures":[]}
    for name,obj in [("repository-metadata.json",meta),("refs.json",refs),("branches.json",branches),("commits.json",commits),("trees.json",trees),("blobs.json",blobs),("integrity.json",integrity)]:
        with open(os.path.join(d,name),"w") as fh: json.dump(obj,fh)
    return d

class TestHistoryVerifierV2(unittest.TestCase):
    def test_positive_restore_and_layout(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b)
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),0)
            rep=json.load(open(os.path.join(r,"restore-report.json")))
            self.assertTrue(rep["ok"]); self.assertFalse(rep["native_git_repository"])
    def test_branch_collision_free_layout(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b, branch_names=("a/b","a__b"))
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),0)
            rep=json.load(open(os.path.join(r,"restore-report.json")))
            self.assertNotEqual(rep["branch_layout"]["a/b"], rep["branch_layout"]["a__b"])
    def test_executable_permission_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b, mode="100755")
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),0)
            layout=json.load(open(os.path.join(r,"restore-layout.json")))
            p=os.path.join(r, layout["layout"]["main"], "README.md")
            self.assertTrue(os.stat(p).st_mode & stat.S_IXUSR)
    def test_invalid_ref_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b)
            refs=json.load(open(os.path.join(b,"refs.json"))); refs[0]["ref"]="bad-ref"
            json.dump(refs,open(os.path.join(b,"refs.json"),"w"))
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),1)
    def test_integrity_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b)
            integ=json.load(open(os.path.join(b,"integrity.json"))); integ["commits"]=99
            json.dump(integ,open(os.path.join(b,"integrity.json"),"w"))
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),1)
    def test_stale_restore_dir_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b)
            r=os.path.join(d,"r"); os.makedirs(r); open(os.path.join(r,"stale.txt"),"w").write("stale")
            self.assertEqual(HV.main(b,r),1)
            self.assertTrue(os.path.exists(os.path.join(r,"stale.txt")))
    def test_symlink_entry_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b, mode="120000")
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),1)
    def test_gitlink_entry_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b)
            trees=json.load(open(os.path.join(b,"trees.json")))
            next(iter(trees.values()))["tree"].append({"path":"sub","mode":"160000","type":"commit","sha":"d"*40})
            json.dump(trees,open(os.path.join(b,"trees.json"),"w"))
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),1)
    def test_lfs_pointer_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            b=os.path.join(d,"b"); os.makedirs(b); write_backup(b, extra_blob=(".gitattributes", b"*.bin filter=lfs diff=lfs merge=lfs -text\n"))
            r=os.path.join(d,"r"); self.assertEqual(HV.main(b,r),1)

if __name__ == "__main__": unittest.main()
