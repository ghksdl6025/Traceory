# FastAPI App Backend

Start the API:

```bash
python -m uvicorn process_app.main:app --reload
```

OpenAPI docs:

```text
http://localhost:8000/docs
```

## Upload And Profile Flow

1. `POST /api/logs/upload`
2. `GET /api/logs/{log_id}`
3. `GET /api/logs/{log_id}/preview`
4. `GET /api/logs/{log_id}/profile`
5. `POST /api/logs/{log_id}/column-mapping`

Uploads are local files only. The app currently accepts `.csv`, enforces a max upload size, sanitizes filenames, and stores files under `data/uploads/`.

## Runtime Flow

Synchronous:

```http
POST /api/runtime/query
```

Body:

```json
{"log_id": "LOG_ID", "question": "is the approval step taking too long?"}
```

Background:

```json
{"log_id": "LOG_ID", "question": "is approval slow?", "execution_mode": "background"}
```

Poll:

```http
GET /api/runs/{run_id}
GET /api/runs/{run_id}/events
GET /api/runs/{run_id}/artifacts
```

## Continuation Flows

Approval decision:

```http
GET /api/approvals/{approval_id}
POST /api/approvals/{approval_id}/decision
```

Tool proposal decision:

```http
GET /api/tool-proposals/{proposal_id}
POST /api/tool-proposals/{proposal_id}/decision
```

Approve/reject/skip decisions are recorded through the app service layer. Approved actions remain simulation-only.

## Artifacts

List and download run-owned files only:

```http
GET /api/runs/{run_id}/artifacts
GET /api/runs/{run_id}/artifacts/{artifact_id}
GET /api/runs/{run_id}/visualizations
GET /api/runs/{run_id}/visualizations/{visualization_id}
```

The API never accepts raw file paths from clients.

## Safety

This backend is local-first. It does not implement auth/RBAC yet, does not use a database, and does not perform real business execution.
