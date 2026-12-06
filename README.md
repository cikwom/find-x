# Find-X

**Lost something? Found something? Let's reunite it with its owner.**

Find-X is a privacy-conscious lost-and-found platform. It helps people report missing belongings, lets finders publish found-item reports, and provides a controlled process for rightful owners to prove ownership and arrange safe collection.

## Product principles

- **Two clear journeys:** "I Lost Something" and "I Found Something".
- **Privacy first:** public listings must never expose the private details required to impersonate an owner.
- **Evidence before release:** an item is not handed over solely because someone recognises its photograph or public description.
- **Safe reunions:** claims are reviewed, communication is protected, and collection is arranged responsibly.
- **Calm, accessible design:** a peaceful interface that makes reporting and discovery straightforward.

## Experience and visual identity

The interface uses a calm, nature-inspired palette: soft sage green backgrounds, warm cream cards, forest-green actions, subtle botanical details, comfortable spacing, readable typography, accessible contrast, and restrained motion. Avoid harsh colours, clutter, and distracting animation.

## Main journeys

### I Found Something

A finder can photograph or select an image, describe the item, choose a category, enter where and when it was found, add optional private identifying details, preview, and publish the public listing.

### I Lost Something

A person can browse and search found-item listings, filter by category, location, and date, open a likely match, and eventually submit private ownership evidence through the claim workflow.

## Ownership verification and safety

Public listings must not contain secrets that make false claims easy. Private evidence may include receipts, serial numbers or IMEI, distinctive marks, pre-loss photographs, or other non-public knowledge. Evidence must be accessible only to authorised reviewers. Finders or authorised moderators review claims before approving handover. Find-X should support protected messaging and safe public collection arrangements.

## Development roadmap

Implementation is delivered in feature branches. Each batch is tested and reviewed before merge.

1. Repository cleanup and backend foundation — complete.
2. Lost-item and found-item reporting — complete.
3. Backend camera/gallery media upload foundation — complete; frontend capture and previews remain outstanding.
4. Public discovery search API — in progress.
5. Private ownership verification and claim requests.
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

The default local database is SQLite at `./foundx.db`. Set `DATABASE_URL` for another SQLAlchemy-supported database. Local databases, virtual environments, environment files, and uploaded media are excluded from Git.

## Current API capabilities

- `POST /items`: create a lost or found report.
- `GET /items`: browse active listings with type, category, location, text, date-range, sorting, and pagination filters.
- `GET /items/facets`: retrieve active lost/found counts and category/location filter options.
- `GET /items/{item_id}`: retrieve an active public listing.
- `POST /items/{item_id}/media`: upload supported listing media.

Authentication, private claim evidence, production malware scanning, private object storage, and the frontend experience are not yet complete. Do not treat the current upload endpoint as production-ready for untrusted public traffic.
