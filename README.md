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

The interface uses a calm, nature-inspired palette:

- **Soft sage green** for the main background.
- **Warm cream** for cards and content surfaces.
- **Forest green** for primary actions and important controls.
- **Subtle nature-inspired background patterns** (for example, low-contrast botanical linework or organic shapes). Patterns remain understated and must not compete with text, controls, or item photographs.
- Comfortable spacing, readable typography, accessible contrast, and restrained motion. Avoid harsh colours, clutter, and distracting animation.

## Main journeys

### I Found Something

A finder can:

1. Take a photograph with a device camera or select an existing gallery image.
2. Add a clear description and choose an item category.
3. Enter where and when the item was found.
4. Add optional identifying details privately for claim verification.
5. Preview and publish the public listing.

### I Lost Something

A person who lost an item can:

1. Browse and search public found-item listings.
2. Filter by category, location, and date.
3. Open a listing and request to claim a likely match.
4. Submit private evidence that supports ownership.
5. Communicate with the finder or an authorised moderator after submitting a claim.

## Ownership verification and safety

Public listings must not contain secrets that make false claims easy. Examples of private evidence include:

- A receipt or other proof of purchase.
- A serial number or IMEI (submitted privately; never displayed publicly).
- Distinctive marks, scratches, contents, or other details not disclosed in the listing.
- A photograph taken before the item went missing.
- Other convincing information that only the rightful owner is likely to know.

The finder or an authorised moderator reviews evidence before approving a claim. Suspicious claims can be reported and escalated. Find-X should provide protected in-app messaging without immediately exposing personal phone numbers, and support agreeing on a safe public handover location. A completed handover changes the item's status to **Returned** and records a successful reunion.

Find-X must minimise sensitive data collection, restrict access to claim evidence, validate uploads, and avoid storing secrets in public API responses, logs, or notifications.

## Development roadmap

Implementation is delivered in small feature branches. Each batch is tested and reviewed before it is merged into the default branch.

1. Repository cleanup and backend foundation.
2. Lost-item and found-item reporting.
3. Camera and gallery uploads with image previews.
4. Public discovery feed and search.
5. Private ownership verification and claim requests.
6. Secure messaging and safe handover process.
7. User profiles, notifications, and successful reunions.
8. Admin dashboard, moderation, and security hardening.
9. End-to-end testing and deployment.

## Backend development

### Requirements

- Python 3.12+
- Install dependencies: `python -m pip install -r requirements.txt`
- Run locally: `uvicorn app.main:app --reload`
- API documentation: `/docs`
- Health check: `/health`

The default local database is SQLite at `./foundx.db`. Set `DATABASE_URL` to use another SQLAlchemy-supported database. Local databases, virtual environments, environment files, and user-uploaded media are excluded from Git.

### Tests

Run the test suite with:

```bash
pytest
```

## Current implementation status

The initial backend foundation exposes a welcome route and a health check. The existing item model is a starting point only; the full reporting, image upload, search, claim verification, messaging, moderation, and frontend journeys are planned roadmap work and should not be considered implemented yet.
