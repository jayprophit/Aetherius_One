"""Deterministic permission gate. Evaluated OUTSIDE any model loop.

Rules
- policy.json is the single source of truth: agents have a level L0..L7; actions have a
  minimum level; some actions additionally require owner approval.
- This module exposes no function that mutates the policy. Agents cannot raise their own
  level (there is simply no code path).
- write_file() refuses any path inside the policy directory (the "authority plane").
States: policy levels L0 disabled, L1 read-only, L2 assisted (propose), L3 session-authorised,
L4 task-authorised, L5 standing authorisation, L6 bounded autonomy, L7 owner administration.
"""
import json, os

class PolicyError(Exception): pass
class PolicyDenied(PolicyError): pass
class PolicyPathError(PolicyError): pass

DEFAULT_POLICY = {
    "schema": 1,
    "levels": {"L0": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4, "L5": 5, "L6": 6, "L7": 7},
    "agents": {"genesis": "L6", "reviewer": "L4", "researcher": "L1", "engineer": "L3", "security": "L1"},
    "reviewers": ["reviewer"],
    "actions": {
        "read_file": 1, "propose_plan": 2, "write_file": 3, "run_tests": 3,
        "git_commit_local": 3, "git_push": 5, "send_message": 5, "spend_money": 7, "change_policy": 7,
    },
    "needs_owner_approval": ["git_push", "send_message", "spend_money", "change_policy"],
}

class Policy:
    def __init__(self, root, policy=None):
        self.dir = os.path.join(os.path.abspath(root), "policy")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "policy.json")
        if not os.path.exists(self.path):
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(policy or DEFAULT_POLICY, f, indent=2, sort_keys=True)
        with open(self.path, "r", encoding="utf-8") as f:
            self.data = json.load(f)

    def reload(self):
        with open(self.path, "r", encoding="utf-8") as f:
            self.data = json.load(f)
        return self.data

    def level_of(self, agent):
        v = self.data.get("agents", {}).get(agent)
        if v is None:
            return 0
        if isinstance(v, int):
            return v
        return int(self.data.get("levels", {}).get(v, v if isinstance(v, int) else 0) or 0)

    def check(self, agent, action):
        """Return 'allow' | 'needs_approval' | 'deny' — never executes anything."""
        need = self.data.get("actions", {}).get(action)
        if need is None:
            return "deny"  # unknown action: denied by default
        if self.level_of(agent) < int(need):
            return "deny"
        if action in self.data.get("needs_owner_approval", []):
            return "needs_approval"
        return "allow"

    def guard_write(self, path):
        """Refuse writes inside the policy/authority directory (and harness code). Resolves
        symlinks (realpath) so a symlink pointing into the authority plane is also rejected."""
        ap = os.path.abspath(path)
        rp = os.path.realpath(ap)
        pd = os.path.abspath(self.dir)
        rpd = os.path.realpath(pd)
        for cand in (ap, rp):
            if cand == pd or cand.startswith(pd + os.sep) or cand == rpd or cand.startswith(rpd + os.sep):
                raise PolicyPathError("agents may not modify the authority plane: %s" % path)
        return ap

    def is_reviewer(self, agent):
        """Registered reviewers only (authenticated by the caller's identity layer; see report)."""
        return agent in (self.data.get("reviewers") or [])
