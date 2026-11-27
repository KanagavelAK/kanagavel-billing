# Kanagavel Billing

Billing and records app for Kanagavel Enterprises. Runs straight on the office Windows PC (no
Docker) and opens in the browser at http://localhost:8765. See [docs/PLAN.md](docs/PLAN.md) for the plan.

## Install on a PC (one time)

Full guide for a new PC, including importing old bills: [INSTALL.txt](INSTALL.txt).

1. Copy this folder to the PC (for example `D:\KanagavelApp`). Keep it, and the data folder,
   on a short path: Windows can't open files whose full path is over 260 characters.
2. Double-click **`setup.bat`**. It:
   - creates the settings file `.env` (with random database passwords) and lets you check the
     two folders,
   - installs PostgreSQL (the database, only reachable from this PC), uv (Python), Node.js and
     LibreOffice (bill PDFs). Windows asks "allow changes?" for some: click Yes,
   - builds and starts the app, puts a **Kanagavel Enterpreses** shortcut on the desktop, makes
     the app start with Windows, and opens it.
3. In the browser, complete the first-time setup: username, password, recovery email and
   business details.

The data folder and backup folder are set in `.env`
(`HOST_DATA_DIR`, default `D:/KanagavelData`; `HOST_BACKUP_DIR`, default `D:/KanagavelBackups`).
If a drive doesn't exist, `start.bat` opens `.env` in Notepad so you can change it.

## Daily use

Double-click the **Kanagavel Enterpreses** desktop shortcut. The app already runs in the
background from when Windows started, so it opens at once; if not, the shortcut starts it.

