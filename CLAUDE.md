# Kanagavel Enterpreses: billing app

A single-user GST billing app for one business, built on the owner's son's laptop and installed
on the owner's Windows PC. React + TypeScript + Vite + Tailwind v4, FastAPI + SQLAlchemy +
Alembic, PostgreSQL, openpyxl, Docker Compose. See `README.md` for use and `docs/PLAN.md` for
the plan. Installing on a new PC: follow `INSTALL.txt` (the person asking may say "step 11").

## This PC may hold real business data

The app running from `start.bat` (port 8765, container `kanagavel-app-1`, folders from `.env`)
is the real one once installed. Bills, customers and amounts are confidential.

- Never show, quote or commit names, GSTINs, addresses, contacts or amounts from real bills.
  When you must look at them, print counts or masked values only.
- Never commit real bills, scans, backups or `.env`. Stage named paths and check `git status`
  first, because real bills can sit in untracked folders. Year folders such as `2025/` are
  gitignored for this reason.
- Test with made-up data only: a throwaway database in the dev container, never the real one.
- Before anything that changes saved data or files: make a backup, and ask if it deletes data.
- Don't type or ask for real passwords. The person types them into the app.
- Don't try many failed Gmail logins: Gmail blocks the address.

## Decisions already made (don't re-ask or "correct" them)

- The business name is spelled **Kanagavel Enterpreses**. It is not a typo to flag.
- Bills are often **dated in the future**. Never warn about or block future bill dates. Payment
  dates are limited to today or earlier.
- Bill numbers reset each April and belong to the year of the bill date. Year folders use the
  start year (Apr 2025 to Mar 2026 is `2025`). Files: `<year>/Bills/<Company>/<no>-<Company>-<no>.xlsx`.
- A bill is due on the 15th of the month after its date.
- HSN and SAC codes are always 4 digits (the owner confirmed this). A bill line may leave it empty.
- Bills are Excel files in the exact format of the old bills. A PDF is only made from that Excel
  file, when the user presses "Convert Excel to PDF" on a bill.
- New bills print the owner's signature from `<data folder>/signature.png`, which is never
  committed. Old bills' Excel files stay as they were unless edited in the app, but the PDF of
  any bill, old or new, gets the signature.
- `<year>/All Bills/` holds a copy of every bill of the year (the company folders stay too).
- The registers on the Reports page download as PDF, not Excel: printed Excel files cut off names
  and GST numbers. They show the GST number under each name and a Total GST column. A bill with no
  saved GST number shows the company's current one, or "No GST no."; the bill itself never changes.
- "GST only" purchase entries (date + amount) count as GST credit, never as money owed.
- The app is reachable from this PC only. Phone access was left for later.
- Backups go to a local folder only. No paid hosting.
- The user is not a programmer: explain in plain words, and keep the UI simple for an older user.

## Commands

Backend tests need the dev database: `docker compose -f docker-compose.dev.yml up -d`, then
`uv run pytest` and `uv run ruff check .` in `backend/`. Frontend: `npx tsc -b` and
`npm run build` in `frontend/` (there is no lint script). `uv` and Node may not be installed on
the owner's PC; install them only when code needs changing.

Apply a change to the running app: double-click `update.bat`, or run
`powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows\update.ps1`. It backs up the
database first, then rebuilds. If `frontend/dist` exists without `frontend/node_modules`, the
build reuses that old `dist`: delete it so the screens rebuild.

## How things work

- **Excel:** `backend/app/excel/`. `renderer.py` fills `assets/master_template.xlsx`. The logo is a
  picture (`assets/logo.png`), because Gmail and phones don't draw shapes. `repair.py` fixes older
  saved or imported bills at startup and on import. `preview.py` + `ExcelPreview.tsx` draw the file
  in the browser.
- **PDF:** `excel/pdf.py` runs LibreOffice (in the Docker image, with Carlito in place of Calibri),
  saved under `<year>/PDF Bills/`. A PDF older than its Excel file counts as missing. It is made
  from a temporary copy (`repair.for_pdf`): hides the second sheet old bills have (LibreOffice
  prints every visible sheet), adds the signature and removes the H11 border, which LibreOffice
  draws through "DATE:" and Excel hides.
- **Register PDFs:** `reports/pdf.py` uses ReportLab (not LibreOffice). Column widths are measured
  from the text; amounts stay on one line and the name column wraps. `tests/test_report_pdf.py`
  reads each PDF back and measures it: add to it when the layout changes.
- **All Bills:** `service.write_bill_file` writes both copies; `sync_all_bills` tops up at startup.
  Importing a year folder that has All Bills reads only that folder, so bills aren't read twice.
- **When the preview and Excel disagree:** make a made-up workbook, have real Excel export it to
  PDF through COM from PowerShell, and match that. Don't guess Excel's rules.
- **Backups:** `backend/app/backup/` makes one zip of tables as JSON plus files. Restore makes a
  safety backup first. Backups include the Gmail App Password: treat them as private.
- **Theme:** dark mode remaps Tailwind colour variables on `html.dark`; `.paper` stays light.

## Windows notes

- Bash heredocs on Windows can mangle `\b` and `\n` inside Python strings. Use file-writing tools
  or script files for anything with escapes. Edge headless must be launched from PowerShell.
- `.bat` and `.ps1` need CRLF. `sed -i` can strip it; `git checkout-index -f -- <file>` restores it.
- Use `127.0.0.1`, not `localhost`, for the dev database (5 seconds per connection otherwise).
- After sleep or a network change, Docker can lose the port (healthy inside, connection reset
  outside). `docker compose restart app` fixes it, and `start.bat` does this itself.
- A Docker crash loop on undeletable `.sock` files: rename `%LOCALAPPDATA%\Docker\run` and
  `%LOCALAPPDATA%\docker-secrets-engine` aside, or restart Windows.
- If Docker builds fail with "Network unreachable" or ECONNREFUSED: try another network, or change
  Docker's DNS setting. College and office networks often block Docker.
