# Daily Activity Reports

The backend foundation provides database models, APIs, permissions and backend tests. The employee interface uses those existing APIs, authentication, MFA, CSRF protection, employee records and file storage. Manager/CEO interfaces, PDF generation, notifications and management analytics are outside the employee interface phase.

## Report workflow

One `daily_reports` row is allowed per existing employee and report date, enforced by a PostgreSQL unique constraint. Employee identity comes from the authenticated session; clients cannot choose a different owner or change the report date later. Future dates are rejected. Past dates and late submissions are permitted.

Lifecycle:

1. **Draft:** the employee saves partial sections, adds manual work, imports EMS activities and uploads/links evidence.
2. **Submitted:** all five narrative sections must contain text or an active activity entry. Explicit statements such as “No blockers” are valid. Evidence is optional, because not every activity produces a document. Submitted content is frozen while awaiting review.
3. **Returned for correction:** a manager supplies a mandatory reason. The employee uses the correction endpoint with an explanation, which opens a new Draft revision.
4. **Accepted:** an authorised manager accepts a submitted version. The report, its entries and document associations become immutable.

Employees can edit and submit only their own reports. Managers cannot rewrite another employee's content. A manager cannot review their own report; a second authorised manager is needed. CEO access is read-only, including when a CEO is also assigned Manager or extra write permissions. This override applies to creation, saving, import, submission, correction, review, uploads, linking and calendar configuration.

Each write requires the current report `version` and locks the parent row. Stale requests fail with 409. All submission, return, correction, acceptance, draft changes and document changes retain actor, timestamp, reason where applicable and a full content snapshot. The first submission timestamp is never replaced; resubmission updates only the latest submission timestamp. Timestamps in report responses use UTC. Calendar dates and deadlines use Africa/Douala.

Database triggers prevent updating/deleting accepted reports, editing child content outside Draft, moving child records to another report, deleting reports/content, and altering history. Superseded manual activities are marked inactive rather than deleted. SQL constraints complement API validation.

## Sections and real-world work

The narrative fields are `completed_work`, `results_achieved`, `pending_work`, `blockers_decisions` and `next_priorities`. Draft saves preserve omitted fields. Each manual entry has a section, text and an optional existing task, organization or opportunity reference. No entity reference is required for offline calls, site visits, administrative work or other activities not otherwise recorded in EMS.

Creation imports EMS activities by default (`populate: false` opts out); `/populate` imports subsequent activity on demand. The import uses the employee's own task events and opportunity logbook events during that Cameroon calendar day, subject to current source access. It does not claim all activity on a shared task as the employee's work. References point to the original records; the report only snapshots descriptive activity evidence. It never creates duplicate tasks, organizations or opportunities.

Task events are placed in completed work, pending work or blockers according to their recorded status; opportunity activities are recorded as completed activities. Recorded notes/outcomes/next actions are included as available. The employee reviews these entries and fills the remaining sections. Import never overwrites manual summaries. Unique source constraints make repeat imports idempotent. Excluded automatic entries remain retained and are not reimported. Supplying `entries` replaces only the manual-entry set; omitted `entries` preserves it.

Organizations cover existing prospects, customers and partners. Projects and other unimplemented entity registers are not invented; project IDs are rejected until real project records exist.

## Calendar and approved leave

No working calendar or leave register existed in this checkout. Per the user's instruction, **the working schedule and due time are left unconfigured**. No default workweek, holiday, leave record or reporting deadline is seeded.

Reports can still be saved and submitted without a configured schedule. `due_at`, `late`, `next_working_date` and the missing-report obligation are unknown (`null`) rather than guessed. Managers can configure an effective-dated workweek and local due time through the backend. Calendar versions are append-only; a later effective date supplies the next version. Existing submitted/accepted snapshots retain their calendar context.

`report_day_exceptions` records company-wide or employee-specific non-working dates, additional working dates, and existing approved leave. Approved leave requires an employee and an approval reference; this is a record of an approval made elsewhere, not a new leave request/approval system. Exceptions can be revoked with a reason and actor/timestamp, not deleted. Approved leave and non-working exceptions take precedence over working-day overrides.

`GET /calendar/day` evaluates a single authorised employee/date: whether work is required, the deadline, next known working day and whether a submission is missing after the deadline. This is an obligation primitive, not an analytics dashboard or bulk absence report. Exempt dates never become missing-report obligations. Voluntary reports on exempt dates are allowed but have no due time or late flag. No obligations are inferred before account creation, for currently inactive staff or for CEOs. Historical employment periods are not reconstructed because no employment/leave-history integration exists. Next-working-date lookup searches up to 366 days and returns null if none is known.

