"""Transactional authority bridge between Requirements engine and canonical budget/execution state.

Uses existing BudgetService/JsonExecutionStore (no separate financial counter). Programme state
keeps requirement lifecycle only; budget reservations/settlements live in canonical store.
"""
from .budgets import BudgetService, BudgetError

class AuthorityError(Exception): pass

class RequirementsAuthority:
    def __init__(self, state_root, owner_key=None):
        self.state_root = state_root
        self.budget = BudgetService(state_root, owner_key=owner_key)
    def check_emergency_stop(self):
        if self.budget.status().get("emergency_stop"):
            raise AuthorityError("canonical emergency stop active")
        return True
    def reserve(self, project, task, agent="requirements-engine", estimate=256):
        self.check_emergency_stop()
        try:
            return self.budget.reserve(agent, task, project, int(estimate))
        except BudgetError as e:
            raise AuthorityError("budget reservation refused: %s" % e)
    def settle(self, reservation_id, tokens=0):
        if not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 0:
            raise AuthorityError("tokens must be non-negative int")
        try:
            return self.budget.reconcile(reservation_id, tokens)
        except BudgetError as e:
            raise AuthorityError("budget settlement refused: %s" % e)
    def release_unused(self, reservation_id, reason="cancelled"):
        try:
            return self.budget.release_unused(reservation_id, reason=reason)
        except BudgetError as e:
            raise AuthorityError("budget release refused: %s" % e)
    def status(self):
        return self.budget.status()
