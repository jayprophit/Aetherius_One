"""Authenticated visual-studio service handler for browser-to-harness execution.

This module is a transport-neutral request dispatcher. It can be mounted behind an HTTP API
(including the Aetherius ONE service layer) without starting a server in the iPad environment.
It delegates validation and execution to the authoritative VisualExecutionEngine.
"""
from __future__ import annotations

from typing import Any, Callable
import inspect

try:
    from . import visual_studio as vs
except ImportError:  # direct test import
    import visual_studio as vs


class VisualServiceError(ValueError):
    pass


class VisualExecutionService:
    def __init__(self, engine_factory: Callable[[], vs.VisualExecutionEngine],
                 identity_verifier: Callable[[str, Any], bool]):
        if not callable(engine_factory) or not callable(identity_verifier):
            raise VisualServiceError("engine_factory and identity_verifier callables required")
        self.engine_factory = engine_factory
        self.identity_verifier = identity_verifier

    def _engine_for(self, actor: str):
        """Create an engine bound to the authenticated actor (VS-F028)."""
        try:
            sig = inspect.signature(self.engine_factory)
            accepts_actor = len([p for p in sig.parameters.values()
                                 if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD,
                                               p.KEYWORD_ONLY)]) > 0
        except (TypeError, ValueError):
            accepts_actor = False
        if accepts_actor:
            engine = self.engine_factory(actor)
        else:
            engine = self.engine_factory()
        if getattr(engine, "agent", None) != actor:
            raise vs.VisualPermissionDenied("engine identity does not match authenticated actor")
        return engine

    def dispatch(self, method: str, path: str, body: dict | None, actor: str,
                 actor_proof: Any) -> dict:
        if not isinstance(method, str) or method.upper() != "POST":
            return {"ok": False, "error": "method_not_allowed"}
        if not isinstance(actor, str) or not actor:
            return {"ok": False, "error": "actor_required"}
        try:
            authenticated = self.identity_verifier(actor, actor_proof) is True
        except Exception:
            authenticated = False
        if not authenticated:
            return {"ok": False, "error": "authentication_failed"}
        if not isinstance(body, dict):
            return {"ok": False, "error": "body_must_be_object"}
        graph = body.get("graph")
        if not isinstance(graph, dict):
            return {"ok": False, "error": "graph_required"}
        try:
            engine = self._engine_for(actor)
            if path == "/api/visual/validate":
                plan = vs.validate_graph(graph, engine.registry,
                                         max_feedback_iterations=engine.max_feedback_iterations,
                                         max_nodes=engine.max_nodes, max_edges=engine.max_edges,
                                         max_graph_bytes=engine.max_graph_bytes)
                return {"ok": True, "order": plan["order"],
                        "feedback_edges": [e["id"] for e in plan["feedback_edges"]]}
            if path == "/api/visual/execute":
                resume = body.get("resume", False)
                if type(resume) is not bool:
                    return {"ok": False, "error": "resume_must_be_boolean"}
                result = engine.execute(
                    graph, actor_proof=actor_proof,
                    variables=body.get("variables"),
                    approval_ids=body.get("approval_ids"),
                    execution_id=body.get("execution_id"),
                    resume=resume)
                return {"ok": True, "result": result}
            return {"ok": False, "error": "not_found"}
        except vs.VisualStudioError as e:
            return {"ok": False, "error": "visual_request_rejected"}
        except Exception as e:  # fail closed without leaking internals
            return {"ok": False, "error": "internal_error"}
