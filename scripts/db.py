import os
import psycopg2
from datetime import datetime

def get_conn():
    return psycopg2.connect(os.environ["DATABASE_URL"])

def init_tables():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS raw_cases (
                    case_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    category TEXT,
                    decision_date TEXT,
                    summary_excerpt TEXT NOT NULL,
                    ai_status TEXT DEFAULT 'PENDING',
                    created_at TEXT
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS structured_cases (
                    case_id TEXT PRIMARY KEY REFERENCES raw_cases(case_id),
                    source TEXT,
                    category TEXT,
                    decision_date TEXT,
                    structured_json JSONB NOT NULL,
                    updated_at TEXT
                );
            """)
        conn.commit()

def insert_case_if_new(case_id: str, source: str, category: str, decision_date: str, text: str) -> bool:
    excerpt = (text or "")[:25000]
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM raw_cases WHERE case_id = %s", (case_id,))
            if cur.fetchone():
                return False
            cur.execute("""
                INSERT INTO raw_cases (case_id, source, category, decision_date, summary_excerpt, ai_status, created_at)
                VALUES (%s, %s, %s, %s, %s, 'PENDING', %s)
            """, (case_id, source, category, decision_date, excerpt, datetime.utcnow().isoformat()))
        conn.commit()
    return True
