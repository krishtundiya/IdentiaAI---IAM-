# Security Policy

IDENTIA AI is a **simulation for learning and portfolio use**. It is not connected to any real directory, identity provider or ticketing system, and it must not be deployed with real employee data.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it privately to the repository owner through the contact method on their GitHub profile. Include:

- what you found and where (file, endpoint or screen),
- steps to reproduce it,
- the impact you expect.

You can expect an acknowledgement, and a fix or a documented decision for anything that affects the intended design.

## What is in scope

- Authentication and session handling, including lockout, token expiry and password change.
- Role-based access control on the API and the screens.
- Separation of duties, approval and certification rules.
- Input handling in uploads, search and the directory query assistant.
- Secrets handling and the AI provider boundary.

## What is out of scope

- The seeded demo accounts and their shared password. They are public on purpose, are documented as local development only, and exist only when the database is seeded.
- Findings that need the debug-only admin bootstrap or the demo sign-in buttons enabled in a non-development environment (see below).
- Denial of service against a local development server.

## How the project protects itself

A full description is in [docs/security.md](docs/security.md). In summary:

- Passwords are hashed with Argon2id; sign-in is rate limited and accounts lock after repeated failures.
- Access tokens are short lived (30 minutes by default) and are invalidated when the password is changed or reset.
- Every API route checks a named permission on the server. The UI only reflects what the API allows.
- Security-relevant actions are written to an audit log.
- The AI provider receives only the text needed for the task. The default provider is a local mock; the Gemini provider is opt in and needs an API key you supply.
- Uploads are limited by type, size and page count and are stored under generated names.

## Configuration you must not skip outside development

- Set `ENVIRONMENT` to something other than `development` and provide your own strong `SECRET_KEY`. The built-in key is accepted only in development.
- Never commit `.env`. Keep `GEMINI_API_KEY` out of the repository.
- Do not load real personal data. The data model is built for synthetic records.

## Known limitations

These are listed so nobody mistakes the project for a hardened product: SQLite storage, no multi-factor authentication, no email delivery, in-memory rate limiting per process, and bearer tokens held in browser session storage. See "Known limitations" in [docs/security.md](docs/security.md).
