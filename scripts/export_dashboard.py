import os
import json
from datetime import datetime, timezone
from db import get_conn

def export_json():
    output_dir = "docs"
    os.makedirs(output_dir, exist_ok=True)

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    s.case_id,
                    s.category,
                    s.decision_date,
                    s.structured_json,
                    s.updated_at,
                    COALESCE(s.case_title, r.case_title, s.case_id) AS case_title,
                    COALESCE(s.source_url, r.source_url, '') AS source_url,
                    COALESCE(r.summary_excerpt, '') AS excerpt
                FROM structured_cases s
                LEFT JOIN raw_cases r ON s.case_id = r.case_id
                ORDER BY s.decision_date DESC, s.updated_at DESC
            """)
            rows = cur.fetchall()

    cases = []
    for case_id, category, decision_date, structured_json, updated_at, case_title, source_url, excerpt in rows:
        data = structured_json if isinstance(structured_json, dict) else json.loads(structured_json or "{}")
        cases.append({
            "case_id": case_id,
            "case_title": case_title,
            "source_url": source_url,
            "category": category,
            "decision_date": str(decision_date or ""),
            "updated_at": str(updated_at or ""),
            "data": data,
            "excerpt": excerpt[:4000] if excerpt else ""
        })

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_count": len(cases),
        "cases": cases
    }

    with open(os.path.join(output_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"已匯出 {len(cases)} 筆分析判決至 docs/data.json")

if __name__ == "__main__":
    export_json()
