# Find-X

**Lost something? Found something? Let's reunite it with its owner.**

Find-X is a privacy-conscious lost-and-found platform. It helps people report missing belongings, lets finders publish found-item reports, and provides a controlled process for rightful owners to prove ownership and arrange safe collection.

## Product principles

- **Two clear journeys:** "I Lost Something" and "I Found Something".
- **Privacy first:** public listings must never expose the private details required to impersonate an owner.
- **Evidence before release:** an item is not handed over solely because someone recognises its photograph or public description.
- **Safe reunions:** claims are reviewed, communication is protected, and collection is arranged responsibly.
- **Calm, accessible design:** soft sage green backgrounds, warm cream cards, forest-green actions, subtle botanical details, readable typography, and restrained motion.

## Main journeys

### I Found Something

A signed-in finder reports an item, adds photos or a short video from a camera or gallery, describes it, chooses a category, enters where and when it was found, and publishes the listing. The account is associated with the listing so the finder can review ownership claims and manage media uploads.

### I Lost Something

A person browses and searches found-item listings, filters by category, location, and date, opens a likely match, and submits private ownership evidence with optional PDF or image attachments. The finder reviews pending claims and their private attachments in the signed-in workspace. If the finder approves the claim, a private conversation opens for messages and handover planning.

### Reunions

The finder and claimant agree on a future handover at a public location. Both parties confirm completion before the listing is marked returned. Find-X records the reunion for both participants and sends in-app notifications, subject to each user's notification preference.

## Moderation and administration

Users can report suspicious or inappropriate listings. Administrators can review reports and pending claims, hide or restore listings, suspend or reactivate accounts, and inspect an audit trail. Admin privileges are never granted through public registration: promote an existing trusted account from the deployment environment with `python -m app.scripts.promote_admin admin@example.com`.

## Development roadmap

1. Repository cleanup and backend foundation — complete.
2. Lost-item and found-item reporting — complete.
3. Backend media upload foundation — complete; camera/gallery interface and previews are now included in the web app.
4. Public discovery search API — complete; public feed and search UI are now included in the web app.
5. Account authentication and private ownership claims — complete.
6. Secure messaging and safe handover — complete.
7. User profiles, notifications, and successful reunions — complete.
8. Admin dashboard API, moderation, and audit controls — complete; a full admin workspace and further security hardening remain future improvements.
9. Frontend, migrations, integration tests, and deployment readiness — complete; production hardening continues.

## Technology

- Backend: Python 3.12+, FastAPI, SQLAlchemy, Alembic, PostgreSQL or SQLite
- Frontend: React, TypeScript, Vite
- Tests: pytest, Vitest, React Testing Library
- Deployment: Docker, Docker Compose, Nginx, PostgreSQL, Redis

## Local full-stack development

1. Copy `.env.example` to `.env` and set a long random `SECRET_KEY`.
2. Install backend packages: `python -m pip install -r requirements.txt`.
3. Apply migrations: `alembic upgrade head`.
4. Start the API: `uvicorn app.main:app --reload`.
5. In another terminal, run `cd frontend`, `npm install`, then `npm run dev`.
6. Open `http://localhost:5173`. The Vite development server proxies `/api` to `http://127.0.0.1:8000`.

The frontend stores its bearer token in session storage and clears it when the session is signed out. Set `VITE_API_URL` to the public API origin when the frontend and backend are hosted separately; leave it blank for the same-origin proxy setup.

## Docker deployment

1. Copy `.env.example` to `.env`.
2. Replace `POSTGRES_PASSWORD` and `SECRET_KEY` with strong, unique values.
3. Run `docker compose up --build -d`.
4. Open `http://localhost:8080`.

PostgreSQL data, public listing media, private ownership evidence, and ClamAV signatures are stored in separate Docker volumes. Redis provides shared rate-limit storage and is reachable only on the internal data network. ClamAV runs on a separate private scanning network and is not published to the host. The backend container runs `alembic upgrade head` before starting FastAPI. Neither the database nor Redis is exposed on a public host port.

