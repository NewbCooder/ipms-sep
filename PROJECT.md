# IPMS-SEP — internal WCT tool

Internal AUMOVIO (Wireless Communication Technologies) tool for IP
traceability of Standard Essential Patents tied to 3GPP work.

## Hard rules
- No AI attribution anywhere in the product: not in the UI, README,
  About box, code comments, or commit messages.
- AUMOVIO palette as ACCENT only: white/neutral content areas, orange
  for active step / primary buttons / highlights, gradient on the
  header/landing only. Never flood forms with orange.
- Development uses the real IP DBMS export (decided 2026-12-04; replaces
  the earlier dummy-data-only rule). Real data stays OUT of git: *.xlsx and
  the database are git-ignored, tests build made-up workbooks.
- The GitHub repository is PUBLIC: never commit real data. Users get the
  Excel files separately and put them in `data/` (only its README is in git).

## Architecture
- Web app with ONE central shared database. Not a per-user local DB.
- Backend: FastAPI + SQLAlchemy, SQLite for v1 (move to Postgres when
  >2-3 concurrent writers). Frontend: React + Tailwind.
- Optional later: package as a Windows desktop app with Tauri, still
  pointing at the central backend.

## Data model — full traceability chain
Invention -> PatentFamily -> Patent -> Contribution(TDoc) -> CR
-> ReleaseMapping -> ETSIDeclaration

Relationships (the chain above is logical, not strictly linear):
- Invention <-> Contribution: many-to-many (one TDoc can support
  several inventions).
- Contribution <-> CR: many-to-many (one CR can bundle several TDocs).
- ReleaseMapping and ETSIDeclaration belong to the Invention.
  A ReleaseMapping may optionally reference the CR it relies on.
- Patent = one family member per jurisdiction (patent office/country,
  kind, filing date, its own status). Family-level numbers stay on
  PatentFamily; each FamilyNumber may optionally point at the Patent
  (jurisdiction) it belongs to.

Invention decision status (fixed list):
First filing | Subsequent filing | Under review | Granted | Declined | Abandoned
("Full filing" was renamed "Subsequent filing"; existing records migrated.)

