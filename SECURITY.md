# Security policy

Report suspected vulnerabilities privately to the maintainers through GitHub
Security Advisories. Do not include production secrets or customer data in an
issue or pull request. Include affected versions, impact, and reproduction steps.

The API uses a global `API_KEY` compatibility credential or distinct
`TENANT_API_KEYS` credentials. Configure one high entropy key per restaurant,
store it in the deployment secret manager, and rotate it after suspected
exposure. Do not commit `.env` files. Retell webhooks must use a Retell API key
marked as its webhook signing key. The current Retell endpoint verifies
signatures but does not ingest events.

Orders contain personal data. Keep application logs free of names, addresses,
phone numbers, transcripts, credentials, and request bodies. Restrict access to
database volumes and encrypted backups. Define retention and deletion periods
before processing pilot customer data.

Security automation runs Gitleaks, CodeQL, pip-audit, and Trivy in GitHub
Actions. Dependency changes must update `uv.lock`. Security issues should be
triaged promptly; production rollout is blocked on unresolved critical or high
severity findings. See [vulnerability management](docs/vulnerability-management.md)
for release gates, triage expectations, the exception review process and the
current Debian Trixie findings.
