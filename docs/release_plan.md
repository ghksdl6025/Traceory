# Release Plan

## Recommended Release

The next public release should be **v0.5.3-preview**, labeled as a Windows local
preview. The repository already demonstrates the product thesis, but it does
not yet provide the security, persistence, and operations expected from a
multi-user production service.

The v0.5 promise is deliberately narrow:

- local, single-user Process Intelligence workbench;
- CSV import, mapping, process map, statistics, variants, and case filtering;
- evidence-grounded agent questions using the configured OpenAI model;
- local policy/SOP documents and optional web evidence;
- approval-gated, simulation-only actions;
- no production business execution.

## v0.5 Exit Criteria

- [x] Backend API tests cover uploads, profiles, maps, cases, runtime, approvals,
      artifacts, settings, and storage.
- [x] Frontend production build succeeds.
- [x] Generated analysis functions remain validation- and sandbox-gated.
- [x] CI runs backend tests and the frontend production build on Windows.
- [ ] Full CI is green from a clean clone.
- [ ] A fresh-machine walkthrough succeeds using data/sample_log2.csv.
- [ ] Tracked sample datasets document their source, license, and allowed redistribution.
- [ ] The repository has an explicit license selected by the owner.
- [ ] Runtime dependencies are locked from a verified clean environment.
- [ ] The worktree is reviewed and committed as a coherent release candidate.
- [ ] The browser demo checklist passes at common desktop dimensions.
- [x] The desktop bundle excludes unused optional SDK integrations.
- [x] The release build supports required Authenticode signing and verification.
- [ ] A trusted signing certificate is configured and the release installer is signed.
- [ ] The signed installer passes a clean Windows install/uninstall smoke test.
- [ ] The default OpenAI model list is checked against currently available
      models immediately before tagging.

## v0.5 Release Procedure

1. Create a clean virtual environment and run
   python -m pip install -r requirements-dev.txt.
2. Run python -m pytest.
3. Run npm ci and npm run build in frontend/.
4. Start the MCP server, API, and frontend using docs/demo_guide.md.
5. Exercise upload, Overview, Cases, Agent, History, Settings, and reset.
6. Confirm no API keys, uploaded logs, run results, or generated artifacts are
   tracked by Git.
7. Select and add a license, update version labels, commit, and tag the release.
8. Build with `-RequireSigning` and verify the generated `.sha256` file.
9. Create a GitHub prerelease and attach the signed Setup executable and
   checksum. Keep the local-preview limitations in the release notes.

## v1.0 Gates

v1.0 should mean deployable multi-user software, not simply more analysis
features. It requires:

- database-backed metadata and migrations;
- durable background jobs with retry, cancellation, and recovery;
- authentication, RBAC, and dataset-level authorization;
- production secret management instead of Windows-only local DPAPI storage;
- tenant/workspace isolation and durable audit retention;
- container-level isolation for generated analysis code;
- dependency lockfiles, vulnerability scanning, and supported-version policy;
- structured logs, latency/cost monitoring, backups, and restore testing;
- evaluation across multiple unrelated public event logs;
- documented privacy, retention, incident-response, and upgrade procedures.

Until these gates are met, public documentation must describe the app as a
local preview and keep it bound to localhost by default.

## Deliberately Deferred

Do not add a query language, dashboard builder, broad connector marketplace,
BPMN editor, or production action execution for v0.5. They do not prove the
agent-first product value and increase the release surface.
