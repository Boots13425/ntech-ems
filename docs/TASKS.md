# Task and activity management

## Implementation checklist

- [x] Inspect React/FastAPI/PostgreSQL, permissions, organizations, opportunities, notifications and attachments.
- [x] Add task schema and additive migration.
- [x] Implement scoped APIs, lifecycle, history and deadline approvals.
- [x] Integrate evidence storage and private notifications.
- [x] Build task workspace using existing interface components.
- [x] Complete final regression verification and deployment documentation.

## Scope and architecture

This phase implements Section 2, using Sections 6 and 7 of the supplied requirements as access and dashboard guidance. Daily reports, Growth Lab and the document catalogue are separate phases. The user explicitly deferred project, Edmapra product and operational-activity links until their registers exist. Organization links reuse customer/prospect/partner classifications. Opportunity links reuse the existing opportunities table.

Existing opportunity follow-ups retain their records and API behavior. New central tasks have explicit ownership, contributors and approval history; no historical follow-up is copied or assigned an invented owner/outcome.

Task visibility requires task read permission, an assignment (owner/contributor) or explicit cross-team permission, and access to the linked record. Leads can receive management actions on their assigned tasks without receiving company-wide access. Technical access administration grants no task access itself.

## Everyday use

Open **Task management → New task**, or **Create linked task** on an organization or opportunity. Search selects an existing record directly. The creator and assignment time are automatic; new tasks start Planned. Staff create their own tasks. A user with assignment permission can select one owner and optional contributors who already have access to the linked record.

Use **My tasks** for owned and contributed work. The dashboard also offers active, overdue, due today, next seven days, blocked and completed views. Search, priority/status filters, sorting and pagination run on the server. Counts always use the user's authorised scope.

Open a task to use its four sections:

1. **Overview:** expected result, business link, participants, next action and deadline requests.
2. **Progress and notes:** timestamped updates, next actions, percentage, blockers and completion outcome.
3. **Attachments and evidence:** upload one or several files and download authorised evidence.
4. **Activity history:** paginated event history, newest first, with actor and timestamp.

The five statuses are Planned, In Progress, Blocked, Completed and Cancelled. Blocked and Cancelled require a reason. Mark a blocker critical to alert authorised management. Completion requires an outcome, records the server timestamp and sets progress to 100%. Upload evidence before closing. Completed/cancelled tasks cannot be edited or deleted through the task API; create a follow-up task for further work. A pending deadline request must be approved or rejected before closing.

Dates use **Africa/Douala**. A task becomes overdue the day after its due date, only while open. An overdue flag never replaces the task status.

## Deadlines and accountability

Request an adjustment with the proposed date and reason. The existing deadline remains effective until a different user with `tasks.deadline.approve` and task access approves. Self-approval is rejected, including for the CEO. Rejections also require a review note. Only one pending request is allowed per task. Concurrent/stale updates return HTTP 409 rather than overwriting another person's changes.

Every request retains the original deadline, deadline at request time, requested date, effective approved date, reason, requester, reviewer, decision and timestamps. Assignment changes also require a reason. Former participants lose task/download/notification access unless another explicit permission still authorises it. Their historical work remains available to authorised successors.

## Permissions

| Permission | Effect within the user's visible task scope |
|---|---|
| `tasks.read` | Read tasks, evidence and history |
| `tasks.create` | Create tasks; without assignment permission, assign only to self |
| `tasks.assign` | Change owner/contributors with a reason; select eligible staff |
| `tasks.update` | Record progress, blockers, completion and deadline requests |
| `tasks.evidence` | Upload supporting files to an open task |
| `tasks.deadline.approve` | Approve/reject another user's deadline request |
| `tasks.all` | Cross-team task visibility, still subject to linked-record access |

Migration `0012_tasks` adds these capabilities without removing existing permissions. CEO and Manager receive all seven task capabilities; Staff receive read/create/update/evidence. Review this mapping with the CEO before deployment, especially whether existing Manager accounts represent authorised operations management. Existing Settings → Role permissions can adjust Manager/Staff grants.

