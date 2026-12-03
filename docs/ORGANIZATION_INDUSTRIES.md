# Organization industry rollout

The creation and edit form uses the server's sector catalogue, including Hospital, Banking, School, University, Technology, Law and Other. Specialty / description is optional (2,000 characters) and participates in keyword search. Industry filtering remains an exact match and combines with the existing relationship, country and keyword filters.

## Existing records

Migration `0009_organization_specialty` only adds a nullable column. It does not rewrite or delete any organization, industry, contact, owner, classification or history. Existing free-text industries remain visible, searchable and filterable. No classification is guessed from organization names or descriptions.

Use **Needs industry review** in Organizations to find missing or nonstandard industries. Edit each record and choose the appropriate sector. When replacing an old custom value, leaving description empty preserves the old wording there automatically. If you supply a description, it is used instead; the update activity retains the before/after industry and specialty values. Existing custom industries can be retained when editing their own record but cannot be assigned to other records. Use Other for sectors outside the catalogue and explain in the description. Standard sector labels already in use need no review.

This is a gradual review process: all existing records remain usable before review is complete. Sector-filter results become consistent as the old records are reviewed. The checkbox follows existing owner visibility and archive restrictions.

## Deployment

1. Take and verify a database backup using the existing backup procedure. Record organization counts (including archived records) and retain a pre-update export for comparison.
2. Stage the backend and built frontend together. Pause application writes during the release and stop the API/workers using the deployment's existing service names.
3. From the deployed backend directory, using its existing environment and virtual environment, run `.venv/bin/alembic current`, then `.venv/bin/alembic upgrade head`. On Windows use `.venv\Scripts\alembic.exe`. Expected head: `0009_organization_specialty`. Do not recreate the database, seed sample data, or bootstrap users.
4. Deploy the matching frontend build, restart the existing services, and refresh browser clients. Older clients cannot introduce arbitrary new industry text; users should refresh to get the dropdown.
5. Verify `/api/health`, compare organization counts and IDs with the pre-update snapshot, and inspect a known record's contacts, owner, notes and activity. Test creation, editing, specialty keyword search and industry filtering with an authorized user.
6. Review legacy industries gradually with **Needs industry review**. Do not bulk-map ambiguous text without a human decision.

For application rollback, the added nullable column can remain in place with the previous application version. Downgrading the migration drops specialty data; export it before any deliberate database downgrade. Deployment and checks against the production records must be performed on the actual server; local tests do not establish production acceptance.
