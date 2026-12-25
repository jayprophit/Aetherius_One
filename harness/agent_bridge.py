"""Round 23 Agent Bridge compatibility module.

Core implementation lives in ``harness/workers.py`` so there is one worker/contract authority.
This module re-exports the bridge, registry, contract and capability entry points for callers
that address the Agent Bridge by name.
"""
from .workers import (AgentBridge, WorkerRegistry, WorkerError, WorkerDisabled,
                      WorkerContractError, WorkerAuthorizationError, WorkerStateError,
                      WORKER_SCHEMA, RESULT_SCHEMA, JOBS_SCHEMA,
                      build_job_spec, validate_job_spec, spec_digest, dispatch_worker,
                      capabilities)

__all__ = ["AgentBridge", "WorkerRegistry", "WorkerError", "WorkerDisabled",
           "WorkerContractError", "WorkerAuthorizationError", "WorkerStateError",
           "WORKER_SCHEMA", "RESULT_SCHEMA", "JOBS_SCHEMA", "build_job_spec",
           "validate_job_spec", "spec_digest", "dispatch_worker", "capabilities"]
