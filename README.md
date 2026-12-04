# HAKI — ACC Case Management System

HAKI is an AI-assisted case-management platform for Kenya's Advocates Complaints Commission. This repository is at **Milestone 4: AI and institutional intelligence**.

## Repository structure

```text
backend/       Django REST API
frontend/      React + TypeScript web application
docker-compose.yml
.env.example
```

## Backend setup

Requirements: Python 3.12+ and PostgreSQL 16+ (or Docker Compose).

```sh
cp .env.example .env
docker compose up -d db
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

PostgreSQL verification:

```sh
docker compose ps
docker compose exec db pg_isready -U haki -d haki
cd backend
python manage.py migrate
python manage.py test
```

The repository database configuration has been verified with PostgreSQL 16. The test
runner creates a separate PostgreSQL test database and passes the complete Django suite.

## Containerized local deployment

```sh
cp .env.example .env
docker compose up -d --build
curl --fail http://127.0.0.1:5173/api/health/
```

The frontend is available on `http://127.0.0.1:5173` and proxies `/api/` and `/media/`
to the Django backend. PostgreSQL data and uploaded evidence use Docker volumes.

Before production deployment, replace development secrets and credentials, set
`DJANGO_DEBUG=False`, configure a real public hostname and allowed hosts, provide TLS,
and configure durable backups for PostgreSQL and the media volume.

The API is available at `http://127.0.0.1:8000/api/`. Local development uses the PostgreSQL service configured in `.env.example`. The settings also support SQLite when `DATABASE_URL` is unset, which is useful for isolated tests.

## Frontend setup

Requirements: Node.js 20+.

```sh
cd frontend
cp .env.example .env
npm install
npm run dev
```

The React application is available at `http://localhost:5173` and uses the Django API for
registration, login, JWT authentication, and the current-user profile.

### Initial API

- `GET /api/health/` — liveness check.
- `GET /api/schema/` — OpenAPI schema.
- `GET /api/docs/` — Swagger UI documentation.
- `POST /api/auth/register/` — register a complainant account. Public registration cannot select a privileged role.
- `POST /api/auth/invitations/accept/` — activate a role-specific account using a one-time invitation link.
- `GET|POST /api/auth/admin/invitations/` — authorised administrator lists invitations or creates an invitation.
- `POST /api/auth/admin/invitations/<id>/revoke/` — revoke a pending invitation.
- `GET /api/auth/admin/users/` — list user accounts for authorised account administrators.
- `POST /api/auth/admin/users/<id>/role/` — change an account role, with the change audited.
- `POST /api/auth/admin/users/<id>/active/` — suspend or reactivate an account, with the change audited.
- `GET /api/auth/admin/audit/` — view account provisioning and role/status change audit history.
- `POST /api/auth/token/` — obtain a JWT access/refresh pair (`username`, `password`).
- `POST /api/auth/token/refresh/` — refresh an access token.
- `GET /api/auth/me/` — retrieve the authenticated user's profile and role.
- `GET|POST /api/complaints/` — list accessible complaints or submit a complainant complaint.
- `GET /api/complaints/<id>/` — retrieve a complaint and its evidence/history.
- `POST /api/complaints/<id>/screen/` — ACC officer screening and handling-lane classification.
- `POST /api/complaints/<id>/assign/` — ACC officer case assignment.
- `GET /api/complaints/<id>/assignments/` — view team assignment history on an accessible case.
- `POST /api/complaints/<id>/assignments/` — ACC Officer or Secretary assigns an active role-matched team member.
- `POST /api/complaints/<id>/assignments/<assignment-id>/end/` — end an active assignment with a required reason.
- `GET /api/assignable-staff/` — list active case-team accounts for ACC Officers and Secretaries assigning a case.
- `POST /api/complaints/<id>/evidence/` — upload evidence to an accessible complaint.
- `GET|PATCH /api/profiles/complainant/me/` — complainant record.
- `GET|POST /api/profiles/advocates/` — advocate records for ACC officers.
- `GET|PATCH /api/profiles/advocates/me/` — advocate record for an advocate account.
- `GET|PATCH /api/complaints/<id>/investigation/` — investigation management for authorised officers.
- `GET|POST /api/complaints/<id>/notices/` — notices and reminders for a complaint.
- `POST /api/notices/<id>/acknowledge/` — recipient acknowledgement.
- `GET|POST /api/complaints/<id>/offers/` — reconciliation offers and counteroffers.
- `POST /api/complaints/<id>/offers/<offer-id>/status/` — offer status update.
- `GET|POST|PATCH /api/complaints/<id>/settlement/` — settlement and payment tracking.
- `GET|POST /api/complaints/<id>/decision/` — human-approved commissioner decisions.
- `GET|POST /api/complaints/<id>/appeals/` — appeal submission and review.
- `POST /api/complaints/<id>/appeals/<appeal-id>/review/` — commissioner appeal review.
- `GET|POST /api/complaints/<id>/referrals/` — referral tracking.
- `GET|POST /api/complaints/<id>/compliance/` — compliance tracking.
- `GET /api/complaints/<id>/audit-log/` — privileged audit trail.
- `GET|POST /api/complaints/<id>/ai-outputs/` — traceable mock-AI output generation and review queue.
- `POST /api/complaints/<id>/ai-outputs/<output-id>/review/` — authorised human approval or rejection.
- `GET|POST /api/complaints/<id>/assistant/` — case-scoped mock assistant conversation and source-linked suggestions.
- `POST /api/complaints/<id>/assistant/actions/<action-id>/review/` — edit, accept, or reject a proposal; accepted task proposals create an audited task.
- `GET /api/tasks/?complaint=<id>` — list tasks visible to the authenticated ACC operations role.
- `GET|PATCH /api/tasks/<id>/` — view or update an accessible case task.
- `GET /api/institutional/dashboard/` — institutional backlog and oversight metrics.
- `GET /api/institutional/reports/quarterly/?year=YYYY&quarter=1-4` — quarterly institutional reporting.

