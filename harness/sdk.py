"""High-level Python SDK facade over the Aetherius harness (installable package surface)."""
import os
from .tasks import TaskBoard
from .approvals import Approvals
from .budgets import BudgetService
from .projects import ProjectRegistry
from .workflow import WorkflowEngine
from .workers import AgentBridge
from .agent_runtime import AgentRuntime, MessageBus
from .observability import Tracer
from .memory import MemoryStore
from .queue import DurableQueue

class AetheriusSDK:
    def __init__(self, workspace, state_root):
        self.workspace = os.path.abspath(workspace); self.state_root = os.path.abspath(state_root)
        os.makedirs(self.state_root, exist_ok=True)
        self.projects = ProjectRegistry(self.state_root)
        self.tasks = TaskBoard(self.state_root)
        self.approvals = Approvals(self.state_root)
        self.budget = BudgetService(self.state_root)
        self.workflows = WorkflowEngine(self.workspace, self.state_root)
        self.bridge = AgentBridge(self.workspace, self.state_root, budget=self.budget, approvals=self.approvals)
        self.tracer = Tracer("aetherius-sdk")
    def memory(self, name="memory.sqlite"):
        return MemoryStore(os.path.join(self.state_root, name))
    def queue(self, name="queue.json"):
        return DurableQueue(os.path.join(self.state_root, name))
    def agent(self, model_fn, tools=None, guardrails=None):
        return AgentRuntime(model_fn, tools=tools, guardrails=guardrails,
                            bus=MessageBus(os.path.join(self.state_root, "messages.json")))
