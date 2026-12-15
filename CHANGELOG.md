# Changelog

## 1.0.1 — 2026-12-15

- Preserve JSON data when switching input modes; conversions that would change keys or value types are refused.
- Display nested objects, lists and nulls faithfully in revealed fields.
- Prevent concurrent browser unwrap requests from a double click, without adding automatic retries.
- Correct the Stralium Systems website link.
- Update the development-only filelock dependency and add a security floor.

## 1.0.0

- Initial release of the self-hosted Vault Wrap Proxy interface and API.
- One-time secret sharing with configurable expiry and request size limits.
- English by default, with French and Spanish selected through deployment configuration.
- Stateless proxy with Kubernetes authentication, coordinated reauthentication and authenticated readiness.
- Helm chart, optional Vault permission examples, and a disposable Docker Compose demonstration.
- Tests for real Vault sharing, browser behavior, localization, input safety and container deployment.
