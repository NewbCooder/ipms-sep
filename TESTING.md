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

## 2. Add the data (once)

**Shared folder (recommended):** the tool owner keeps the Excel files in a Teams/SharePoint
folder. Sync it to your PC once: open it in Teams or SharePoint and click **Sync** (or
**Add shortcut to My files**), so it appears in Explorer under OneDrive. At the first start
IPMS-SEP asks for that folder: open it in Explorer, click the address bar, copy the path
and paste it into the launcher window. To change it later, double-click
**`Set shared Excel folder.cmd`** in the tool folder.

**Or a local folder:** put the Excel files you received into the **`data`** folder of the tool.

File names don't matter. At every start IPMS-SEP imports the files it hasn't imported
yet (about 10 seconds the first time). Only what is new is added; nothing already in the
tool is overwritten, and differences are flagged for review. (The **Import** page in the
app does the same for single files.)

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

## Updates

Nothing to do: each time IPMS-SEP starts it checks GitHub, installs the newest version
if there is one, and imports new Excel files from the shared folder. Your database,
documents and `data` folder are never touched by an update. Without a connection it simply
starts the version you have. So when the owner announces an update or a new export:
close IPMS-SEP and start it again.

(Logs of updates: `update.log`. To switch automatic updates off on a PC, create an empty
file `desktop
o-auto-update` in the tool folder.)

## If something goes wrong

The launcher window explains the problem. Logs are in
`%LOCALAPPDATA%\IPMS-SEP\logs` (paste that into the Explorer address bar).

| Message | What to do |
|---|---|
| "The shared Excel folder is not reachable" | Start OneDrive and sign in, wait until the folder is synced, then start IPMS-SEP again. |
| "The update failed" | IPMS-SEP starts the previous version. Send `update.log` to the tool owner. |
| "Some files could not be imported" | The file in `data` is not an IP DBMS export or WCT portfolio workbook, or is damaged. Details: `import.log`. |
| The server did not start | Another program may use port 8000. Close it, or restart the PC, and try again. |
| Windows blocks `IPMS-SEP.cmd` | If downloaded as ZIP, unblock it (step 1) and unzip again. |
| Forgot the admin password of your copy | In the tool's `backend` folder run `.venv\Scripts\python -m app.admin set-password <your username>`. |
| "Too many wrong passwords" | Wait 15 minutes, or ask the admin to reset your password. |

To start completely fresh, delete `backend\ipms_sep.db` (your test data) and start again.
