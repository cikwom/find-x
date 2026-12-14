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
9. Frontend, migrations, integration tests, and deployment readiness — complete; production hardening continues.\n10. Public success stories — backend consent, withdrawal, public feed, participant controls, admin moderation, and API tests implemented; end-to-end browser coverage and operational privacy review remain.

## Technology

- Backend: Python 3.12+, FastAPI, SQLAlchemy, Alembic, PostgreSQL or SQLite
- Frontend: React, TypeScript, Vite
- Tests: pytest, Vitest, React Testing Library
- Deployment: Docker, Docker Compose, Nginx, PostgreSQL, Redis

## Free local preview on Windows (recommended for development)

You do not need Render, Neon, a paid database, or Docker to preview the website. The API uses a local SQLite database by default, and the frontend connects to it through Vite's local proxy.

**Requirements**
- Python 3.12 (with the Windows Python Launcher, py)
- Node.js 20 LTS (includes npm)

**Start Find-X**
1. Open PowerShell in the project folder.
2. Allow the script to run in this PowerShell window only:
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
3. Run:
   .\scripts\start-local.ps1
4. On the first run, the script creates .venv, installs backend and frontend dependencies, and applies Alembic migrations to the local SQLite database.
5. It opens two additional PowerShell windows (API and frontend) and opens the website at **http://localhost:5173**.

Useful local addresses:
- Website: http://localhost:5173
- API documentation: http://127.0.0.1:8000/docs
- API liveness: http://127.0.0.1:8000/health
- Dependency readiness: http://127.0.0.1:8000/health/ready

Keep both app windows open while testing. To stop Find-X, press Ctrl+C in each window. Run the same script again whenever you want to restart it.

**Local safety and data**
- The launcher deliberately removes any inherited DATABASE_URL and uses the default local foundx.db SQLite file. It does not connect to Neon or any cloud database.
- Rate limiting uses in-memory storage for this single-machine development preview.
- Uploaded files are deliberately rejected until a reachable ClamAV scanner with fresh signatures is configured. The launcher sets REQUIRE_MALWARE_SCAN=true; it does not bypass malware scanning to make uploads appear to work.
- Do not use real personal information, real ownership evidence, or treat this local setup as a production service. The local database and uploaded files are development data, not a managed backup.
- The API creates a temporary development signing key when one is not supplied, so signing out/in again after restarting the API may be necessary.

**If something does not start**
- If py -3.12 fails, install Python 3.12 and reopen PowerShell.
- If npm is not recognised, install Node.js 20 LTS and reopen PowerShell.
- If port 5173 or 8000 is already in use, close the other app using that port and rerun the launcher.
- If the API window reports a migration error, leave it open and review the error before trying again; the website will not work until the API starts successfully.

### Manual development commands

For users who prefer to start each part themselves:

1. Create a virtual environment and install backend packages:
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
2. In the backend PowerShell window, set local-only environment values and migrate:
   $env:APP_ENV="development"; $env:RATE_LIMIT_STORAGE_URI="memory://"; $env:REQUIRE_MALWARE_SCAN="true"
   Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
   .venv\Scripts\python.exe -m alembic upgrade head
   .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
3. In a second PowerShell window:
   cd frontend
   npm ci
   npm run dev
4. Open http://localhost:5173.

## Docker deployment

1. Copy `.env.example` to `.env`.
2. Replace `POSTGRES_PASSWORD` and `SECRET_KEY` with strong, unique values.
3. Run `docker compose up --build -d`.
4. Open `http://localhost:8080`.

PostgreSQL data, public listing media, private ownership evidence, and ClamAV signatures are stored in separate Docker volumes. Redis provides shared rate-limit storage and is reachable only on the internal data network. ClamAV runs on a separate private scanning network and is not published to the host. The backend container runs `alembic upgrade head` before starting FastAPI. Neither the database nor Redis is exposed on a public host port. Only the frontend reverse proxy and backend should attach to the private `app` network. Its default subnet is `172.30.0.0/24`; `FORWARDED_ALLOW_IPS` must match the trusted proxy subnet and should not be widened to untrusted containers. Backup and restore jobs use a separate egress network so they can reach object storage without being trusted proxies.

The Compose stack requires a ClamAV service to be healthy before the API starts accepting uploads. The scanner image downloads and refreshes signature databases; allow sufficient startup time and budget approximately 4 GB of RAM for ClamAV. Uploads fail closed if the scanner is unavailable or its signature database is older than the configured freshness threshold. The default maximum signature age is 48 hours; tune `CLAMAV_MAX_SIGNATURE_AGE_HOURS` for your update policy. The `/health/ready` response reports scanner status, signature freshness, database version, and signature age. For public deployment, terminate HTTPS at a trusted reverse proxy/load balancer, restrict database network access, use managed backups and restore drills, set the correct `FRONTEND_ORIGINS`, and configure gateway-level rate limiting. Do not expose the database, Redis, or ClamAV ports publicly.

