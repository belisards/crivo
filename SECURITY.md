# Security policy

Crivo stores research data that may be unpublished or confidential, so we take
reports seriously.

## Supported versions

Security fixes go into the latest release. Upgrade before reporting if you can.

## Reporting a vulnerability

Please **do not open a public issue**. Use
[GitHub private vulnerability reporting](https://github.com/belisards/crivo/security/advisories/new)
with a description, affected version and reproduction steps using synthetic data.
You should get an acknowledgement within a week.

## Security model of the core

- The local server binds to `127.0.0.1` only and checks `Host` and `Origin` headers
  to block DNS-rebinding and cross-site requests. It has **no authentication**:
  anyone with access to your machine's loopback interface can use it.
- Writes require `application/json`; responses send a strict Content-Security-Policy,
  `nosniff`, `no-referrer` and `no-store`.
- Attached XML/HTML full texts are served as plain text, never rendered.
- Plugins are trusted Python code you install yourself. Crivo never downloads code.
- API keys are read from the environment only and never written to exports or logs.

Exposing Crivo on a network requires an application layer with authentication and
TLS in front of it (see [docs/architecture.md](docs/architecture.md)). Do not
change the bind address of the core server to share it.