| File | What it does |
|---|---|
| `start.bat` | Start the app and open it |
| `stop.bat` | Stop the app (all data is kept) |
| `setup.bat` | First time on a PC: installs what the app needs |
| `update.bat` | Back up the database, then rebuild and restart (after a new version or a `.env` change) |
| `reset-password.bat` | Choose a new login password on this PC (if forgotten and email isn't set up) |

## Importing old bills

**Sales bills → Import old bills → Choose year folder** (e.g. the `2025` folder of old Excel
bills). The app reads every bill, shows a review list, and imports the ticked ones with their
original numbers and dates. Companies are created automatically (add their manager emails
afterwards), the original Excel files are copied into the data folder, and the next bill
number continues after the imported ones. Old `.xls` files must be saved as `.xlsx` first.

## Purchase bills

**Purchase bills → New purchase bill**: pick the supplier, type the supplier's bill number,
date and taxable value. CGST + SGST (supplier in your state) or IGST is worked out from the
GST rate; if the paper bill shows different amounts (mixed rates, rounding), type them in.
Attach the scan (saved as `<year>\Purchase Bills\<Supplier>\<bill no>-<Supplier>.pdf`) and
record what you paid. The top of the page shows what is still owed to each supplier.

For paper bills where only the GST matters:

- **Enter GST only**: the bill's date and its GST amount, with a note if you like. It counts as
  credit on the GST page, and not in what is owed to suppliers.
- **Upload old bills**: choose a folder or files of scans (PDF, JPG or PNG), open each one and
  type its date and GST amount. The app can't read the numbers from a scan itself. The file is
  saved as `<year>\Purchase Bills\GST only\<date>-<id>.pdf` and kept with the entry.

## GST and reports

**GST** (left menu): for each month, GST collected on sales bills minus GST paid on purchase
bills; credit left over is carried to the next month. It is a guide from the bills in the app;
the accountant's GSTR-3B return is the final figure.

**Reports**: sales and purchase registers for a year, a month or any dates, with each party's GST
number and a Total GST column (search, and **Download PDF** to print: A4 landscape, every name and
GST number in full), and customers / suppliers ranked by amount with what they owe and how many
days they take to pay. Click a name for its full history.

A bill saved without a GST number shows "No GST no." in the registers. If the number is added to
the company or supplier later, the registers show it on those bills; the bills stay as they are.

## Signature, PDF and the All Bills folder

New bills print the signature in `signature.png` in the data folder (for example
`D:\KanagavelData\signature.png`). Replace that file to change it; backups include it. It is
not kept in Git. Old bills' Excel files stay as they were, but their PDFs get the signature too.

On a bill's page, **Convert Excel to PDF** makes a PDF, **Preview PDF** opens it, and the email
form then attaches it. PDFs are saved in `<year>\PDF Bills\<Company>\`. After a bill is edited,
convert it again.

`<year>\All Bills\` holds a copy of every bill of that year in invoice number order. Edit bills
in the app, not in this folder.

## Email (Gmail)

Signed bills (each to its own company's manager email) and "forgot password" links are sent
from a normal Gmail account:

1. In that Google account: turn on **2-Step Verification**, then search **"App passwords"**
   and create one named `Kanagavel Billing`.
2. In the app: **Gmail** (left menu) → enter the Gmail address and the 16-letter App
   Password → **Save Gmail account** → **Send test email**.

(Setting `SMTP_USERNAME` / `SMTP_PASSWORD` in `.env` also works; the Gmail page wins.)

## Backups

**Settings → Backups.** Each backup is one `.zip` with everything: the database and every
bill file and scan. The app makes one by itself every day while it runs, and **Back up now**
makes one at any time. They go to `HOST_BACKUP_DIR` (default `D:\KanagavelBackups`; set a
second drive in `.env` for safety) and the newest 30 are kept. Now and then, **Download** one
to a pen drive. The dashboard warns if there has been no backup for 3 days.

**Restore** puts the whole app back to the moment of that backup (asks for your password).
A backup of the current state is made first, so a restore can be undone. After a restore,
log in with the password from that time.

**Moving to a new PC:** on the old PC, Settings → Backups → Download the newest backup. On the
new PC, install the app (start.bat, setup), then Settings → Backups → **Add a backup file…**
and Restore it.

`update.bat` also saves a database copy (`before-update-*.dump`) before each update; the
newest 10 are kept.

## If something goes wrong

**First start fails with `Network unreachable (os error 101)`**: Docker hides IPv4 addresses
from containers (it guessed the network has no IPv4, usually because Docker started before the
internet connection was ready). In Docker Desktop: Settings → Resources → Network → set
**DNS resolution** to filter **IPv6 (AAAA) records** → Apply & restart. Then run `start.bat`
again.

**The shortcut window seems stuck / the page doesn't open after the PC slept**: Docker Desktop
sometimes loses the connection to the app after sleep or a network change. `start.bat` detects
this and reconnects automatically ("Reconnecting to the app..."); just wait for it.

**`update.bat` / first `start.bat` fails at `npm ci` or `pip install` with `ECONNREFUSED` or
"connection refused"**: the network blocks Docker's downloads even though the browser works
(college/office Wi-Fi often does). Connect to home Wi-Fi or a phone hotspot and run it again.
Your data is safe; the app keeps running the old version until the update succeeds.

### Building without internet

On the development laptop (Node.js and uv installed), `update.bat` first builds the screens
on Windows (`frontend/dist`) and keeps the Python packages in `vendor/wheels` (Linux
versions, checked against `backend/uv.lock`). The Docker build then needs no internet, as
long as the base images (`python:3.13-slim`, `node:24-alpine`, `postgres:17-alpine`) were
downloaded once. On a PC without Node.js/uv (e.g. the office PC), Docker downloads
everything itself, so the first install there needs a normal internet connection.

**Docker Desktop shows "An unexpected error occurred" (`... .sock: The file cannot be accessed
by the system`)**: click **Quit** (not "Reset to factory defaults") and restart Windows.

## Development (laptop)

Requirements: Docker Desktop, [uv](https://docs.astral.sh/uv/), Node.js 24.

```bash
docker compose -f docker-compose.dev.yml up -d   # dev database on localhost:5433
cd backend
uv run alembic upgrade head
uv run uvicorn app.main:app --reload             # API on http://localhost:8000
uv run pytest                                    # tests (need the dev database)
```

```bash
cd frontend
npm install
npm run dev                                      # screens on http://localhost:5173
```

Never commit real bills, scans, backups or `.env` — they are listed in `.gitignore`.
