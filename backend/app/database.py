from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import get_settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT NOT NULL UNIQUE,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 1,

    status TEXT NOT NULL DEFAULT 'needs_review',
    extraction_method TEXT NOT NULL,
    extraction_model TEXT,
    extraction_note TEXT,
    is_ai_extracted INTEGER NOT NULL DEFAULT 0,
    text_source TEXT NOT NULL DEFAULT 'none',
    ocr_confidence REAL,
    raw_text TEXT,
    ai_observations_json TEXT,

    vendor_name TEXT,
    normalized_vendor TEXT,
    invoice_number TEXT,
    normalized_invoice_number TEXT,
    invoice_date TEXT,
    due_date TEXT,
    currency TEXT DEFAULT 'USD',
    purchase_order_number TEXT,
    vendor_tax_id TEXT,
    vendor_address TEXT,

    subtotal REAL,
    tax_rate REAL,
    tax_amount REAL,
    total_amount REAL,

    risk_score INTEGER NOT NULL DEFAULT 0,
    risk_level TEXT NOT NULL DEFAULT 'low',
    issue_count INTEGER NOT NULL DEFAULT 0,

    reviewer_name TEXT,
    review_notes TEXT,
    reviewed_at TEXT,

    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoice_line_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    description TEXT NOT NULL,
    quantity REAL,
    unit_price REAL,
    line_total REAL,
    FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS validation_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    field_path TEXT,
    message TEXT NOT NULL,
    expected_value TEXT,
    actual_value TEXT,
    related_invoice_id INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE,
    FOREIGN KEY (related_invoice_id) REFERENCES invoices(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS processing_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    engine TEXT NOT NULL,
    model TEXT,
    is_ai_extracted INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL,
    error_message TEXT,
    metadata_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT,
    notes TEXT,
    changes_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_invoices_sha256 ON invoices(file_sha256);
CREATE INDEX IF NOT EXISTS idx_invoices_vendor_inv ON invoices(normalized_vendor, normalized_invoice_number);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);
CREATE INDEX IF NOT EXISTS idx_invoices_created_at ON invoices(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_line_items_invoice ON invoice_line_items(invoice_id, position);
CREATE INDEX IF NOT EXISTS idx_issues_invoice ON validation_issues(invoice_id);
CREATE INDEX IF NOT EXISTS idx_runs_invoice ON processing_runs(invoice_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_invoice ON audit_events(invoice_id, created_at DESC);
"""


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_settings().db_file
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def get_db(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
