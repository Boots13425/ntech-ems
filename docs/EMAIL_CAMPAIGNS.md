# Email campaigns

The module uses the existing staff accounts, organization contacts, permissions, audit history and CEO email settings. Messages support downloadable files, inline images and clickable HTTP(S) links. User text is escaped when generating the HTML email; a plain-text version is retained.

## Operation

1. Apply the backend migration: from `backend`, run `.venv\Scripts\alembic.exe upgrade head` on Windows or `.venv/bin/alembic upgrade head` on Linux.
2. In Settings → Email Configuration, the CEO saves authenticated SMTP with STARTTLS or TLS, the company sender identity, and the hourly campaign limit. Configure the incoming TLS IMAP host, port, username and password for the mailbox receiving replies. Existing SMTP credentials are retained when password fields are blank.
3. Run the API and frontend as usual. The API automatically starts campaign processing and mailbox synchronization; no separate terminal or worker command is required. Launch/resume wakes processing immediately, and the worker otherwise polls every 15 seconds. Keep the application server running; closing the browser does not affect it. For a dedicated production worker, set `CAMPAIGN_WORKER_ENABLED=false` on the API and run `deployment/ntech-campaign-worker.service`. PostgreSQL locking prevents overlapping worker instances from duplicating sends.
4. Create a template or campaign. Selecting an organization defaults to one recommended contact; additional contacts require selection. Review each message and submit the draft. CEO/Manager approval is required before launch. Staff may launch their own approved campaigns only with the explicitly assigned `campaigns.launch` permission.
5. Launch from the campaign detail screen. Monitor accepted messages, failures, replies and pending follow-ups. Record phone/WhatsApp responses using the recipient outcome control; every manual outcome stops pending follow-ups. Do Not Contact suppresses the address across campaigns.

Staff with `campaigns.read` can view the company campaign overview, details and conversation history, including campaigns created by the CEO. Reading does not grant editing, approval or launch access: Staff can edit/submit their own drafts and launch their own approved campaigns only with `campaigns.launch`; CEO/Manager retain management access. Permission changes are checked on every API request and refreshed in an open browser within 15 seconds.

## Delivery and replies

