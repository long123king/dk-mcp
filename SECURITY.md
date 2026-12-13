# Security policy

## Supported versions

| Version | Supported          |
|---------|--------------------|
| 0.1.x   | Yes                |

The wrapper has no production deployment of its own — it runs on the same
host as the dk WinDbg extension and the MCP client. A security issue in
the wrapper therefore affects only that local environment, not a remote
service.

## Reporting a vulnerability

Please **do not file a public issue** for suspected vulnerabilities.

Email `security@long123king.dev` (or open a private security advisory at
<https://github.com/long123king/dk-mcp/security/advisories/new>) with:

- A description of the issue and its impact
- Steps to reproduce
- The wrapper version, dk backend version, and MCP client in use
- Any mitigations you are aware of

We aim to acknowledge within 3 business days and to publish a fix or
mitigation within 30 days for critical issues, or to publish a public
advisory explaining the deferral.

## Threat model

The wrapper:

- speaks HTTP to the dk backend on `DK_BASE_URL` (default
  `http://127.0.0.1:8080`); this is treated as trusted-local. **Do not
  point this at an untrusted remote URL.**
- never executes user-provided WinDbg commands except through
  `dk_execute_command` (and the command-backed `[advanced]` tier tools);
  the dk backend is the authoritative gate.
- does not write to disk, does not spawn processes, and does not load
  remote code.
- inherits the security posture of the `mcp` SDK it depends on; keep
  that dependency up to date.

If you find a way around any of these constraints, that's a vulnerability
— please report it.
