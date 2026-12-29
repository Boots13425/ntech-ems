# Implementation status

## Daily Activity Reports employee interface - 29 December 2026

- Added Operations > Daily Reports, the current/past-day editor and My Reporting History using the existing backend APIs and design components.
- Supports all six sections, imported EMS activities, multiple manual items, explicit None today responses, draft saves, multiple uploads, links to authorised task evidence and a separate submission preview.
- Returned reports display Manager feedback and allow explained corrections/resubmission. Submitted/accepted reports are read-only. Employee ownership, CEO route exclusion, version-conflict handling and unsaved-edit warnings apply.
- TypeScript/production/PWA build passed. Daily-report backend tests: 11 passed. Real browser/API workflow passed on the isolated test database, including mobile form/history, documents, corrections, accepted locking, stale edits, own-report access and no duplicate tasks.
- No new migration or application data changes. Work schedule/deadline remain unconfigured as requested. No Manager/CEO interface, PDF generation or report notification implementation. See [Daily Activity Reports](DAILY_REPORTS.md).


## Daily Activity Reports backend foundation — 29 December 2026

- Added report sections, manual and idempotently imported employee activity entries, evidence associations and immutable revision/review history. Reports reference existing users, tasks, organizations and opportunities.
- Implemented Draft → Submitted → Returned for correction / Accepted, employee-owned correction/resubmission, required section validation, preserved first/latest submission timestamps, late submission support, independent Manager review and CEO read-only access.
- Added a minimal effective-dated calendar/approved-exception backend because no calendar/leave register existed. Per user instruction it remains unconfigured; no schedule, holidays, leave or deadlines were invented. Exempt dates do not create missing-report obligations.
- Six additive tables and protection triggers in `0013_daily_reports`; migration applied to the application database, schema comparison clean, readiness handler returned 200. Application report/calendar tables remained empty after migration.
- Full backend suite: 123 passed; expanded report suite: 11 passed, including three additional permission/timezone/migration cases. Existing task upload validation was extracted into a shared service and its regression tests passed.
- No frontend interfaces, PDF generation, report notifications or management analytics added. Management calendar input and API restart where needed remain operational steps. See [Daily Activity Reports](DAILY_REPORTS.md) for endpoints, changed files, policy boundaries and verification details.

## Task and activity management — 28 December 2026

- Implemented: central task dashboard/My tasks, existing organization/opportunity links, one owner and separate contributors, five statuses, notes/next actions, evidence, critical blockers, independent deadline approvals and retained history. Organization/opportunity detail pages offer direct task creation.
- Security: backend action permissions and task/parent-record scope apply to lists, counts, mutations, downloads and notifications. Optional Task Coordination responsibility gives selected leads scoped management without cross-team access. Technical administration alone adds no business visibility.
- Automation: existing private notification service and worker handle assignments, critical blockers, deadline requests/decisions, completion and deduplicated upcoming/overdue reminders.
- Migration `0012_tasks` is additive. Five task tables reference existing records and attachment storage. It adds task permission defaults and an unassigned Task Coordination responsibility. Existing follow-ups remain unchanged. Review role defaults before production rollout.
- Verification: 115 backend tests passed, including migration preservation/schema comparison, refused destructive rollback, scoped-lead isolation and attachment access revocation. TypeScript/production build, the task desktop/mobile workflow (including departure handover), and all three existing-app browser regression checks passed. Details are recorded in [Task management](TASKS.md).
- Application database upgraded to `0012_tasks` on 28 December 2026 at the user's request. Alembic confirmed head and no pending schema operations. No application data reset was performed. Automated tests used a separate guarded database and temporary servers; application restart and real staff acceptance remain separate from migration verification.
- Deferred by the user: project, Edmapra product and operational-activity links until their record registers exist. Daily reports, the central knowledge catalogue and Growth Lab are outside this phase. No antivirus service or new restore drill was introduced.
- Setup, APIs, permission mapping, limits and rollback procedure: [Task and activity management](TASKS.md).

## Shared opportunity logbook - 18 November 2026

- Implemented: dated meeting/call/proposal/agreement/progress entries with participants, outcomes, author, and recorded time; append-only corrections; paginated timeline with staff/automatic filters.
- All users with Opportunities permission can follow company-wide progress. Management and the assigned owner retain exclusive editing rights; only management assigns owners. Recipient notifications retain their assignment restrictions.
- Tasks expose planned, in-progress, and completed work. An activity can create its follow-up atomically, with retry deduplication and existing owner-based due/overdue reminders.
- Automatic entries cover creation, assignment, detail/stage changes, task history, linked campaign actions, sending outcomes, and new replies. Email bodies remain in Campaigns.
- Migration `0008_opportunity_logbook` applied locally; schema check passed and all five existing opportunity audit events were preserved in the timeline. Local health reports ready.
- All 94 backend tests, frontend typecheck/build, and three browser checks passed, including staff meeting entry, follow-up creation, task start/completion, cross-user viewing, and mobile overflow. Browser verification uses the isolated test database; no live customer emails were sent.
- Existing installations need the migration, frontend build, and API restart. See [Opportunities](OPPORTUNITIES.md).