## Permissions and confidentiality

| Permission | Purpose |
|---|---|
| `daily_reports.read` | Read authorised reports, history and evidence |
| `daily_reports.write` | Create/edit/submit/correct own reports and manage draft evidence |
| `daily_reports.review` | Accept/return submitted reports; requires Manager role |
| `daily_reports.all` | Read other employees' reports, subject to source restrictions |
| `daily_reports.calendar` | Record calendars/approved exceptions; requires Manager role |

Migration defaults: Staff get read/write; Manager gets all five; CEO gets only read/all. Existing non-report permission choices remain unchanged. Technical access administration and Task Coordination do not themselves confer report access or review rights.

Read scope applies to detail, lists, history and documents. A report referencing a restricted business record requires access to that source as well, including sources retained in historical/inactive entries. A report is withheld as a whole if a current reader cannot access a referenced record. This deliberately prevents historical snapshots from bypassing source permissions, even after a task is reassigned. Managers reviewing such reports must have the appropriate source access. Inactive accounts lose authentication access, but company reports remain.

## Supporting documents

New evidence reuses the existing immutable `email_attachments` byte storage and the task module's shared upload validation, now factored into `services/file_uploads.py`. Task evidence can also be linked by reference without copying bytes. Both report and original task permissions apply when retrieving linked documents.

Limits: 5 MB per uploaded file, 50 MB total and 100 documents per report. Supported formats and content validation are the same as task evidence. Files download as attachments through authenticated URLs, with download audit events. Report files cannot be fetched or reused through the campaign attachment endpoint, even by their uploader. No new file store, public URL scheme, antivirus service or notification pipeline is introduced. Files are included in the existing PostgreSQL backup.

## Endpoints

All routes are under `/api/daily-reports` and require authenticated MFA-complete sessions. Mutations require CSRF tokens.

| Method/path | Purpose |
|---|---|
| `GET /` | Scoped historical listing; employee/date/status filters and pagination |
| `POST /` | Create own report for `working_date`, optionally populate |
| `GET /{id}` | Current report, active entries and documents |
| `PUT /{id}` | Save partial Draft fields/manual entries; requires `version` |
| `POST /{id}/populate` | Import employee activity idempotently; requires `version` |
| `POST /{id}/submit` | Validate and submit current Draft |
| `POST /{id}/review` | Manager decision: Accepted or Returned for correction |
| `POST /{id}/correct` | Reopen returned report for correction with reason |
| `GET /{id}/history` | Paginated immutable revision snapshots |
| `POST /{id}/documents?version=…&name=…` | Upload raw file bytes to own Draft |
| `POST /{id}/documents/link` | Link authorised `task_evidence_id` to own Draft |
| `GET /{id}/documents/{document_id}` | Authorised, audited download |
| `GET/POST /calendar` | Read versions / add an effective-dated calendar |
| `GET /calendar/day?working_date=…` | Single-date obligation and next-working-date lookup |
| `GET/POST /calendar/exceptions` | Read / record approved calendar exceptions |
| `POST /calendar/exceptions/{id}/revoke` | Revoke with a mandatory reason |

Review/correction bodies include `version` and `reason`; review also includes `decision`. Submission/import need only `version`. Staff cannot submit another employee ID in create/save bodies. No report deletion, accepted-report editing, export, notification or analytics endpoints are provided.

## Database and files

Migration `0013_daily_reports` adds six tables: `daily_reports`, `daily_report_entries`, `daily_report_documents`, `daily_report_history`, `report_calendars`, `report_day_exceptions`; it also adds report permissions and database protection triggers. Existing employee, organization, opportunity, task and attachment tables are referenced, not copied or replaced.

Implementation files:

- `backend/app/models.py`: models, foreign keys, uniqueness/check constraints and indexes.
- `backend/app/report_schemas.py`: strict request validation and section definitions.
- `backend/app/services/daily_reports.py`: scope, calendar evaluation, activity import and snapshots.
- `backend/app/api/daily_reports.py`: versioned report/calendar/document endpoints.
- `backend/app/services/file_uploads.py`: existing task validation extracted for reuse.
- `backend/app/api/tasks.py`: uses the shared validator; task behavior retained.
- `backend/app/services/email_attachments.py`: prevents report-file access through campaign routes.
- `backend/app/core/permissions.py`, `backend/app/main.py`: access defaults, router and schema readiness.
- `backend/alembic/versions/0013_daily_reports_daily_reports.py`: additive migration and protection triggers.
- `backend/tests/test_daily_reports.py`: functional, security, calendar and history tests.

## Migration and validation