The new **Task Coordination** functional responsibility grants task actions and deadline review, but **not** `tasks.all`. An authorised staff administrator can assign it to selected leads. Nobody receives that responsibility automatically. Leads must own or contribute to a task to see/manage it. No portfolio/project hierarchy is invented for the deferred modules.

Linked organizations follow `organizations.read`, ownership and `organizations.all`, and archived organizations are excluded just as they are in the existing directory. Existing opportunity read access follows `opportunities.read` (the existing opportunity module currently shares read access among holders); task assignment scope is applied in addition. Assignment never silently grants access to an organization. If a participant lacks parent-record access, assignment is rejected. Inactive staff cannot authenticate; retained tasks can be reassigned by authorised management.

`access.manage` alone confers no task visibility or business approval rights. Search, aggregate counts, task IDs, attachment IDs and notification inboxes all enforce the same task scope. Sessions, MFA and CSRF protection are unchanged.

## Evidence storage and notifications

Task files reuse the existing immutable, database-backed `email_attachments` storage, through `task_evidence` associations. The historical table name does not grant campaign access: task files are blocked from email attachment retrieval/linking, including for their former uploader. Every task download rechecks current parent-task access and records an audit event. Files download as attachments, with no active-content preview or public URL.

Limits: 5 MB per file, 50 MB total per task. Allowed formats reuse the existing PDF, DOCX, XLSX, PPTX, TXT, CSV, PNG, JPG/JPEG, GIF and WebP list. Uploads are streamed with a size cap. Filename paths/control characters, empty files, disallowed extensions, invalid image/PDF signatures, binary-as-text and Office files with macro entries are rejected. Format checks are not malware scanning; no antivirus/quarantine service is installed by this phase. Server/storage capacity and retention still require operational monitoring. Files and metadata are included in the existing PostgreSQL backup because no separate storage system was introduced. This implementation does not claim a new backup restore drill.

Assignment/contributor, critical-blocker, deadline-request/decision and completion notifications are written in the same transaction through the existing private notification service. Notifications are filtered again when read, so revoked access hides older alerts too. Critical-blocker alerts go only to visible-task reviewers with approval permission.

The existing campaign worker also checks central task reminders, independently of whether SMTP is configured. Keep `CAMPAIGN_WORKER_ENABLED=true` on the running API (or run the existing worker process). A task receives one upcoming reminder within three days of its deadline and one overdue reminder; repeated worker ticks do not duplicate them. Approved deadline changes reset the reminder cycle. A restart catches up due work. Completing or cancelling stops reminders. Delivery is in-app, not an external email/SMS escalation.

## Database and API changes

The additive migration creates `tasks`, `task_contributors`, `task_activities`, `task_deadlines` and `task_evidence`; it adds foreign keys, status/priority/progress/completion/link constraints and indexes, including one pending deadline request per task. Existing organizations, opportunities, follow-ups and files are retained. Task history has no update/delete endpoint.

| API under `/api/tasks` | Purpose |
|---|---|
| `GET /`, `POST /` | Scoped search/dashboard/pagination; create Planned task |
| `GET /links`, `GET /people` | Accessible business-record search; eligible assignment candidates |
| `GET /{id}`, `GET /{id}/history` | Task details and paginated history |
| `POST /{id}/progress` | Versioned progress, status, notes and outcome |
| `POST /{id}/assignment` | Versioned ownership/contributor adjustment with reason |
| `POST /{id}/deadlines` | Request deadline adjustment |
| `POST /{id}/deadlines/{request_id}/decision` | Independent approval/rejection |
| `POST /{id}/evidence` | Bounded authenticated upload |
| `GET /{id}/evidence/{evidence_id}` | Scoped, audited download |

Frontend: `pages/tasks.tsx` contains the dashboard, creation form, details, evidence and linked-task cards. Routing/navigation are extended in `main.tsx` and `app-layout.tsx`; organization and opportunity detail pages embed task cards. Staff management exposes the optional Task Coordination responsibility. Existing components, typography and colour palette are reused.

Backend: task models, request schemas, `services/tasks.py` and `api/tasks.py`; existing notifications, campaign worker and attachment access checks are extended. `/api/health` expects migration `0012_tasks`.

## Deployment (not performed automatically)

