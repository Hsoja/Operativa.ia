# Contributing

## Setup

Python 3.13 and Node 20+. See *Run it locally* in the README.

```bash
cd backend && pip install -c requirements.lock -r requirements-dev.txt
cd ../frontend && npm ci --ignore-scripts
```

## Checks before a pull request

```bash
cd backend
python -m pytest -q
pip-audit -r requirements.lock
bandit -q -r app ../frontend/app.py --severity-level medium
bash ../scripts/scan_exposed_files.sh
cd ../frontend && npm audit --audit-level=high && npm test && npm run build
cd .. && gitleaks git . --log-opts=--all --redact=100
```

## Workflow

1. Never commit to `main`. Create a branch: `feat/…`, `fix/…`, `docs/…`, `chore/…` or `security/…`.
2. Use [Conventional Commits](https://www.conventionalcommits.org/) in English, one logical change per commit.
3. Open a pull request explaining **what**, **why**, **how it was tested** and **risks**.
4. Merge only when CI is green and the owner approves.

## Security rules

- Never commit secrets, `.env` files, keys, databases or real personal data.
- Use your GitHub `noreply` email as commit author.
- If a secret leaks: rotate it first, then tell the owner. Do not rewrite history without approval.
- Document accepted risks and findings in `SECURITY_REPORT.md`.

## Troubleshooting

### Many tests fail with HTTP 500 and `get_logger() takes 1 positional argument`

- **Cause:** installing without the lock file pulls a newer transitive dependency (`opentelemetry-api`) that is incompatible with the pinned FastAPI.
- **Fix:** install with `-c requirements.lock` (development) or `-r requirements.lock` (deploy).
- **Upgrading a dependency:** change `requirements.txt` and `requirements.lock` together, then run all tests.
