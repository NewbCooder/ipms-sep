# Testing IPMS-SEP on your PC

A printable version with screenshots: [docs/IPMS-SEP_Quick_Start.pdf](docs/IPMS-SEP_Quick_Start.pdf).

This is a **test version**. It runs only on your own PC, with its own database.
Nothing you do is shared with colleagues.

Everything needed to run it is in the download, including its own Python: nothing to
install, no admin rights, no internet needed. Windows 10/11, 64-bit.

The download contains **no data** (the repository is public). The data comes from Excel
files you get from the tool owner, see step 2.

## 1. Get the tool (once)

**With Git** (makes updates easy):

```
git clone https://github.com/NewbCooder/ipms-sep.git
```

**Without Git:** on the GitHub page choose **Code → Download ZIP**. Before unzipping,
right-click the ZIP → **Properties** → tick **Unblock** → OK. Then unzip it into a
folder in your user area (for example `Documents\ipms-sep`), not into Program Files.

## 2. Add the data (once, and for each new export)

Put the Excel files you received into the **`data`** folder of the tool:

- the IP DBMS export (sheet "Property right")
- the WCT portfolio workbook (essentiality mapping)

File names don't matter. At every start IPMS-SEP imports the files it hasn't imported
yet (about 10 seconds the first time). Only what is new is added; nothing already in the
tool is overwritten, and differences are flagged for review. For a newer export: close
IPMS-SEP, put the file in `data` and start again. (The **Import** page in the app does
the same for single files.)

Never add these files to Git: they hold confidential data and the repository is public.
Git ignores everything in `data` except its README.

## 3. Start it

Double-click **`IPMS-SEP.cmd`** in the tool's folder.

- The first start takes up to a minute (it creates the database and imports the data folder).
- IPMS-SEP opens in its own window. An **IPMS-SEP** shortcut is added to your Desktop
  and Start menu; use that from then on.
- A small launcher window stays open (minimised) while you work. Closing the app
  window stops everything.

**First start on your PC:** a "Create the admin account" screen appears. The account
you create there is the admin **of your own test copy** (it has nothing to do with
other people's copies). On the admin page (top right → **Admin**) you can add test
users, give them roles (Editor, Viewer, or your own), and tick what each role may
change. Sign in as one of them (top right → **Sign out**) to see the tool the way
they would.

## Forgotten passwords

**A user forgot their password** — the admin resets it:

1. Sign in → **Admin** (top right) → **Users**.
2. In that person's row click **Reset password**, type a temporary password (at least
   12 characters) and click **Save**.
3. Give it to them privately (in person or by phone, not by email).

They must choose their own password at the next sign-in. The reset also signs them out
everywhere and lifts a "too many wrong passwords" pause. The audit log records
"password reset by admin" — never the password itself.

**The admin forgot their password** — on the PC where the tool runs, open a terminal in
the tool's `backend` folder and run (it asks for the new password twice):

```
.venv\Scripts\python -m app.admin set-password <admin username>
```

This only works with access to that PC, which is the point: nobody can take over the
admin account from the screens.

Each test copy is separate: a password is reset on the copy where the account lives.

## Updating

With Git: run `git pull` in the tool's folder, then start IPMS-SEP as usual.
Without Git: download the new ZIP and replace the folder (your test data is in
`backend\ipms_sep.db`; keep that file if you want to keep it). After an update,
importing the newest IP DBMS export adds only what is new. If IPMS-SEP was still running
during the update, starting it again restarts its server with the new version.

## If something goes wrong

The launcher window explains the problem. Logs are in
`%LOCALAPPDATA%\IPMS-SEP\logs` (paste that into the Explorer address bar).

| Message | What to do |
|---|---|
| "Some files could not be imported" | The file in `data` is not an IP DBMS export or WCT portfolio workbook, or is damaged. Details: `import.log`. |
| The server did not start | Another program may use port 8000. Close it, or restart the PC, and try again. |
| Windows blocks `IPMS-SEP.cmd` | If downloaded as ZIP, unblock it (step 1) and unzip again. |
| Forgot the admin password of your copy | In the tool's `backend` folder run `.venv\Scripts\python -m app.admin set-password <your username>`. |
| "Too many wrong passwords" | Wait 15 minutes, or ask the admin to reset your password. |

To start completely fresh, delete `backend\ipms_sep.db` (your test data) and start again.
