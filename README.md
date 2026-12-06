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

A finder can photograph or select an image, describe the item, choose a category, enter where and when it was found, add optional private identifying details, preview, and publish the public listing.

### I Lost Something

A person can browse and search found-item listings, filter by category, location, and date, open a likely match, and submit private ownership evidence through an authenticated claim workflow.

## Ownership verification and safety

Public listings must not contain secrets that make false claims easy. Private evidence may include receipts, serial numbers or IMEI, distinctive marks, pre-loss photographs, or other non-public knowledge. Evidence is stored separately from public item listings and is only returned to the authenticated claimant through their private claims endpoint. Review and approval by finders or authorised moderators remains a later implementation step.

## Development roadmap

Implementation is delivered in feature branches. Each batch is tested and reviewed before merge.

1. Repository cleanup and backend foundation — complete.
2. Lost-item and found-item reporting — complete.
3. Backend camera/gallery media upload foundation — complete; frontend capture and previews remain outstanding.
4. Public discovery search API — complete; frontend discovery feed remains outstanding.
5. Account authentication and private ownership claims — in progress.
6. Secure messaging and safe handover process.
7. User profiles, notifications, and successful reunions.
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

- `POST /items`: create a lost or found report.
- `GET /items`: browse active listings with type, category, location, text, date-range, sorting, and pagination filters.
- `GET /items/facets`: retrieve active lost/found counts and category/location filter options.
- `GET /items/{item_id}`: retrieve an active public listing.
- `POST /items/{item_id}/media`: upload supported listing media.
- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`: account registration, login, and current-user profile.
- `POST /claims`: submit a private ownership claim; authentication required.
- `GET /claims/me`: view only the authenticated user's own claims and evidence.

## Important production gaps

Email verification, password reset, rate limiting, account lockout, reviewer/moderator claim decisions, secure private evidence attachments, malware scanning, private object storage, database migrations, and the frontend experience are not yet complete. The current public media upload endpoint is not production-ready for untrusted traffic.