## API capabilities

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PATCH /auth/me`: account access and profile preferences.
- `POST /auth/verify-email`, `POST /auth/resend-verification`: expiring, single-use email verification.
- `POST /auth/forgot-password`, `POST /auth/reset-password`: privacy-preserving password recovery with one-time tokens.
- `POST /items`, `GET /items`, `GET /items/facets`, `GET /items/{id}`: reporting and public discovery.
- `POST /items/{id}/media`, `GET /items/{id}/media/{media_id}/file`: owner-only uploads and public active-listing media delivery through the API.
- `POST /claims`, `GET /claims/me`, `GET /claims/review`, `POST /claims/{id}/decision`: private ownership evidence and finder review.
- `POST /claims/{id}/evidence`, `GET /claims/{id}/evidence`, `GET /claims/{id}/evidence/{evidence_id}/download`: private claim evidence files, visible only to the claimant, listing finder, and administrators.
- `GET/POST /conversations`, `GET/POST /conversations/{id}/messages`: participant-only messaging.
- `PUT /conversations/{id}/handover`, `POST /conversations/{id}/handover/confirm`: mutual handover.
- `GET /notifications/me`, `POST /notifications/{id}/read`, `POST /notifications/read-all`: private in-app notifications.
- `GET /reunions/me`: private reunion history.\n- `GET /success-stories`: anonymous, curated stories visible only after both participants consent and an administrator approves.\n- `GET/POST /reunions/{id}/story-consent`: participants independently review, grant, or withdraw consent for a public story.\n- `/admin/success-stories`: administrator-only moderation queue and approval/rejection.
- `POST /reports`, `GET /reports/me`: listing abuse reports.
- `/admin/*`: administrator overview, user controls, claim/report review, item visibility, and audit logs.

- `GET /health`: process liveness; `GET /health/ready`: database, Redis, scanner, signature freshness, and storage readiness.

## Database and security notes

Use `alembic upgrade head` for schema changes. The baseline migration creates missing tables and adds columns introduced during development to an existing `create_all` database. Review and back up an existing production database before applying any migration. The API does not automatically create tables at startup.

Passwords are hashed with Argon2 and access tokens expire after 30 minutes. Set `APP_ENV=production` and a unique random `SECRET_KEY` of at least 32 characters in every production deployment; the API refuses to start in production with a missing, short, or example placeholder secret. Production CORS configuration must list explicit frontend origins and cannot use `*`. API responses include anti-framing, MIME-sniffing, referrer, and permissions-policy headers; HSTS is emitted only when the request is HTTPS. Admin accounts must be promoted through a trusted operator shell. The current in-app notification preference does not enable email/SMS delivery.

## Production storage, backups, and monitoring

The API supports local filesystem storage for development and private S3-compatible object storage for production. To enable object storage, configure `OBJECT_STORAGE_BUCKET`, `OBJECT_STORAGE_REGION`, and (when required by the provider) `OBJECT_STORAGE_ENDPOINT_URL`, `OBJECT_STORAGE_ACCESS_KEY_ID`, and `OBJECT_STORAGE_SECRET_ACCESS_KEY`. The bucket must remain private: Find-X stores public listing media under `public/` and ownership evidence under `private/`, never applies public ACLs, and serves both through API routes. The private evidence route checks claimant/finder/admin authorization before reading the object. Enable bucket versioning, provider-side encryption, lifecycle policies, and least-privilege credentials. Do not grant public bucket access.

The `/health` endpoint is a liveness check. `/health/ready` verifies the database and configured Redis/malware-scanner dependencies and reports the active storage backend without exposing credentials. It also parses the ClamAV signature database timestamp from the daemon's VERSION response and reports its version and age. When `REQUIRE_MALWARE_SCAN=true`, readiness fails if the scanner is unreachable, the signature date cannot be parsed, or signatures exceed `CLAMAV_MAX_SIGNATURE_AGE_HOURS`. Uploads are rejected under the same stale/unknown-signature conditions, even if clamd responds to PING. Monitor `/health/ready` and alert on HTTP 503 or a signature age approaching the configured limit.

### Backups and restore drills

A one-shot backup service creates a PostgreSQL custom-format dump and a compressed archive of local media. When S3-compatible storage is configured, it also downloads the `public/` and `private/` object prefixes into the media archive. Local backups are retained for the latest 14 backup sets in the `findx_backups` volume.

Run a backup manually with:

```sh
docker compose --profile backup run --rm backup
```

For production, schedule that command daily with the host scheduler and set `BACKUP_S3_BUCKET` to a separate, private off-host backup bucket. Give the backup identity read access to the application object bucket and write access only to the backup bucket. Configure versioning/retention on the backup bucket, alert on failed backup jobs, and copy backups to a separate account or region. A local Docker volume is not an off-host backup.

A backup is not proven until restored. On a separate staging environment, copy the selected dump and media archive into the backup volume, then run `CONFIRM_RESTORE=YES docker compose --profile restore run --rm restore --database-dump /backups/findx-db-TIMESTAMP.dump --media-archive /backups/findx-media-TIMESTAMP.tar.gz`. This drops/recreates database objects in the configured database and overwrites matching media objects; use only against a disposable staging target. Run migrations and application checks, verify that private evidence remains inaccessible to unrelated accounts, and record the restore duration and result. Never test destructive restore operations against production. Before rollout, review the baseline migration against the actual production database and complete an independent security review.

ClamAV scans listing media and private claim evidence before storage. Signature age is checked before each required upload scan and by the readiness endpoint. The default freshness window is 48 hours; adjust it only after considering the update cadence and risk of the deployment.


## Authentication abuse protection

The API applies per-IP throttling to account creation (3 attempts per hour) and login (5 attempts per minute). Requests exceeding a limit receive HTTP 429 and a `Retry-After` response header.

Local development defaults to in-process memory. The Docker Compose deployment configures Redis-backed shared rate-limit storage, so login and registration limits are consistent across backend workers and replicas that use the same Redis instance. Keep Redis on a private network, add authentication/TLS when connecting across hosts, and do not expose its port publicly. A trusted API gateway should still enforce edge-level abuse controls.


## Email verification and password recovery

Verification and reset links use cryptographically random, expiring, single-use tokens; only SHA-256 token hashes are stored. Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS`, and `FRONTEND_URL` to deliver messages. Existing accounts are migrated as verified. Set `REQUIRE_EMAIL_VERIFICATION=true` only after SMTP delivery has been tested to require email verification before sign-in. Password-reset requests return the same response whether or not an account exists. The Docker Compose default leaves enforcement disabled until email delivery is configured.

## Managed PostgreSQL provisioning (Neon)

The Find-X Neon project has been provisioned for the production database setup:

- Neon project: `find-x`
- Project ID: `steep-silence-94214790`
- Region: AWS Europe Central 1 (Frankfurt), `aws-eu-central-1`
- PostgreSQL version: 17
- Default branch: `main`
- Database: `findx`

**Provisioned does not mean connected or production-ready.** The database was verified to be reachable in Neon, but it is currently empty: application tables have not yet been created and the Find-X Alembic migrations have not been applied.

### Next steps before using Neon

1. Retrieve the pooled runtime connection string and the direct/unpooled migration connection string from Neon. Store both only in the deployment environment's secret manager; never commit them or paste them into issues, logs, or chat.
2. Configure the application runtime `DATABASE_URL` with the pooled connection string. Use the direct connection for schema migrations and backup/restore operations where appropriate.
3. Confirm the deployment environment has the required PostgreSQL TLS settings and network access.
4. Take a fresh backup if migrating any existing data. Do not assume the empty Neon database contains local development data.
5. Review the Alembic migration history, apply `alembic upgrade head` to the intended Neon database, and verify the resulting schema and application persistence with a smoke test.
6. Keep public deployment postponed until the external SMTP provider, private object-storage bucket, off-site backup target, and deployment secrets are configured and verified.

Do not enable production traffic until migrations, persistence, backups, private evidence access, and readiness checks have been verified against the real managed services.

### Running the Neon migration workflow

A manually triggered GitHub Actions workflow is available at `.github/workflows/neon-migrations.yml`.

Before running it:

1. In GitHub, open **Settings → Secrets and variables → Actions → New repository secret**.
2. Add a secret named `NEON_DATABASE_URL` containing the **direct/unpooled** connection string for the Neon `findx` database. Copy it from the Neon dashboard; do not add quotes or commit it to the repository.
3. Open **Actions → Neon database migrations → Run workflow**, select the `main` branch, and run it.
4. Confirm the workflow completes and reports the expected Alembic revision `0003_email_action_tokens`.
5. Verify the resulting tables in Neon before configuring any application runtime.

The workflow is manual-only, restricted to dispatches on `main`, serialized to prevent concurrent migration runs, and uses the repository secret as the process `DATABASE_URL`. It does not expose the connection string in workflow output. Use the pooled Neon connection string for the application runtime later; do not use the direct migration connection as the normal web-app pool.


## Trust & Safety development notes

- The claimant (the person claiming to own a found item) must explicitly approve proceeding before either participant can propose a handover.
- Owner approval requires confirmation that private evidence was reviewed, the participant is comfortable proceeding, and the meeting will be in a safe public place.
- This consent is enforced by the API, not only by frontend controls.
- Identity-document verification and public, consent-based success stories remain separate follow-up phases. Do not collect NIN. Do not expose identity documents or raw identity numbers to other users.


## Private participant identity documents

After a claim is approved and a conversation is open, each participant may independently submit one identity document for moderator review. Accepted document types are a driver's licence, a utility bill (for example, NEPA/PHCN), or another supported document type. Find-X does not request or collect NIN as part of this workflow.

Identity documents are stored separately from claim evidence in private storage. A participant can see only their own submission status; neither participant can view or download the other's document. Only administrator accounts can list, download, and review identity documents. Uploads are limited to 10 MB and PDF/JPEG/PNG/WebP, checked against file signatures, and passed through the configured malware scanner. If malware scanning is required but unavailable, uploads fail closed.

A moderator's review is a limited document review, not proof of ownership or a guarantee that an identity document is genuine. Do not upload more personal information than necessary. Reviewed documents are eligible for deletion 30 days after review; administrators must run the retention cleanup endpoint, so automatic scheduled deletion is not yet configured. Pending documents are not automatically deleted. Configure a recurring cleanup before using this workflow in production, and publish a privacy notice that explains this retention policy.


## Public success stories: consent and privacy rules

A completed handover does not automatically become a public story. Each participant must independently opt in through the authenticated consent endpoint. Either participant can withdraw at any time; withdrawal immediately removes the story from the public feed, clears its public copy, and requires a fresh moderation decision before any later republication. Administrators cannot approve a story unless both current consent records exist.

Administrators write and approve the public title and summary, then must explicitly attest that the copy contains no participant names, contact details, addresses, identity documents, or private ownership evidence. The API rejects detected email addresses, phone numbers, and web links, and records the moderator's privacy attestation in the audit log without recording story text. The public API returns only the curated title, summary, story ID, and reunion completion date. It deliberately excludes participant names and IDs, item names and descriptions, exact handover locations, contact details, identity documents, and private ownership evidence. Admin moderation metadata is available only through admin-protected routes. Consent to share a story is separate from identity-document review and does not establish ownership or verify document authenticity.

The public landing-page presentation, participant consent controls, admin moderation interface, and frontend interaction tests are included. A live local browser walkthrough with separate participant and administrator accounts, a privacy notice review, and a production retention/withdrawal operational procedure are still required before this feature is considered complete or production-ready.


## Sign-in experience checkpoint

The account entry flow now uses a dedicated, responsive sign-in and registration screen rather than a modal over the public landing page. It includes email/password fields, show/hide password, password recovery and verification links, clear inline feedback, and a return-to-browsing action. The 10-character minimum applies to new registrations and password resets, not existing-account sign-in. Registration remains independent of listing or claim creation. No NIN or paid identity-verification service is required to create an account.


## Find-X priority programme: lively welcome and account experience

The next priority phase is the four-part public-facing experience, integrated into the existing website without paid services or new infrastructure:

1. **Welcome and visual identity:** a memorable “Lost something? Let’s bring it home” experience with a responsive, nature-inspired illustration and Nigerian identity.
2. **Live platform activity:** display real counts from the existing public `GET /items/facets` endpoint. Never use fabricated statistics; show a neutral loading/empty state when the API is unavailable.
3. **Consent-based success stories:** surface only stories returned by `GET /success-stories`, which already requires both participants' consent and administrator approval. Keep stories anonymous and provide accessible navigation when multiple stories exist.
4. **Interactive polish:** preserve light/dark mode, add subtle motion that respects reduced-motion preferences, accessible story controls, clear authentication feedback and a disabled/loading sign-in state.

The full platform end-to-end test programme is intentionally deferred until this priority experience has been implemented and merged. After the phase is merged, test the public and authenticated journeys, including registration, login, recovery, listings, claims, private identity documents, owner consent, and success-story consent/withdrawal. No production deployment is implied by a GitHub merge.


## Public landing page refresh checkpoint (2026-12-14)

The lively welcome panel from PR #39 appears on the sign-in experience. The public landing page is a separate screen. This phase refreshes the public hero artwork and copy, adds real public listing totals from `GET /items/facets`, and preserves the existing anonymous success-story safeguards. If the activity API fails, the page shows an unavailable state rather than fabricated zero totals. The user intends to validate the pushed changes later; do not claim browser validation or production deployment until performed.


## Public discovery filters checkpoint (2026-12-14)

The public Browse page now exposes the existing item-search API filters for listing type, category, location, and date range. Category and location choices are populated from the public `/items/facets` endpoint; visitors can apply or clear filters without registering. Filtered empty states explain how to broaden a search, and controls reflow for mobile and dark mode. No new database migration, paid service, or backend endpoint is required. Automated frontend coverage verifies the anonymous filter request parameters. Hosted visual validation remains a separate step.
