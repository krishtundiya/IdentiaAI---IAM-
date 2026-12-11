# Contributing to IDENTIA AI

IDENTIA AI is a portfolio identity and access management (IAM) simulation. It uses synthetic data only. Contributions that improve correctness, tests, accessibility and documentation are welcome.

## Ground rules

- **Synthetic data only.** Never add real people, real employer or client details, real directory data or real credentials.
- **No secrets.** Do not commit `.env` files, API keys, tokens, databases or uploaded documents. `.env.example` holds safe example values only.
- **No fake features.** Do not add screens that look finished but are not backed by the API, and do not add decorative numbers. If something is not built, list it in `docs/roadmap.md`.
- **Keep the AI optional.** Every AI feature must work with the offline `mock` provider, which is also what the tests use.
- **Security checks stay server-side.** Hiding a button in the UI is not an access control. Add or update the backend permission check and a test for it.

## Setup

See the README for the full steps. In short:

```bash
# backend
cd backend
python -m venv .venv && .venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
cp ../.env.example .env
python -m alembic upgrade head
python -m app.seed.seed_data          # loads synthetic demo data

# frontend
cd ../frontend
npm install
```

## Before you open a change

Run all of these. A change is not ready until they pass.

```bash
# from backend/
python -m ruff check .
python -m pytest -q                   # the full suite takes several minutes
python -m alembic check               # models and migrations agree

# from frontend/
npx tsc --noEmit -p .
npx vitest run
npm run build
```

If you change the database models, add an Alembic migration and test it up and down on a copy of a database.

## Style

- Backend: Python 3.11+, type hints, Pydantic v2 schemas, one service module per area, thin route functions. Ruff settings are in `backend/ruff.toml`.
- Frontend: React with TypeScript, Tailwind tokens from the design system (`docs/design-system.md`), shared components for dialogs, tabs and tables. Use the existing `useUrlState` hook for filters.
- Accessibility: every control needs an accessible name, every table a caption or label, and colour must never be the only signal. The app is checked with axe in light and dark mode.
- Write tests for behaviour, not for implementation. Do not mark a test as passing unless you ran it.

## Decisions and documentation

- Record a meaningful design choice as a numbered entry in `docs/decisions.md`.
- Update `CHANGELOG.md` for any user-visible change.
- Update the existing documents rather than adding new ones that repeat them: `docs/api-documentation.md`, `docs/database-schema.md`, `docs/security.md`, `USER_GUIDE.md`.

## Commits and branches

- Use a short branch per piece of work and a clear commit message that says what changed and why.
- Keep commits focused. Do not rewrite shared history.

## Reporting problems

For a security problem, follow `SECURITY.md` instead of opening a public issue.
