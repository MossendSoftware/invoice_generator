"""SQLite store for issued client invoices and received subcontractor invoices.

Money columns hold the Decimal value as TEXT (e.g. ``"1234.50"``) to avoid any
float rounding in storage. Read them back with ``decimal.Decimal``.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(os.environ.get("INVOICE_DB", "data/invoices.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id                  INTEGER PRIMARY KEY,
    key                 TEXT UNIQUE NOT NULL,   -- short slug used to reference, e.g. 'fibrus'
    name                TEXT NOT NULL,          -- short / account name
    legal_name          TEXT,
    address_lines       TEXT,                   -- JSON array of strings
    country             TEXT,
    contact             TEXT,
    tax_id              TEXT,                   -- client's own tax/company ID (optional)
    vat_rate            TEXT,                   -- optional per-client override (e.g. '0.00'); NULL = use default
    payment_terms_days  INTEGER,                -- optional per-client override; NULL = use default
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contractors (
    id          INTEGER PRIMARY KEY,
    key         TEXT UNIQUE NOT NULL,           -- short slug, e.g. 'abbey'
    name        TEXT NOT NULL,                  -- full name, e.g. 'Abbey McKee'
    role        TEXT,                           -- e.g. 'Python Developer'
    day_rate    TEXT,                           -- default client-billing day rate (Decimal string)
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS client_invoices (
    id              INTEGER PRIMARY KEY,
    invoice_number  TEXT UNIQUE NOT NULL,
    client_name     TEXT NOT NULL,
    issue_date      TEXT NOT NULL,
    due_date        TEXT,
    currency        TEXT NOT NULL,
    net_amount      TEXT NOT NULL,
    vat_rate        TEXT NOT NULL,
    vat_amount      TEXT NOT NULL,
    total_amount    TEXT NOT NULL,
    pdf_path        TEXT,
    status          TEXT NOT NULL DEFAULT 'issued',   -- issued | paid | cancelled
    paid_date       TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subcontractor_invoices (
    id                  INTEGER PRIMARY KEY,
    contractor_name     TEXT NOT NULL,
    invoice_reference   TEXT NOT NULL,
    invoice_date        TEXT,
    received_date       TEXT NOT NULL,
    due_date            TEXT,
    currency            TEXT NOT NULL DEFAULT 'GBP',
    net_amount          TEXT NOT NULL,
    vat_amount          TEXT NOT NULL DEFAULT '0.00',
    total_amount        TEXT NOT NULL,
    description         TEXT,
    file_path           TEXT,
    status              TEXT NOT NULL DEFAULT 'unpaid',   -- unpaid | paid
    paid_date           TEXT,
    payment_reference   TEXT,
    created_at          TEXT NOT NULL,
    UNIQUE(contractor_name, invoice_reference)
);
"""


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path is not None else DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn
