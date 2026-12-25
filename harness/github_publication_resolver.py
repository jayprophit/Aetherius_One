"""Authenticated GitHub resolver adapters for cross-repo publication validation (XRP-022).

Uses stdlib urllib only. Token is read from the environment or supplied explicitly
and is never printed. Tests inject a fake fetch function.
"""
import base64
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"


class GitHubResolutionError(Exception):
    pass


class GitHubResolver:
    def __init__(self, token=None, fetch=None, api_base=API):
        self._token = token if token is not None else os.environ.get("GITHUB_TOKEN", "")
        if not self._token:
            raise GitHubResolutionError("GitHub token unavailable")
        self._fetch = fetch or self._urlopen
        self.api = api_base.rstrip("/")

    def _urlopen(self, url, headers, timeout=30):
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read()

    def get(self, path):
        headers = {"Authorization": "Bearer " + self._token,
                   "Accept": "application/vnd.github+json",
                   "User-Agent": "pi-agent-publication-resolver"}
        status, raw = self._fetch(self.api + path, headers)
        if status == 404:
            return None
        if status < 200 or status >= 300:
            raise GitHubResolutionError("GitHub API returned status %s" % status)
        try:
            return json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        except ValueError as exc:
            raise GitHubResolutionError("GitHub API returned invalid JSON: %s" % exc.__class__.__name__)

    def remote_head(self, repo, branch):
        data = self.get("/repos/%s/git/ref/heads/%s" % (repo, urllib.parse.quote(branch)))
        if not isinstance(data, dict) or not isinstance(data.get("object"), dict):
            return None
        return {"sha": data["object"].get("sha"), "ref": data.get("ref") or ("refs/heads/" + branch)}

    def commit(self, repo, sha):
        data = self.get("/repos/%s/git/commits/%s" % (repo, sha))
        if not isinstance(data, dict) or data.get("sha") != sha:
            return {"present": False, "sha": sha}
        return {"present": True, "sha": sha, "tree": (data.get("tree") or {}).get("sha")}

    def artifacts(self, required_paths):
        paths = list(required_paths)
        def resolver(repo, revision):
            out = {}
            for rel in paths:
                enc = "/".join(urllib.parse.quote(p) for p in rel.split("/"))
                data = self.get("/repos/%s/contents/%s?ref=%s" % (repo, enc, urllib.parse.quote(revision)))
                if not isinstance(data, dict) or "content" not in data:
                    raise GitHubResolutionError("artifact unavailable: %s" % rel)
                buf = base64.b64decode((data.get("content") or "").replace("\n", ""))
                out[rel] = hashlib.sha256(buf).hexdigest()
            return out
        return resolver

    def dependency(self, repo, revision):
        return self.commit(repo, revision)

    def ci(self, repo, revision):
        data = self.get("/repos/%s/actions/runs?head_sha=%s&per_page=20" %
                        (repo, urllib.parse.quote(revision)))
        runs = data.get("workflow_runs") if isinstance(data, dict) else None
        if not isinstance(runs, list) or not runs:
            raise GitHubResolutionError("no CI run found for revision")
        run = runs[0]
        if run.get("head_sha") != revision:
            raise GitHubResolutionError("CI run head_sha mismatch")
        return {"head_sha": run.get("head_sha"), "run_id": run.get("id"),
                "status": run.get("status"), "conclusion": run.get("conclusion")}

    def stage_evidence(self, paths):
        artifact = self.artifacts(paths)
        def resolver(repo, revision):
            return list(artifact(repo, revision).values())
        return resolver
