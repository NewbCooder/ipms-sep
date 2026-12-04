# Testing IPMS-SEP on your PC

A printable version with screenshots: [docs/IPMS-SEP_Quick_Start.pdf](docs/IPMS-SEP_Quick_Start.pdf).

This is a **test version**. It runs only on your own PC, with its own database.
Nothing you do is shared with colleagues. It starts empty: load data with
**Import** (portfolio page): first the Excel export of the IP DBMS search, then
the WCT portfolio workbook (tab "Essentiality mapping") to link releases, specs and
clauses to those IPs.
Keep that file out of the tool's folder in Git (Excel files are ignored, but don't
force-add them).

No admin rights are needed. Nothing is installed system-wide.

## 1. Install Python (once)

1. Download Python 3.12 or newer from python.org (Downloads → Windows → "Windows installer (64-bit)").
2. Run it. On the first screen:
   - tick **Add python.exe to PATH**
   - untick **Use admin privileges when installing py.exe** (if shown)
   - click **Install Now** — it installs for your user only.

## 2. Get the tool (once)

**With Git** (recommended, makes updates easy):

```
git clone https://github.com/NewbCooder/ipms-sep.git
```

**Without Git:** on the GitHub page choose **Code → Download ZIP**. Before unzipping,
right-click the ZIP → **Properties** → tick **Unblock** → OK. Then unzip it into a
folder in your user area (for example `Documents\ipms-sep`), not into Program Files.

You need access to the GitHub repository; ask the tool owner if the page doesn't open.

## 3. Start it

Double-click **`IPMS-SEP.cmd`** in the tool's folder.

- The first start takes a minute or two (it sets itself up and needs internet access).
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
| Python 3.12 or newer was not found | Install Python (step 1), then start again. |
| Installing components failed | Check the internet connection; a company proxy may block downloads. Send `install.log` to the tool owner. |
| The server did not start | Another program may use port 8000. Close it, or restart the PC, and try again. |
| Windows blocks `IPMS-SEP.cmd` | If downloaded as ZIP, unblock it (step 2) and unzip again. |
| Forgot the admin password of your copy | In the tool's `backend` folder run `.venv\Scripts\python -m app.admin set-password <your username>`. |
| "Too many wrong passwords" | Wait 15 minutes, or ask the admin to reset your password. |

To start completely fresh, delete `backend\ipms_sep.db` (your test data) and start again.
