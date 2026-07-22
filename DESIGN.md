# DESIGN.md

## How the schema enforces tenant isolation

Every tenant-owned table (`clients`, `projects`, `tasks`, `comments`,
`file_attachments`, `time_entries`, `invites`) carries its own `agency_id`
column. That alone would only be as safe as the code that remembers to check
it. What actually locks isolation in at the database level is that child
tables reference their parent via a **composite foreign key** on
`(parent_id, agency_id)` rather than just `parent_id`:

```
Task.agency_id, Task.project_id
FOREIGN KEY (project_id, agency_id) REFERENCES projects(id, agency_id)
```

Postgres will physically refuse to insert a `Task` whose `agency_id` doesn't
match the `agency_id` already on its parent `Project`. This chains all the
way down (Project → Task → Comment/FileAttachment/TimeEntry), so there is no
column value you can hand-craft, and no application bug you can write, that
produces a row pointing across a tenant boundary — the database's referential
integrity does the enforcing, not application discipline.

On the read side, every query in every router filters by `agency_id` taken
**only** from the verified session JWT (`SessionContext.agency_id` in
`deps.py`), never from a path/query param the client controls. Fetching a
single row (`get_task_or_404`, `_get_project_or_404`) filters on `id AND
agency_id` in the same query, so a row belonging to another tenant is
indistinguishable from a row that doesn't exist — both return `404`. Tenant A
guessing Tenant B's project id learns nothing. This is exercised directly in
`tests/test_tenant_isolation.py`.

## How a client is blocked from internal content

`Task`, `Comment`, and `FileAttachment` each carry a `visibility` enum
(`internal` / `client_visible`). Blocking happens at one choke point,
`app/access.py::get_task_or_404`, which every task-scoped endpoint calls
first: for a `client_user` session it 404s unless the task belongs to their
own client **and** is `client_visible`. Comments and files then apply their
own visibility filter on top of that (`visible_comment_query`,
`visible_file_query`), because a client-visible *task* can still contain
internal-only comments/files (the agency debating something amongst
themselves on an otherwise-shared task) — visibility is tracked per-content,
not just inherited from the parent task. The same rule reaches the dashboard
(hours/counts are recomputed with the visibility filter applied, not just the
task list), and comment authorship: a client's own comment is server-side
forced to `client_visible` regardless of what they submit, since a client
being able to write into the "hidden from you" bucket would be nonsensical.
`tests/test_client_visibility.py` checks each of these paths independently —
list, direct-fetch-by-id, dashboard aggregation, and write-side forcing.

## How the identity model supports one person across two agencies

`User` is a single global identity (one row per email, one password). Access
to any given tenant is granted purely through separate join tables —
`AgencyMembership` (staff: agency_admin/agency_member) and `ClientMembership`
(client contact, scoped to one `Client`, which itself belongs to one agency).
The same `user_id` can hold an `AgencyMembership` row in Agency A and a
`ClientMembership` row in Agency B simultaneously, with no special-casing.

Login is two-phase: `/auth/login` verifies the password and returns every
active membership as a list of "contexts" plus a short-lived, tenant-less
*login token*. The person then picks one context, and
`/auth/select-context` re-verifies that exact membership server-side (never
trusting what the client echoed back) before minting a scoped *session
token* containing exactly one `(agency_id, role[, client_id])` triple. Every
data endpoint requires a session token, so within any single request there is
never ambiguity about which hat the person is wearing — and a session token
scoped to "client at Agency B" simply cannot be used to act as staff, even
in the same agency, because the role is baked into the token itself, not
re-derived per request.

## An edge case I'm proud of: removing a team member mid-task

Deleting a project assignment (or removing someone from the agency
entirely) doesn't just drop the join row — `projects.py::unassign_member` /
`remove_agency_member` runs in one transaction that also (a) clears
`assignee_user_id` on every task still assigned to that person in scope, and
(b) leaves a system-authored, internal-only `Comment` on each affected task
("Unassigned automatically: X was removed from this project") so the change
is auditable and the team is prompted to pick the work back up, rather than
it silently sitting on a board owned by someone who can no longer act on it.
Membership rows are soft-deleted (`status = removed`), never hard-deleted,
because comments and time entries the person already logged need to keep
referring to a real user. `tests/test_member_removal.py` covers both the
per-project and agency-wide removal paths, plus confirms a removed member's
login returns zero active contexts.