The Compose stack requires a ClamAV service to be healthy before the API starts accepting uploads. The scanner image downloads and refreshes signature databases; allow sufficient startup time and budget approximately 4 GB of RAM for ClamAV. Uploads fail closed if the scanner is unavailable. For public deployment, terminate HTTPS at a trusted reverse proxy/load balancer, restrict database network access, use managed backups and restore drills, set the correct `FRONTEND_ORIGINS`, and configure gateway-level rate limiting. Do not expose the database, Redis, or ClamAV ports publicly.

## API capabilities

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PATCH /auth/me`: account access and profile preferences.
- `POST /auth/verify-email`, `POST /auth/resend-verification`: expiring one-time email verification.
- `POST /auth/forgot-password`, `POST /auth/reset-password`: privacy-preserving password recovery with one-time reset tokens.
- `POST /items`, `GET /items`, `GET /items/facets`, `GET /items/{id}`: reporting and public discovery.
- `POST /items/{id}/media`: owner-only image/video uploads.
- `POST /claims`, `GET /claims/me`, `GET /claims/review`, `POST /claims/{id}/decision`: private ownership evidence and finder review.
- `POST /claims/{id}/evidence`, `GET /claims/{id}/evidence`, `GET /claims/{id}/evidence/{evidence_id}/download`: private claim evidence files, visible only to the claimant, listing finder, and administrators.
- `GET/POST /conversations`, `GET/POST /conversations/{id}/messages`: participant-only messaging.
- `PUT /conversations/{id}/handover`, `POST /conversations/{id}/handover/confirm`: mutual handover.
- `GET /notifications/me`, `POST /notifications/{id}/read`, `POST /notifications/read-all`: private in-app notifications.
- `GET /reunions/me`: reunion history.
- `POST /reports`, `GET /reports/me`: listing abuse reports.
- `/admin/*`: administrator overview, user controls, claim/report review, item visibility, and audit logs.

## Database and security notes

Use `alembic upgrade head` for schema changes. The baseline migration creates missing tables and adds columns introduced during development to an existing `create_all` database. Review and back up an existing production database before applying any migration. The API does not automatically create tables at startup. Email verification and password-reset links use hashed, expiring, single-use tokens. Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS`, and `FRONTEND_URL`. The Docker Compose example enables `REQUIRE_EMAIL_VERIFICATION=true` and therefore requires working SMTP settings before registration; local direct development defaults to optional verification unless the setting is enabled. Set `REQUIRE_EMAIL_VERIFICATION=true` to block sign-in until the address is verified; existing accounts are migrated as verified to avoid locking out current users. Password-reset requests return the same response whether or not an account exists.

Passwords are hashed with Argon2 and access tokens expire. Set a strong persistent `SECRET_KEY` in every deployed environment. Admin accounts must be promoted through a trusted operator shell. The current in-app notification preference does not enable email/SMS delivery.

## Remaining production work

Private object storage for larger deployments, production monitoring, backup/restore drills, and independent security testing remain outstanding. Email verification and password reset are implemented; configure SMTP and set `REQUIRE_EMAIL_VERIFICATION=true` to enforce verified email addresses in production. ClamAV scans listing media and private claim evidence before storage; production operators must monitor signature freshness, scanner health, and scan failures. Private claim evidence is stored outside the public uploads mount and requires participant or administrator authorization to download. Local disk media storage is not sufficient for production scale or private evidence. The current migration baseline should be reviewed against any real production database before rollout.


## Authentication abuse protection

The API applies per-IP throttling to account creation (3 attempts per hour) and login (5 attempts per minute). Requests exceeding a limit receive HTTP 429 and a `Retry-After` response header.

Local development defaults to in-process memory. The Docker Compose deployment configures Redis-backed shared rate-limit storage, so login and registration limits are consistent across backend workers and replicas that use the same Redis instance. Keep Redis on a private network, add authentication/TLS when connecting across hosts, and do not expose its port publicly. A trusted API gateway should still enforce edge-level abuse controls.
