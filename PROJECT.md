# IPMS-SEP — internal WCT tool

Internal AUMOVIO (Wireless Communication Technologies) tool for IP
traceability of Standard Essential Patents tied to 3GPP work.

## Hard rules
- No AI attribution anywhere in the product: not in the UI, README,
  About box, code comments, or commit messages.
- AUMOVIO palette as ACCENT only: white/neutral content areas, orange
  for active step / primary buttons / highlights, gradient on the
  header/landing only. Never flood forms with orange.
- Develop with DUMMY data only. No real IDF, patent, or claim-chart
  data on this machine.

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
First filing | Full filing | Under review | Granted | Declined | Abandoned

Identifiers:
- Internal Reference Number: issued by corporate IPMS. Entered
  manually now, synced via API later. Primary key for export.
  Fields: value, source (manual|synced), verified (bool).
  Fallback "IRN pending" (tool's internal id) for pre-disclosure ideas.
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
  mock CorpIPLink, audit log, CRUD API, dummy seed, tests. See backend/README.md.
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

## How to work in this repo
- Plan before building each module; show the plan, wait for review.
- Small sessions, one module at a time. Review every diff. Commit often.
- Keep this file updated as decisions change.
