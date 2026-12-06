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

## Ownership verification and safety

Public listings must not contain secrets that make false claims easy. Private evidence may include receipts, serial numbers or IMEI, distinctive marks, pre-loss photographs, or other non-public knowledge. Evidence is stored separately from public item listings and is only returned to the authenticated claimant and the associated finder reviewing the claim.

The finder can approve or reject a pending claim. Approval opens a private conversation visible only to the finder and claimant. Messages and claim evidence are never included in public listing responses.

## Development roadmap

Implementation is delivered in feature branches. Each batch is tested and reviewed before merge.

1. Repository cleanup and backend foundation — complete.
2. Lost-item and found-item reporting — complete.
3. Backend camera/gallery media upload foundation — complete; frontend capture and previews remain outstanding.
4. Public discovery search API — complete; frontend discovery feed remains outstanding.
5. Account authentication and private ownership claims — complete.
6. Secure messaging and safe handover — complete.
7. User profiles, notifications, and successful reunions — in progress.
8. Admin dashboard, moderation, and security hardening.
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
- `GET /items`: browse active listings with type, category, location, text, date-range, sorting, and pagination filters.
- `GET /items/facets`: retrieve active lost/found counts and category/location filter options.
- `GET /items/{item_id}`: retrieve an active public listing.
- `POST /items/{item_id}/media`: upload supported listing media; only the listing owner may upload.
- `POST /claims`, `GET /claims/me`: submit and view private ownership claims.
- `POST /claims/{claim_id}/decision`: the associated finder approves or rejects a claim.
- `GET /conversations`, `GET /conversations/{id}`: list or view conversations for their participants.
- `GET /conversations/{id}/messages`, `POST /conversations/{id}/messages`: participant-only private messaging.
- `PUT /conversations/{id}/handover`: propose a future handover at a public location.
- `POST /conversations/{id}/handover/confirm`: each party confirms; the item is marked returned only after both confirmations.
- `GET /notifications/me`, `POST /notifications/{id}/read`, `POST /notifications/read-all`: private in-app notification inbox.
- `GET /reunions/me`: successful reunions involving the signed-in user.

## Important production gaps

Email verification, password reset, rate limiting, account lockout, secure private evidence attachments, malware scanning, private object storage, database migrations, durable backups, and the frontend experience are not yet complete. The current media storage is local disk and is not production-ready for untrusted public traffic.
