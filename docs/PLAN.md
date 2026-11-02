# Kanagavel Enterprises — Billing App Plan

Single-user billing and records app for Kanagavel Enterprises (our own single GSTIN) that bills
many customer companies, each with its own GSTIN (stored per company). Runs on the office Windows PC first; phone access is added later.

## Features

| # | Feature | Details |
|---|---|---|
| 1 | Login | One account. Username + password. "Forgot password" emails a one-time reset link (valid 30 min) to the saved recovery email. Lock for 15 min after 5 wrong attempts. |
| 2 | Dashboard | Unpaid bills, overdue bills, this month's sales and GST. |
| 3 | Companies & suppliers | Name, address (3 lines + state), the company's own GSTIN, manager's email. |
| 4 | Sales bills | Edited in an Excel-looking screen. Up to 12 items. App calculates subtotal, GST, total and amount in words. Editable any time; saving rewrites the Excel file. |
| 5 | Excel output | Exactly the same format as the original sample bill. A PDF can be made from it on the bill's page. File name `014-ABC Traders-014.xlsx`. |
| 6 | Signature and email | New bills print the owner's signature. Convert to PDF, preview, then the app emails it to the company manager (your normal Gmail account, App Password). Uploading a hand-signed scan is still possible. |
| 7 | Payments | Mark bill paid. Reminder on the 15th of every month listing unpaid bills from earlier months. |
| 8 | Purchase bills | Supplier bills with GST, scanned copy attached, amounts owed to suppliers. |
| 9 | Monthly GST | Shown on the dashboard (no export): for each month, GST collected on sales (CGST/SGST/IGST) − GST paid on purchases = GST payable. |
| 10 | Search & reports | By bill no / company / date. Sales & purchase registers, outstanding per company. |
| 11 | Backup | Nightly + "Back up now" to `D:\KanagavelBackups` (changeable in .env, e.g. a second drive). Keep last 30. One-click restore. |
| 12 | History | Audit log of every change. |
| 13 | Old bills | Import old Excel bills: pick a year folder (all companies' files mixed, sorted by bill number), the app reads each bill by its labels, creates missing companies, shows a review screen, keeps original numbers/dates, sets the next bill number. |
| 14 | Company & supplier analysis | Dashboard: top customer companies by billing, share of total, outstanding per company, average days to pay, monthly trend. Per-company page with full history. Filter by year / month / custom dates. Same for suppliers: top suppliers by purchases, amount owed, monthly trend. Charts with Recharts. |
| 15 | Material suggestions | Materials list in Settings → Materials (owner adds the names later: type them in, or import an Excel/text file with one name per line). While typing a description in the bill editor, matching names appear below ("r" → ratchet, rod); arrow keys + Enter/Tab to pick. |

## Business rules

- **GST**: default 18%, editable per bill. Same state as the business → CGST 9% + SGST 9%;
  other state → IGST 18%. State comes from the first 2 digits of the GSTIN.
- **Bill numbers**: one series for all companies, 3 digits (`014`), restarts every April.
- **Financial year**: April–March. Folder name = start year (Apr 2025–Mar 2026 → `2025`).
- **Excel**: the app writes final values (no formulas), same as the original bills.
  Template layout: items rows 22–33, Sub total row 35, tax rows 37–38, Total row 40.

## Folders

```
D:\KanagavelData\
  2025\
    Bills\           <Company>\  014-<Company>-014.xlsx
    All Bills\       014-<Company>-014.xlsx  (a copy of every bill, in number order)
    PDF Bills\       <Company>\  014-<Company>-014.pdf
    Signed Copies\   <Company>\  014-<Company>-014.pdf
    Purchase Bills\  <Supplier>\ <bill no>-<Supplier>.pdf
D:\KanagavelBackups\   (one .zip per night; can be moved to a second drive in .env)
```

## Tech stack

| Part | Technology |
|---|---|
| Screens | React, TypeScript, Vite, Tailwind CSS (responsive; PWA later for phone) |
| Server | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Database | PostgreSQL |
| Excel | openpyxl, using the master template built from the sample |
| Email | Normal personal Gmail account (SMTP + App Password) |
| Running | Docker Compose on Docker Desktop (Windows) — 2 containers: `app`, `db` |
| Backup | Local zip (database dump + files) in D:\KanagavelBackups |

## Architecture

```
 Windows PC
 ┌──────────────────────────────────────────────┐
 │ Browser → http://localhost:8765              │
 │ Docker Desktop                               │
 │  ├─ app : React screens + FastAPI + openpyxl │
 │  └─ db  : PostgreSQL                         │
 │ D:\KanagavelData\  (year folders)            │
 │ D:\KanagavelBackups\                         │
 └──────────────────────────────────────────────┘
```

## Deployment (desktop)

1. Install Docker Desktop, enable "Start when you sign in".
2. Copy the project, fill `.env` (data folder, backup folder, Gmail app password).
3. Double-click `start.bat` → open `http://localhost:8765` → first-run setup
   (username, password, recovery email, business details).
4. Daily: turn on PC → app starts automatically → desktop shortcut.
5. Updates: `update.bat` (backs up first, then updates).
6. Laptop → dad's PC: Backup on laptop, Restore on dad's PC.

## Build order

| Step | What | Status |
|---|---|---|
| 1 | Excel test: generated bills match the sample exactly | done — confirmed identical |
| 2 | Docker setup, start.bat, login + forgot password, first-run setup | done — runs in Docker on http://localhost:8765 |
| 3 | Companies, suppliers, Settings → Materials (empty list, ready to fill) | done |
| 4 | Sales bills + Excel editor + Excel files (first usable version) | done |
| 5 | Payments, reminders, dashboard | done |
| 6 | Signed copy upload + email (Gmail set up on the Gmail page in the left menu) | done |
| 7 | Import old Excel bills (Sales bills → Import old bills: pick a year folder, review, import; companies created automatically; original files kept; optional mark as paid) | done — tested on 15 real old bills |
| 8 | Purchase bills (supplier bills with CGST/SGST or IGST worked out from the rate and editable, optional pay-by date, scan in the supplier folder, part payments, amount owed per supplier on the page and dashboard) | done |
| 9 | Monthly GST dashboard, reports, search, company & supplier analysis (GST page: collected − purchase credit per month, left-over credit carried forward; Reports: sales/purchase registers with search and .csv download, customers/suppliers ranked with share, outstanding, average days to pay, monthly chart; per-company/supplier history; dashboard tiles) | done |
| 10 | Backup + restore (one zip: database as JSON + all files; daily automatic + Back up now; keep 30; download; add a backup file from another PC; restore with password, safety backup first, older-version backups upgraded) | done |
| 11 | Install on dad's PC (fresh install; laptop is only for building/testing) + import his old bills. Follow `INSTALL.txt`. | in progress |
| Later | Phone access: Tailscale (free) or Cloudflare Tunnel + Access with the student domain. PC must be on. | |

## Not included

Native mobile app, multiple logins, Google sign-in, transport/loading charges,
stock/inventory, TDS, e-invoicing, paid hosting.

## Data safety

Real bills, scans, backups and `.env` are never committed (see `.gitignore`). The master
template contains placeholders only — business details come from Settings.