## Backup module - 5 November 2026

- Implemented: CEO-only Backup navigation/page and Settings link, Monday 12:00 Africa/Douala scheduling, manual durable queue, catch-up after downtime, interrupted-job history, encrypted verified downloads/checksums, audit events, and retention of eight successful module archives.
- Migration: `0007_backups`, applied locally; `alembic check` reports no new operations. Existing encryption keys/configuration are preserved. A verified encrypted application backup was taken before migration.
- Verification: 90 backend tests passed (11 backup tests), frontend typecheck/build passed, and a real browser flow passed on desktop/mobile with a manual PostgreSQL backup, downloaded checksum comparison, and staff access denial. Tests use an isolated database and temporary archive storage.
- Full restore drill attempted but not completed: the PostgreSQL administrator connection requires authentication unavailable to this session. No recovery target or existing data was overwritten. Run the documented restore drill with authorized administrator authentication.
- Operation: scheduler starts with the API; the host must remain running/awake. External failure alerts and offsite replication remain deployment tasks. See [Backup and recovery](BACKUP_RECOVERY.md) for the exact setup and recovery procedure.

## Opportunities and follow-up work

- Implemented: pipeline, estimates by currency, close date/loss reason, management-only owner assignment, staff-scoped work, task scheduling/completion, due/overdue notifications, and audit history.
- Email stays in Campaigns: conversation conversion and linked composition reuse existing contacts, templates, preview, approval, queues, suppression, and reply handling.
- Migration: `0006_opportunities`; the Staff role gains scoped Opportunities access. See `docs/OPPORTUNITIES.md`.
- Verification: 79 backend tests passed; production build/typecheck and browser regression passed. Browser covered staff submission, management assignment, task completion, mobile layout, and returning from linked campaign composition. Fixed selector labels and linked-campaign cache refresh found during browser verification.
- Local activation: migration applied and schema comparison clean; both existing 5200/8100 and 5202/8102 launchers restarted with their original ports. No sample opportunities or customer emails created.


## Private in-app notifications - 28 October 2026

- Persistent recipient-specific inbox, unread badge/filter, pagination, single/all read actions, and campaign/settings navigation. Refreshes every 15 seconds.
- Submission alerts target active authorized CEO/Manager reviewers; decisions/status changes and replies target the campaign owner. Account/password events target the affected user only.
- Server-enforced recipient isolation and current permissions, transactional inserts, reply deduplication, and no sensitive credential content.
- Migration `0005_notifications` includes pending-approval backfill. See `docs/NOTIFICATIONS.md` for deployment and recipient rules.
- Verified: backend notification/security/campaign regression, TypeScript/production build, and real browser/API/database staff submission -> reviewer alert/approval -> owner alert/read persistence. Reply ingestion creates one owner alert even on replay.


## Email campaigns — 22 October 2026

