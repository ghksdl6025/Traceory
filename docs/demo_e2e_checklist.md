# MVP E2E Demo Checklist

## Commands

Backend:

```bash
python -m uvicorn process_app.main:app --reload
```

Frontend:

```bash
cd frontend
npm.cmd run dev
```

Sample log:

```text
data/sample_log.csv
```

## Demo Steps

1. Open the frontend URL printed by Vite.
2. Upload `data/sample_log.csv`.
3. Confirm the workbench opens and the left profile panel shows cases, events, activities, and validation status.
4. Check the Map, Statistics, Cases, and Agent tabs.
5. In Agent, ask: `is the approval step taking too long?`
6. Confirm the run status changes to queued/running, then completed or failed.
7. Confirm the final answer or error is visible.
8. Confirm the artifact panel shows either downloadable artifacts or a clear empty state.
9. If approval or tool proposal cards appear, confirm they show simulation/sandbox safety text before any decision.
10. Click `Import new log` and confirm the upload screen returns.

## Expected Result

The local demo should complete upload, profile, tab navigation, background runtime submission, polling, result display, and reset without a frontend crash.

## Known Limitations

- Runtime agent queries may require the local MCP server and configured model credentials, depending on the selected scenario.
- The Map tab uses profile summary data, not a full process graph layout engine.
- Case drill-down is preview-only until a backend case-detail endpoint exists.
- Approved actions are simulation-only and never execute real business operations.
