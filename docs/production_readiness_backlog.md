# Production Readiness Backlog

## P0

- keep real business action execution disabled
- keep approval gates mandatory before simulation
- ensure sandbox failures fail closed
- prevent custom function registration without validation and sandbox execution
- run golden eval in CI

## P1

- containerized custom function worker
- persistent custom function registry database
- RBAC
- tenant/workspace isolation
- audit database
- secrets management
- prompt/input/output hashing
- PII redaction and web-query sanitization

## P2

- evaluation dashboard
- cost and latency monitoring
- multi-dataset benchmarks
- UI approval workflow
- custom function versioning and rollback
- human feedback loop
- production incident response and recovery procedures

## Explicitly Deferred

- real RPA connector integration
- ERP, email, or database execution
- production business side effects

These remain outside the current product boundary. Reconsider them only after
authentication, authorization, durable audit, tenant isolation, and an
independent production safety review exist.