From `backend`, apply with `.\.venv\Scripts\python.exe -m alembic upgrade head` and check with `.\.venv\Scripts\python.exe -m alembic check`. The migration adds no report/calendar/leave business records. No reset is required. Restart the existing API to load the routes if it is not using reload.

Run `.\.venv\Scripts\python.exe -m pytest -q` for the guarded test database. Never point the test URL at the application database. Downgrade refuses to drop report or calendar records; retain the additive schema and use a forward fix once business records exist. Existing permission configuration is retained on an empty-schema downgrade.

Validation completed on 29 December 2026:

- Full backend regression suite: **123 passed**. After adding three further coverage cases, the expanded daily-report suite passed **all 11 tests**.
- Tests cover ownership, strict request validation, CEO read-only precedence, review/correction history, accepted/submitted content protection, uniqueness/stale writes, unknown calendars, weekends/approved leave/holidays, late timestamps, manual activities, idempotent imports, Cameroon day boundaries, document reuse and confidentiality, source-access revocation, and migration preservation.
- The test database downgrade/upgrade preserved existing organization records. Downgrade with report history was refused; the report remained readable. Schema comparison passed.
- Applied `0013_daily_reports` to the configured application database. Alembic reported no pending schema operations. Calling the API readiness handler against that database returned **200 / ready**. This verifies the application code and database, not a restarted deployed HTTP process.
- Confirmed zero calendar versions, zero exceptions and zero daily reports in the application database immediately after migration. No default schedule, leave records or sample reports were introduced.
- No frontend, PDF, notifications, analytics, production deployment or browser work was added. The shared file-validator extraction was covered by existing task/attachment regression tests.

Outstanding configuration: management must supply the workweek, due time and any approved leave/holiday exceptions. Until then, reports remain usable but deadline/lateness/missing-obligation values are unknown. Project linking remains unavailable until a real project register exists. If the API is running without automatic reload, restart it to load the new routes. A manager's own report requires a different authorised manager for review; CEO access remains read-only.

## Employee interface

Open **Operations > Daily Reports** (`/daily-reports`) for today's report in Africa/Douala. Choose a previous date to record past work. Creation is explicit and imports available EMS activity; the unique employee/date constraint prevents duplicates. `/daily-reports/:id` opens a saved report. `/daily-reports/history` lists only the signed-in employee's reports with status/date filters and paginated feedback/history.

The five required sections support notes, multiple manual items and an explicit **None today** response. Supporting documents are optional. Imported activities retain links to their original EMS records. Refresh imports subsequent activity without duplicating it; exclusions are retained in history and can be undone before saving. Manual pending work never creates tasks.

Use **Save draft** throughout the day. Multiple uploads run sequentially and retain successfully saved files if a later upload fails. **Link existing EMS document** searches accessible task evidence, the existing document source supported by the backend. **Review before submission** saves and validates the draft, then opens a preview requiring a separate **Submit report** action.

Returned reports display Manager feedback and require a correction explanation before editing. Submitted and accepted reports are read-only. The history page includes submission dates, Manager feedback and preserved submission/review snapshots. All timestamps are displayed in Africa/Douala. With no configured calendar the interface displays no guessed deadline or late flag.

The interface checks employee ownership even for Managers who have broader backend read access. CEO accounts do not receive this employee interface. Server permissions remain authoritative. Version conflicts preserve local text and offer an explicit reload; browser close/reload and in-page link/date changes warn about unsaved edits. Drafts are saved to the server, not browser local storage.

Interface files: `frontend/src/pages/daily-reports.tsx`, `frontend/src/features/daily-reports/types.ts`, `editor.tsx`, `report-view.tsx`, `document-picker.tsx`, route registration in `frontend/src/main.tsx`, and the Operations navigation in `frontend/src/layouts/app-layout.tsx`.

Verification commands (from their respective directories):

- Frontend: `npm.cmd run build` (TypeScript, production build and PWA).
- Backend: `.\.venv\Scripts\python.exe scripts/check_e2e.py --daily-reports` (real browser/API checks against the guarded disposable `_test` database; temporary servers are stopped afterwards).
- Backend: `.\.venv\Scripts\python.exe -m pytest tests/test_daily_reports.py -q`.

No new database migration is required by the employee interface.

Employee-interface validation on 29 December 2026: production/PWA build and typecheck passed; 11 daily-report backend tests passed; the browser/API workflow passed with desktop/mobile screenshots, multiple manual entries, None today, uploads and linked-file downloads, submission/correction/acceptance, history, duplicate prevention, ownership/CEO checks and stale edits retained after conflict. The test harness stopped its servers and cleaned only its isolated test records.
