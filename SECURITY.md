# Security Policy

## Supported Version

Only the latest v0.5 preview receives security fixes. The product is a local,
single-user preview and must not be treated as a multi-tenant production
service.

## Reporting

Please use GitHub's private vulnerability reporting for the repository when it
is enabled. Do not include real API keys, customer event logs, personal data,
or other secrets in a public issue.

Include the affected version, Windows version, reproduction steps, expected
and actual behavior, and whether the issue crosses the documented
simulation-only or local-storage boundary.

## Security Boundaries

- The app binds its embedded API and MCP services to localhost.
- API keys are supplied by the user and encrypted with Windows DPAPI.
- Real business actions are not executed; approved actions are simulations.
- Generated read-only analysis code remains subject to validation and sandbox
  controls.
- PyInstaller packaging is not a source-code secrecy or tamper-proof boundary.
- Public installers should be signed with a Windows-trusted certificate and
  distributed with a SHA-256 checksum.