1. Review the new role defaults and delegated Task Coordination assignments with the CEO. Review representative organization/opportunity access. No real staff identity is hardcoded.
2. Take and validate a backup using the existing backup procedure. Keep the encryption/recovery keys separately and retain the prior application release. Allow space for the migration, database growth and frontend build.
3. Stop API/worker writers for the maintenance window. Deploy source and, from `backend`, run:

   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m app.cli seed-access
   ```

4. From the repository root, build the interface:

   ```powershell
   npm.cmd --prefix frontend run build
   ```

5. Restart the API and existing worker with the usual environment. For local development, `npm.cmd start -- --port 5200 --api-port 8100` remains supported. Production continues to use the existing HTTPS deployment procedure.
6. Confirm `/api/health` is ready. Sign in as CEO/Manager, Staff and a scoped lead; verify real assignments, linked-record restrictions, evidence downloads, reminders and approval delegation. Refresh existing sessions so the interface sees new permissions. No application database reset or demo-data import is required.

The application database was upgraded from `0011_organization_recipients` to `0012_tasks` on 28 December 2026 at the user's request. `alembic current` confirmed head and `alembic check` found no pending schema operations. The earlier automated tests used the separate guarded test database.

## Rollback

Before any task data is written, stop writers and run `alembic downgrade 0011_organization_recipients` with the backend virtual-environment Python, then restore the prior application release. New permission configuration is intentionally retained rather than deleting grants during rollback. The downgrade refuses to proceed if any task exists.

After tasks exist, retain their schema and evidence. Prefer a forward fix under maintenance. If reverting application code, prepare a compatibility release whose health check accepts the additive `0012_tasks` schema; the unmodified old health check expects `0011` and will report migration required. Keep the current database intact and backed up. A full pre-upgrade database restore must be rehearsed into a separate target and reviewed for post-upgrade records before any production switch; never overwrite current task history as a routine rollback.

## Verification commands

Run sequentially because both backend and browser suites reset only the guarded `_test` database:

```powershell
# From backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/check_e2e.py --tasks
.\.venv\Scripts\python.exe scripts/check_e2e.py
```

Build the frontend before browser tests. The task browser suite uses temporary servers and tests CEO assignment, an employee's mobile workspace, evidence download, critical blocker alerts, independent deadline approval and retained completion evidence. Its screenshots are written to ignored `.verification/tasks-desktop.png` and `.verification/tasks-mobile.png`.

### Results — 28 December 2026

- **115 backend tests passed**, including 11 task tests covering role/action visibility, contributor and linked-record restrictions, dashboard isolation, all five statuses, mandatory reasons/outcomes, timestamped history, stale-write conflicts, deadline approval/rejection and self-approval denial, evidence validation/download revocation, reminders, critical alerts and inactive accounts.
- Migration downgrade/upgrade in the isolated database preserved existing organization/user records. Alembic schema comparison passed. Downgrade with populated tasks was refused and the task remained readable.
- Frontend TypeScript check and production/PWA build passed. Rollup emitted non-blocking annotations warnings from the existing Zod dependency.
- **Task browser test passed** on desktop and a 390px mobile viewport: linked creation, employee progress, file upload/download, critical notification, independent approval, completion retention and removal of an inactive contributor during handover. Desktop/mobile screenshots were inspected; no horizontal overflow was detected.
- **Three existing-app browser regression checks passed**: foundation authentication/MFA, organizations/contacts, campaigns, opportunities/follow-ups, notifications, role changes, local test SMTP, mobile/PWA/offline behavior, and clipboard fallback/denial checks. Updated stale test selectors for the existing Industry dropdown and separate contact recipient selection; those application behaviors were not changed.
- `git diff --check` passed. Temporary verification servers were stopped by the harness, and its test records were cleared. During automated verification, no production deployment, application-database migration, external mail send, physical LAN test or new backup restore drill was performed. The application-database migration was subsequently applied at the user's request, as recorded above.

Remaining activation work: restart the application if needed and validate representative real staff access and role defaults. Other installations still need the documented backup and migration procedure. The deferred entity registers, later reporting/document-catalogue phases and antivirus/retention operations remain outside this task module.
