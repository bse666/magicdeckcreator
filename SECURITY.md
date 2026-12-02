# Security Policy

## Reporting a vulnerability

Please report vulnerabilities privately via
[GitHub security advisories](https://github.com/bse666/magicdeckcreator/security/advisories/new)
instead of opening a public issue.

## Automated checks

- **Dependabot** opens pull requests for outdated and vulnerable
  dependencies (uv, npm, Docker, Docker Compose, GitHub Actions).
- **Security workflow** (`.github/workflows/security.yml`) runs daily, on
  every pull request and on pushes to `main`:
  - `pip-audit` for Python dependencies
  - `pnpm audit` for frontend dependencies
  - Trivy scan of the Docker image (HIGH and CRITICAL, fixable only)
  - CodeQL for Python, TypeScript and the workflow files
- If the daily run fails, the workflow opens (or comments on) an issue
  labeled `security` assigned to the repository owner, which triggers a
  GitHub email notification.