### Milestone 4 safeguards

- AI integration is currently `mock-local`; no real third-party AI provider is configured.
- Mock outputs require a human review and cannot determine guilt, liability, or punishment.
- Repeat-offender values are informational indicators only.
- AI outputs preserve source snapshots and source references for traceability.
- The new case workspace includes English/Kiswahili navigation and tab labels; broader interface translation remains incomplete.
- Proposal review is recorded in the audit trail; accepted and rejected proposals cannot be reopened through the review API.
- Legal-document ingestion and legal-source retrieval are not implemented yet; the current case assistant is not trained on or grounded in legislation. The planned knowledge base will retrieve approved, versioned source passages with citations rather than silently treating uploaded files as model training.

ACC staff accounts must be created or promoted through a trusted administrative process; public registration always creates a complainant.

Authorised account administrators can manage invitations, roles and account status in
**Settings → Accounts & invitations**. Invitations are single-use, store only a token
digest, and expire according to `ACCOUNT_INVITATION_TTL_HOURS` (72 hours by default).
Until an email provider is configured, HAKI returns the activation link to the inviting
administrator for secure manual delivery; it does not claim to send an email. Set
`FRONTEND_BASE_URL` only when the public frontend origin differs from the request origin.
The Django administration site is available at `/admin/` to Django staff/superusers;
its users and account changes are audited too. Creating a Django superuser remains a
trusted bootstrap operation (`python manage.py createsuperuser`).

The account model includes separate Intake Officer, Investigating Officer, Mediator,
Legal Officer, System Administrator and Oversight Reader roles while retaining existing
role values. Case team access is granted per active case assignment and revoked when it
ends. Assignment creation and ending are audit logged. System Administrator and
Oversight Reader roles do not receive complaint-level access by virtue of their role.
Existing ACC Officer, Commissioner and Secretary role access has been retained for
compatibility pending explicit ACC approval of the final access matrix.

### Configuration and security

Copy `.env.example` to `.env` and set a unique `DJANGO_SECRET_KEY` before deployment. `DEBUG` defaults to enabled for local development; production startup rejects the development secret when `DEBUG` is disabled. Never commit `.env` or production credentials.

Workflow transitions, statutory deadline configuration and legal knowledge-base behavior
remain future work. HAKI does not infer statutory deadlines or legal authority.

## Tests

```sh
cd backend
python manage.py test
```