- Sending jobs, exact rendered messages, Message-IDs, attempts, approvals and outcomes are persisted in PostgreSQL. Audit history includes each delivery attempt and its outcome.
- Each worker cycle processes an eligible initial message, synchronizes replies, then processes another eligible message. Large inbox scans are split across bounded passes so they cannot indefinitely prevent initial sending. The hourly limit counts attempts, including safe retries. PostgreSQL locks serialize worker instances with campaign, contact and sender-setting changes; duplicate recipient/step and overlapping-outreach constraints provide additional protection. Processing health, mailbox health, queued messages and failures are visible on campaign pages.
- `accepted` means SMTP acceptance, not delivery. A pre-submission connection failure is retried up to three total attempts. An explicit SMTP rejection fails the job. Timeouts during submission or interrupted claims become `uncertain` and are never retried automatically. Check the provider mailbox before deciding on further outreach.
- Follow-ups are scheduled from the preceding message's acceptance timestamp, up to three steps. Replies cancel queued follow-ups. Paused campaigns retain their jobs; cancelled campaigns cancel them.
- Pause stops both queued initial emails and follow-ups after the pause action completes. A message already being submitted may finish before pause takes effect and cannot be recalled. Mailbox synchronization continues while paused; replies still stop follow-ups. Resume retains the original due dates, so overdue messages become eligible immediately, subject to suppression, reply checks, approval and sending limits. Pause does not add its duration to follow-up delays.
- Changes to approved drafts invalidate approval. Sender name/address changes pause affected queued campaigns. If a launched campaign's sender changes, cancel it and create a new reviewed campaign; historical message identity is preserved.
- Follow-ups require successful mailbox synchronization within five minutes. Disconnected or catching-up mailboxes hold follow-ups. The overview shows the last synchronization and any error.
- Incoming retrieval uses TLS IMAP with password/app-password authentication. Gmail's localized All Mail folder is discovered through its `\All` special-use flag, covering inbox and archived replies; other providers use INBOX. Sent campaign messages and company-sent thread copies are excluded from replies. The scanner searches only from the first campaign send (with one day of date overlap), fetches up to 200 headers in a batch, and fetches bounded text only for relevant replies. This avoids blocking new replies behind years of unrelated mail. Provider OAuth-only mailboxes need an authentication adapter before use. Gmail folder discovery follows [Google's IMAP extension documentation](https://developers.google.com/workspace/gmail/imap/imap-extensions).
- Threading headers match conversations; unthreaded mail from a known recipient is flagged for review and stops automation. Auto-replies, bounces and ambiguous senders also stop automation for review. Plain-text content is displayed as text. HTML-only or oversized/truncated replies should be reviewed in the company mailbox.
- Messages include reply-based opt-out wording and a mailto List-Unsubscribe header. Explicit opt-out replies suppress the address permanently. All other matched responses stop automated follow-ups for human review.

## Verification

From `backend`, run `.venv\Scripts\python.exe -m pytest -q` against the guarded `TEST_DATABASE_URL`. Campaign delivery tests inject mocked SMTP/IMAP; they do not contact real recipients. Browser verification uses `scripts/check_e2e.py` and an isolated local SMTP sink. Never use a real campaign as a delivery test without explicit authorization.

Migrations do not send mail. Starting the API starts processing automatically and resumes eligible jobs from already-launched campaigns. Approved campaigns are not sent until explicitly launched. Automated tests disable automatic processing unless the test explicitly starts it with mocked transports.

## Files, images and links

In a template, initial message or individual follow-up, use **Attach files**. Uploaded files appear by name and can be downloaded or removed before saving. For images, check **Show inside email** to display the image below the message. Leave it unchecked to send it as a downloadable attachment. To include a link, type or paste a complete HTTP(S) URL directly into the message.

- Supported files: PNG, JPEG, GIF, WebP, PDF, DOCX, XLSX, PPTX, TXT and CSV.
- Up to 10 files per message, 5 MB per file and 10 MB total before email encoding. The provider may impose a lower message-size limit.
- Each follow-up has its own selection; it does not automatically repeat the initial message's attachments.
- Templates copy file selections into a campaign. Later template edits do not change that campaign. Campaign edits reset approval, including file selection and inline-image changes.
- Campaign details show the files and inline images for review before approval. Conversation history retains the queued message's selection.
- Files are immutable database records and are included in database backups. Removing a selection does not delete the stored file. Abandoned uploads are retained; automatic cleanup is not implemented.
- Downloads require a signed-in user with campaign permission. Unpublished uploads are private to their uploader; files in saved templates or campaigns follow the existing shared campaign-read access.
- Inline images are embedded in the email. Display still depends on the recipient's email client. Incoming reply attachments are not imported by this update.

### Updating an installation

Apply migration `0010_email_attachments` with `alembic upgrade head`, rebuild the frontend, and restart the API and any separately configured campaign worker. Existing messages receive empty attachment lists; existing records are retained. The Nginx template now permits 6 MB requests so a 5 MB upload reaches the API; apply that setting to the installed configuration, validate it with `nginx -t`, and reload Nginx. No new Python or JavaScript dependency is required.


### General organization emails

Select the organization checkbox to send to its general email. Contacts remain separate selections; selecting or clearing either does not change the other. Organizations without a general email have a disabled company checkbox. The recipient list keeps its order when selections change.

General email recipients use the organization name for `contact_name`; `contact_position` is unavailable and blocks approval if used. Company and sender variables work as before. Duplicate email addresses across company/contact selections are rejected. Changed addresses, archived organizations, suppression, approvals, replies and follow-ups retain the same safeguards.

Deploy with `alembic upgrade head` (revision `0011_organization_recipients`) before restarting the API and campaign worker. Existing recipients are retained as contact recipients, including historical deleted contacts; they are never converted to general email recipients.


The `ets.ntech` message variable inserts this fixed two-line signature:

```text
Enterprise Network Technology (ETS.NTECH)
+237 2 22 31 93 96 | +237 6 58 26 45 63
```

Variable insertion follows the last focused subject or message field and inserts at its cursor, replacing selected text. The cursor returns immediately after the inserted variable. This works in templates, campaign messages and follow-ups. The multiline signature is available in messages only; email subjects must remain single-line.