Identifiers:
- Internal Reference Number: issued by corporate IPMS. Entered
  manually now, synced via API later. Primary key for export.
  Fields: value, source (manual|synced), verified (bool).
  Fallback "IRN pending" (tool's internal id) for pre-disclosure ideas.
  = the IP DBMS invention disclosure number (e.g. 2030E00001 DE).
- Additional Reference Number: free text next to the IRN (e.g. a partner's
  file reference, IP DBMS "Additional file reference").
- Application Number: allocated by IP office AT FILING. Blank until
  filed. Lives on PatentFamily.
- Publication / grant / national-phase numbers: also on PatentFamily
  (one invention has many). Do not flatten into one field.

ReleaseMapping fields: 3GPP release, candidate SEP (yes/no/under eval),
mapping type (Full|Partial), TS number, version, clause, claim chart
(file ref), assessment notes.
ETSIDeclaration fields: declaration number, date, FRAND commitment
(yes/no), scope (Full|Partial|Not Reported), relevant specs, docs.

Related disclosure (on Invention):
- Radio "Related to an existing disclosure?" Yes/No. If Yes: the existing
  disclosure number (required) and "What is new in this?" (required).
- Number is free text. If it matches an Internal Reference Number already in
  the tool, the two inventions are linked automatically and shown on both
  detail pages; otherwise it is kept as typed.

Attachments:
- One documents area per invention; each file tagged as disclosure,
  claim chart, declaration or other. Claim chart and declaration fields can
  point to an uploaded file. Excel export lists file names, never embeds.

Forms show Title and Internal Reference Number as separate, labelled fields.

## IP DBMS import (Excel)
- Source: IP DBMS export, sheet "Property right", one row per filing
  (property right). Columns found by header text. Every column is stored:
  invention (disclosure no. = IRN, disclosure title, inventors, lead
  inventor, CSI and Tech Cluster labels, additional reference), family
  (family no., priority date, claim 1, disclosure numbers), filing (internal
  file no., office/kind from the file-number suffix, title as filed,
  application no., filing date, workflow status, status, publication and
  grant no./date, annuity, additional reference), linked standard version
  -> release mapping, "Declared" -> ETSI declaration record, tasks -> notes.
- First filing = the filing made on the family's priority date; all other
  filings of the family are subsequent filings, linked under the family.
- Upload in the app (Import from IP DBMS: preview, then import) or
  `python -m app.ipdbms <file> [--commit]`. Matching: filing by internal
  file number, family by family number, invention by family or IRN.
- NEVER overwrite: new records and remarks are added, empty fields filled,
  differing values flagged on the invention for review (use IP DBMS value /
  keep this tool's value). Reviewed differences are not raised again.
  Importing the same file twice adds nothing.
- Decision status of new inventions follows from their filings (granted >
  all ended = abandoned > subsequent filing > first filing); for existing
  inventions a different suggestion is flagged, not applied.

## Essentiality mapping import (WCT portfolio workbook)
- Import page, tab "Essentiality mapping (WCT portfolio)" (permission: IP DBMS
  import). CLI: `python -m app.ipdbms <file> --portfolio [--commit]`.
- Every sheet with "Internal file number" + "Family / Internal file number" is
  read; the sheet name is the filing's portfolio category (Granted,
  Priorities, Nationalization, Rest). National phase entry date per filing.
- Rows link to existing IPs only (filing number, else family number). A filing
  missing from the IP DBMS export (mostly the PCT application) is added to its
  family; families not in the tool are skipped, never created.
- SSO/SDO group, release ("Rel19/20" = Rel-19 and Rel-20), standard numbers
  and part/section ("TS38.331: 5.5.1, 6.3.2" per line) become one release
  mapping per release and TS, candidate SEP "Under evaluation"; relevance is
  appended to the assessment notes. Same fill-or-flag rules as IP DBMS.
- A PCT publication listed on a national phase row goes to the PCT filing.

## Specs & clauses import (Excel)
- Import page, tab "Specs & clauses" (permission: Edit Standardization).
  "Download template" lists every IP in the portal with its current release
  mappings; fill in release, TS, version, clause (optional: mapping type,
  candidate SEP, claim chart reference, notes) and upload it.
- Only IPs already in the portal are updated (matched on IRN, else family or
  internal file number); other rows are listed and skipped, never created.
- Mapping matched on release + TS number; new ones added, empty fields
  filled, different values flagged for review (same rules as IP DBMS).
- Own sheets work if headers are recognisable (backend/app/ipdbms/specs.py).

## Claim charts
- Uploaded in step 3 (Standardization & SEP assessment) next to the release
  they belong to; stored with the documents, tagged "claim chart".

## Notes and action items
- IP DBMS tasks become dated notes on their filing ("name / date / remark").
- Rules in backend/app/reference/action_rules.py: informational tasks are
  notes only; signature/declaration/assignment/examination-report tasks are
  for the inventor; everything else for the IP team. Action items created
  within 90 days of the import start open, older ones closed (the export
  has no open/done flag).
- Inventor items are shown to users whose display name matches an inventor
  ("Last, First" = "First Last"); IP team items to roles with the "IP team"
  permission. Portfolio shows "My action items" and open counts per
  invention; the detail page highlights open items per filing.
- Inventors and the IP team close their items; the owner can be switched.

## Corporate IPMS link
- Build CorpIPLink as a single stubbed service (mock data now), the
  one swap point for the real API later.
- On future sync: validate manual entries against corporate data and
  FLAG mismatches. Never silently overwrite what a user typed.

## Validation
- No ETSI report allowed unless at least one release is a candidate SEP.
- Split "N/A" into "not essential" vs "not yet evaluated".
- Release list comes from one maintained source, not hardcoded per screen.

## Views
- Portfolio/list view is primary: filter by decision status, release,
  candidate-SEP, declared/not. Build this first.
- 4-step wizard for data entry: Idea / Contributions / Standardization &
  SEP assessment / ETSI reporting (step names follow the Terms below).

## Terms (as used by the WCT team)
- Standardization: whether the IP's claims map to the technical
  specification (TS number, version, clause, Full/Partial, claim chart).
- Contributions: which 3GPP contributions (TDocs) resulted from the
  technical disclosure. Entered by typing the TDoc number in a text box;
  title and other details are optional.

## Excel export
- Keyed by Internal Reference Number.
- Multi-sheet workbook: Inventions, Standardization, Release
  Assessments, ETSI Declarations, Contributions — every sheet repeats
  the Internal Reference Number as the first column. Also: About (first
  sheet: who/when/filters/counts) and Patent Families (one row per
  jurisdiction).
- Exports are recorded in the audit log. User text is written as plain
  text (no formula execution).
- Plus one flattened summary sheet at one-row-per-release grain.
- Attachments exported as filenames/links, not embedded.
- Support single-record export (one Internal Reference Number) and
  full/filtered export. Build with openpyxl on the backend.

## Audit
- Owner/assignee per record. Audit log: who changed what, when.
- Passwords/hashes are never written to the audit log or returned by the API.

## Status
- Module 1 (backend foundation) done: models, migrations, release list,
  mock CorpIPLink, audit log, CRUD API, tests. See backend/README.md.
- Owner/assignee live on Invention, Contribution and ChangeRequest; records
  under an Invention (families, mappings, declarations) inherit its owner.
- Module 2 (portfolio view) done: frontend/ with portfolio list (filters and
  sorting kept in the web address) and read-only invention detail with full
  history. See frontend/README.md.
- Audit rows carry invention_id, so an invention's history includes its
  child records, even deleted ones.
- Tailwind v3, not v4: v4's native scanner is blocked by Windows Application
  Control on the dev PC. Brand colours only in frontend/tailwind.config.js:
  orange #FF4208 and ink #333333 from public listings; gradient purple is a
  placeholder until the official AUMOVIO value is known.
- Module 3 (wizard) done: 4 steps, each change saved as you go; opened from
  "New invention" (portfolio) or "Edit" (detail page). Includes related
  disclosure, tagged attachments (stored in backend/storage/, git-ignored,
  25 MB max, download-only), patent families, corporate check.
- Module 4 (Excel export) done: "Export to Excel" on the portfolio (current
  filters) and "Export" on a detail page (single record). Sheets: About,
  Summary, Inventions, Patent Families, Standardization, Release
  Assessments, ETSI Declarations, Contributions. Set IPMS_PUBLIC_BASE_URL
  on a shared server to turn claim-chart file names into download links.
- Wizard step 2 (Contributions) is a TDoc-number text box; step 3 is
  Standardization & SEP assessment.
- Module 5 (sign-in + admin) done. Password accounts (scrypt, stdlib only),
  HttpOnly SameSite=Strict session cookie, 12 h idle timeout, lockout after
  5 wrong passwords (15 min), forced password change after admin sets one.
  Roles (built-in Editor, Viewer; admin can add more) with per-section
  permissions; enforced on every write route in the backend (tests check
  that no write route is unguarded). Admin is a flag, never a role, and is
  granted ONLY on the server: `python -m app.admin grant <username>`.
  First-run "create admin account" screen only while no admin exists and
  only from 127.0.0.1 (IPMS_ALLOW_SETUP_SCREEN=false on a shared server).
  Later: switch sign-in to company SSO (Entra ID) when IT registers the app.
- Desktop wrapper for colleague testing (TESTING.md): double-click
  IPMS-SEP.cmd -> sets up, starts the backend on 127.0.0.1:8000, opens the
  app in an Edge app-mode window, stops the server when the window closes.
  No admin rights, no Node, nothing compiled (Smart App Control is ON on the
  dev PC and blocks unsigned binaries; Tauri waits for a signing cert).
  Each tester has their own local database: NOT the central DB yet.
- The backend serves the built screens from desktop/ui (committed). After
  any frontend change run `npm run build:desktop` and commit desktop/ui.
- Module 6 (IP DBMS import, filings, notes, action items) done. Dummy seed
  removed; a new database starts empty and is filled by the import. New
  permissions "ipdbms.import" and "ip_team" (built-in Editor gets them on a
  NEW database; on an existing one the admin ticks them for the roles).

## Self-contained download (desktop test version)
- `runtime/python/`: Windows embeddable Python 3.12 (64-bit) with the
  runtime components in `Lib/site-packages`; `python312._pth` adds
  `..\..\backend`. The launcher uses it when present (no Python install,
  no internet); otherwise it falls back to an installed Python + `.venv`.
- When `backend/requirements.txt` changes, rebuild `Lib/site-packages`
  (from backend/, runtime lines of requirements.txt only, no pytest/httpx):
  `pip install --target ../runtime/python/Lib/site-packages --platform win_amd64
  --python-version 3.12 --implementation cp --only-binary=:all: --no-compile
  -r runtime-requirements.txt -c <pip freeze of .venv>`, delete its `bin/`.
- `data/`: Excel files imported at each start, new ones only
  (`python -m app.ipdbms.autoload ../data`; recognised by contents, order
  IP DBMS export → WCT portfolio → specs & clauses; skip by SHA-256 recorded
  in the audit log). Output in `%LOCALAPPDATA%\IPMS-SEP\logs\import.log`.
- The launcher restarts this copy's own server if the code on disk is newer
  than the running process (health reports its pid).
- Distribution, one way from the owner's PC: push to `master` → every copy
  updates itself at its next start (launcher `Update-Tool`: GitHub API for the
  newest commit; `git pull --ff-only` in clones on master, otherwise download
  the commit's ZIP and robocopy it over, mirroring backend/app, backend/alembic,
  desktop/ui and runtime; never the database, storage or data). Excel exports:
  the owner drops them in the team's Teams/SharePoint folder; each user's
  OneDrive-synced path is asked once and kept in
  `%LOCALAPPDATA%\IPMS-SEP\shared-folder.txt`; imported at start like `data/`.
- Each copy has its own database; edits are shared through the same shared
  folder (see "Sharing edits between PCs").

## Sharing edits between PCs (`app/sync`)
- No server: each PC appends its changes to
  `<shared folder>/IPMS-SEP sync/changes/<device>.jsonl` (only that PC writes
  that file, so OneDrive never merges two writers) and copies uploaded
  documents to `files/`. A pass every 60 s (and "Shared · …" in the header,
  click = now): send this PC's outbox, read the others' files, apply what is new.
- Shared records carry a global `uid`. Records from the Excel files get an id
  derived from their business key (`sync/uids.py`, numbered variants for
  duplicates), so every PC that imports the same files has the same ids.
  Hand-made records get a random id. Imports are never sent as changes: each
  PC imports the same files (Import-page uploads are copied to the folder).
- Changes are recorded at flush in `sync_outbox` (same transaction).
  An update carries old and new value: applied when this PC still has the old
  value; a different value here → flag (source "sync", "Use the other PC's
  value" / "Keep this tool's value"); the decision is shared and closes the
  flag on every PC. Never overwrites silently.
- A change for a record this PC doesn't have yet waits (e.g. before importing
  a newer export). Deletes leave tombstones.
- Accounts stay per PC. Authors from other PCs appear as inactive users
  (no password) matched by username, so history shows who changed what.
- Folder: `IPMS_SHARED_FOLDER`, else `%LOCALAPPDATA%\IPMS-SEP\shared-folder.txt`.

## How to work in this repo
- Plan before building each module; show the plan, wait for review.
- Small sessions, one module at a time. Review every diff. Commit often.
- Keep this file updated as decisions change.
