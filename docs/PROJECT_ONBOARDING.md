# Existing-project read-only onboarding checklist

No private repository is made public, modified, executed or transmitted. Imported source remains blocked from in-process execution until an enforceable isolated worker exists.

For each permanent registry entry:

1. Owner confirms the repository/snapshot reference and access mode.
2. Record the exact source revision and canonical authorised local snapshot root.
3. Confirm licence, confidentiality and provider-transmission restrictions.
4. Run `project.assess` only; verify source digest unchanged.
5. Review excluded/sensitive files and redaction output.
6. Crosswalk INF/CAP/PAT requirements to implementation paths, static tests, independent evidence and blockers.
7. Owner selects a bounded task; external execution remains denied.
8. Establish acceptance criteria, budget ceiling and rollback/handover requirements.
9. Only after independent review: approve an isolated execution adapter and provider policy.

| Project ID | Project | Repository/snapshot | Next onboarding action |
|---|---|---|---|
| PROJ-PI-AGENT | Pi-Agent / Aetherius ONE | Confirmed: `jayprophit/Pi-Agent` | Continue exact-revision read-only assessment; review proposal below |
| PROJ-AETHERIUS-OS | Aetherius OS | Pending verification | Owner confirms authorised snapshot/repository and confidentiality policy |
| PROJ-GENESIS | Genesis | Pending verification | Owner confirms authorised snapshot/repository and confidentiality policy |
| PROJ-GENESIS-MODEL | Genesis Model | Pending verification | Confirm whether separate repository/snapshot and model-data restrictions |
| PROJ-GENESIS-WORLD | Genesis World | Pending verification | Owner confirms authorised snapshot/repository |
| PROJ-AGENT-BRIDGE | Agent Bridge / Universal Bridge | Pending verification | Confirm which repository/repositories map to this permanent ID |
| PROJ-IDE-WORKSPACE | IDE Workspace | Pending verification | Confirm authorised snapshot and whether mobile-agent archive is separate evidence |

## First practical development-task proposal (owner review required)

**Project:** PROJ-PI-AGENT  
**Proposal:** Complete the provider-budget integration gate under mocked transport: formalise a reservation service boundary usable by the TypeScript gateway without exposing owner credentials, then independently verify that every real transport invocation is refused without a durable reservation.  
**Why first:** it is bounded, directly addresses the remaining blocker before live DeepSeek use, and does not require importing or executing private external-project code.  
**Allowed:** mocked transports, local state, tests, documentation.  
**Not allowed:** live provider request, paid call, private-source transmission, publishing, main modification, or owner-auth simulation.
