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

A signed-in finder reports an item, adds media, describes it, chooses a category, enters where and when it was found, and publishes the listing. The account is associated with the listing so the finder can review ownership claims and manage media uploads.

### I Lost Something

A person browses and searches found-item listings, filters by category, location, and date, opens a likely match, and submits private ownership evidence. If the finder approves the claim, a private conversation opens for messages and handover planning.

### Reunions

The finder and claimant agree on a future handover at a public location. Both parties confirm completion before the listing is marked returned. Find-X records the reunion for both participants and sends in-app notifications, subject to each user's notification preference.

## Moderation and administration

Users can report suspicious or inappropriate listings. Administrators can review reports and pending claims, hide or restore listings, suspend or reactivate accounts, and inspect an audit trail. Admin privileges are never granted through public registration: promote an existing trusted account from the deployment environment with `python -m app.scripts.promote_admin admin@example.com`.

## Development roadmap

Implementation is delivered in feature branches. Each batch is tested and reviewed before merge.

1. Repository cleanup and backend foundation — complete.
2. Lost-item and found-item reporting — complete.
3. Backend camera/gallery media upload foundation — complete; frontend capture and previews remain outstanding.
4. Public discovery search API — complete; frontend discovery feed remains outstanding.
5. Account authentication and private ownership claims — complete.
6. Secure messaging and safe handover — complete.
7. User profiles, notifications, and successful reunions — complete.
8. Admin dashboard, moderation, and security hardening — in progress.
9. End-to-end testing and deployment.

## Backend development

- Python 3.12+
- Install: `python -m pip install -r requirements.txt`
- Run: `uvicorn app.main:app --reload`
- API docs: `/docs`
- Health: `/health`
- Tests: `pytest`

The default local database is SQLite at `./foundx.db`. Set `DATABASE_URL` for another SQLAlchemy-supported database. Set a long, random `SECRET_KEY` in every deployed environment. If it is omitted, a process-local development key is generated and tokens become invalid when the process restarts. Database schema changes currently use SQLAlchemy table creation; production migrations must be added before deployment.

## Current API capabilities

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PATCH /auth/me`: account access and profile preferences.
- `POST /items`: create a lost or found report; authentication required and the listing is linked to its finder.
- `GET /items`: browse active, visible listings with type, category, location, text, date-range, sorting, and pagination filters.
- `GET /items/facets`: retrieve active lost/found counts and category/location filter options.
- `GET /items/{item_id}`: retrieve an active, visible public listing.
- `POST /items/{item_id}/media`: upload supported listing media; only the listing owner may upload.
- `POST /claims`, `GET /claims/me`: submit and view private ownership claims.
- `POST /claims/{claim_id}/decision`: the associated finder approves or rejects a claim.
- `GET /conversations`, `GET /conversations/{id}`, `GET/POST /conversations/{id}/messages`: participant-only private messaging.
- `PUT /conversations/{id}/handover`, `POST /conversations/{id}/handover/confirm`: propose and mutually confirm safe handover.
- `GET /notifications/me`, `POST /notifications/{id}/read`, `POST /notifications/read-all`: private in-app notification inbox.
- `GET /reunions/me`: successful reunions involving the signed-in user.
- `POST /reports`, `GET /reports/me`: authenticated listing reports and report history.
- `GET /admin/overview`, `GET /admin/users`, `PATCH /admin/users/{id}/status`: admin overview and account moderation.
- `GET /admin/claims/pending`, `POST /admin/claims/{id}/decision`: administrator claim review.
- `GET /admin/reports`, `POST /admin/reports/{id}/decision`: report moderation.
- `PATCH /admin/items/{id}/visibility`: hide or restore a listing.
- `GET /admin/audit-logs`: administrator audit history.

## Important production gaps

Email verification, password reset, distributed rate limiting, secure private evidence attachments, malware scanning, private object storage, database migrations, durable backups, and the frontend experience are not yet complete. The current media storage is local disk and is not production-ready for untrusted public traffic. Apply rate limits at the API gateway/reverse proxy before public deployment.
