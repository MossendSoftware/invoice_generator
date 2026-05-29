# Invoice generator

Two jobs for Mossend Software Ltd's monthly billing:

1. **Generate client invoices** (money in) from a TOML file → consistent, auto-numbered PDF.
2. **Track subcontractor invoices** (money out) in SQLite → save, list, mark paid, reconcile.

CLI-first; a basic HTML GUI is planned on top of the same engine.

## Setup

```sh
make install        # creates .venv and installs the package + dev deps
```

Your real company details (name, VAT, bank) live in `config/company.local.toml`
(gitignored). `config/company.toml` is a tracked template — copy it and edit.
`load_company()` prefers the `.local` file automatically, so bank details are
never committed.

## Generate a client invoice

Write a TOML per client/month (see `invoices/example.toml`), then:

```sh
make invoice TOML=invoices/example.toml
# or
.venv/bin/invoice generate invoices/example.toml
```

- Totals and VAT are computed (Decimal, never float).
- The invoice number is allocated automatically (`INVOICE-001`, `-002`, …) and the
  issued invoice is recorded in the DB so numbers never collide. Use `--no-record`
  to render without reserving a number.
- Lines can be **day-rate** (`day_rate` + `days`), **unit** (`unit_price` + `quantity`)
  or **flat** (`amount`). Optional `resource` and `days_worked` extras render as
  sub-detail for clients who ask for them.
- The PDF lands in `output/<invoice_number>.pdf`.

## Stored clients and contractors

Avoid re-typing details every month — store them once and reference by key.

```sh
invoice client add fibrus --name "Fibrus Ltd" --legal-name "Fibrus Networks Ltd" \
    --address "108-113 Dargan Crescent" --address "Belfast" --address "BT3 9JP" \
    --country "United Kingdom" --contact "accounts@fibrus.com" --tax-id "..."
invoice client list / show <key> / rm <key>

invoice contractor add abbey --name "Abbey McKee" --role "Python Developer" --day-rate 400
invoice contractor list / rm <key>
```

A TOML then references them:

```toml
[client]
ref = "roboyo"            # pulls address, legal name, tax ID, VAT/terms

[[line_items]]
contractor = "abbey"      # pulls "Python Developer - Abbey McKee" and £400/day
days = 22
overtime_days = 3         # optional: 3 days billed at 1.5x on a separate line
note = "(MINUS 6 DAYS)"   # optional: appended to the description
# day_rate / role / description here override the stored values for this line
```

Each contractor's days are independent. Overtime defaults to 1.5x; override per
line with `overtime_multiplier`. See `invoices/2026-05/roboyo.toml` for a full example.

## Track subcontractor invoices

```sh
.venv/bin/invoice sub add --contractor "Jane Dev Ltd" --ref JD-05 --total 4200 --vat 700 --file ~/Downloads/their_invoice.pdf
.venv/bin/invoice sub list --unpaid
.venv/bin/invoice sub pay 1 --ref FPS-9981
make sub-reconcile          # paid/unpaid totals + outstanding list
```

Attached files are copied into `data/subcontractor_files/`. A
`(contractor, reference)` pair is unique, so the same invoice can't be entered twice.

## Tests

```sh
make test
```

## Data layout

- `data/invoices.db` — SQLite store (client + subcontractor invoices). Override with `--db` or `$INVOICE_DB`.
- `data/subcontractor_files/` — stored copies of received contractor invoices.
- `output/` — generated client-invoice PDFs.

All of `data/` and `output/` are gitignored.