- Implemented: PostgreSQL campaign/template/recipient/approval/outbound/inbound/suppression/sync records; scoped APIs, strict personalization, approvals, durable sending, threaded follow-ups, IMAP synchronization, manual outcomes and suppression. React overview/editor/templates/details and CEO incoming-mail settings are integrated.
- Modified: campaign models/API/services/worker, automatic API-owned runner (`services/campaign_runtime.py`), migrations `0003_campaigns`/`0004_campaign_runtime`, auth permission refresh, campaign UI health/queue indicators, settings/routes, LAN startup message, browser/test harness and operating guide.
- Delivery repair: API startup now starts the worker automatically; launch/resume wakes it. Added persisted heartbeat and visible processing/mailbox health. Existing approved-but-unlaunched campaigns remain unsent. Pause holds initial emails and follow-ups while reply synchronization continues; resume preserves original due dates.
- Access repair: `campaigns.read` grants company campaign/history viewing. Staff cannot change another employee's campaign; editing and launch remain owner/manager restricted. Browser permissions refresh within 15 seconds. Browser test verifies CEO granting/revoking Staff campaign reading without signing in again.
- Gmail repair: live diagnostics found the actual reply at INBOX UID 7797 behind a scanner stuck at UID 3194. Scanner now uses the campaign date window, batched headers and relevant bodies only, discovers localized Gmail All Mail via `\All`, and excludes own sent messages. Versioned cursor replay safely recovered the existing response without duplicating messages.
- Verified: full backend regression passed 55 tests, then expanded campaign tests passed all 24 (57 distinct tests across runs); production build passed. Full browser regression including Staff grant/read/revoke passed in 49.8 seconds, alongside campaign, settings/local SMTP sink, MFA, organization/contact, mobile and offline flows. Test database records cleaned up. Production/test schemas migrated to `0004_campaign_runtime`.
- Live evidence: EMS restarted at port 5200/API 8100 with automatic worker. Gmail sync caught up (UID 8610 at first verification), error cleared and heartbeat healthy. `Requesting for the partnership` has 1 recorded reply and recipient outcome `replied`; `ANOTHER REQUEST` has no matched reply and retains its scheduled follow-up. Existing outgoing counts remain 2 accepted and 1 queued; no extra test campaign was created or sent.
- Integration limits: IMAP password/app-password authentication; Gmail All Mail and generic-provider INBOX supported. HTML-only content is flagged for mailbox review; attachments are not processed. Actual future follow-up timing is exercised with isolated tests, not by accelerating the user's live schedule.
- Operating guide: `docs/EMAIL_CAMPAIGNS.md`. Normal API startup includes delivery and reply checking. Optional standalone service is for deployments with `CAMPAIGN_WORKER_ENABLED=false` on the API.
- Next: no implementation blocker; normal operation will check new Gmail replies and send eligible scheduled follow-ups automatically while the server runs.

Foundation scope, 20 October 2026. No fabricated business records or default credentials are installed.

## Implemented

- [x] Responsive React/TypeScript/Tailwind/shadcn interface, sidebar/drawer, profile, protected navigation.
- [x] Dashboard, staff, organization/contact management, partner/customer filtered views, security settings.
- [x] Honest upcoming states for projects, reports; campaign module added above.
- [x] PWA manifest/icons, public-asset-only worker, offline errors, install/update handling.
- [x] PostgreSQL/Alembic models, real readiness, structured logs, sanitized errors.
- [x] Argon2id, cookie sessions, mandatory TOTP, single-use recovery, CSRF/origins, throttling.
- [x] CEO bootstrap, staff provisioning/deactivation, role/responsibility assignment, temporary-password replacement.
- [x] Backend functional/record permissions, configurable Manager/Staff roles.
- [x] Organization create/view/update/archive, deduplication, search/filter/sort/pagination, contacts/history.
- [x] Database-derived relationship/staff counts and activity.
- [x] Encrypted backups, archive verification, guarded empty-target restore utilities.
- [x] LAN startup for development/build preview, automatic IPv4 discovery, per-run explicit origins, same-origin API proxy, a Windows local-subnet firewall helper, and reuse of verified healthy instances on repeated starts.

## Verification

- [x] Migration applied to application and isolated test databases.
- [x] 14 backend tests passed: auth/MFA/recovery/replay, sessions, CSRF/origins, roles/staff, ownership, organizations/contacts, metrics/audit, throttling, validation redaction.
- [x] TypeScript check and production build including the generated service worker.
- [x] Browser workflow passed: password login, authenticator enrollment/verification, recovery-code acknowledgement, organization/contact creation and edits, partner/customer views, staff/upcoming pages, mobile drawer and no horizontal overflow.
- [x] Manifest/icons/active service worker, no Chromium installability errors, no API responses in Cache Storage, no localStorage credentials, and offline reload/reconnection passed.
- [x] Encrypted backup restored into a separate recovery database; migration revision and record counts matched across all 19 model tables.
- [x] LAN discovery/configuration and existing-instance checks passed (9 tests); backend suite passed again (14 tests), and browser workflows passed on both loopback and the detected LAN IPv4 address, including foreign-origin rejection. Repeated startup from the backend directory was verified against the existing frontend on 5173. Windows frontend firewall rules were installed and verified with local-subnet scope. A second physical device/router path remains to be checked.

Screenshots of desktop/mobile dashboards and organization detail were visually inspected. Verification records were confined to the test database and removed afterwards. The application database contains access configuration only; create the real CEO with the documented bootstrap command.

## Deferred

- Email activation/password-reset links and provider integration; activation is currently administrator controlled, with saved-code MFA recovery.
- Advanced partner intelligence, customer requirements, eligibility/KNN, agreements.
- OAuth-only incoming-mail provider adapters, advanced campaign analytics, distributed high-throughput workers.
- Finance, projects/delivery tasks, reports/exports.
- Responsibility-permission editing UI, global audit viewer, archive recovery UI, history UI beyond recent 30 events.
- Ubuntu production/TLS, offsite replication, external monitoring, production recovery sign-off. Local scheduling and retention are implemented above.
