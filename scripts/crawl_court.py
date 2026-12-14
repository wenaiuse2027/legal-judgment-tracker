import json
import os
from datetime import datetime, timezone
from pathlib import Path
from db import get_conn


def normalize_structured(raw_val):
    if isinstance(raw_val, dict):
        return raw_val
    if isinstance(raw_val, list):
        for item in raw_val:
            if isinstance(item, dict):
                return item
        return {"items": raw_val}
    if isinstance(raw_val, str):
        s = raw_val.strip()
        if not s:
            return {}
        try:
            parsed = json.loads(s)
            return normalize_structured(parsed)
        except Exception:
            return {"raw_text": s}
    return {}


def export_json():
    out_dir = Path("docs")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "data.json"

    cases = []
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    s.case_id,
                    s.category,
                    s.decision_date,
                    s.structured_json,
                    COALESCE(s.case_title, r.case_title, s.case_id) AS case_title,
                    COALESCE(s.source_url, r.source_url, '') AS source_url,
                    COALESCE(LEFT(r.summary_excerpt, 2500), '') AS excerpt
                FROM structured_cases s
                LEFT JOIN raw_cases r ON s.case_id = r.case_id
                ORDER BY s.decision_date DESC, s.case_id DESC
            """)
            rows = cur.fetchall()

    for case_id, category, decision_date, structured_json, case_title, source_url, excerpt in rows:
        try:
            data = normalize_structured(structured_json)
            cases.append({
                "case_id": case_id,
                "category": category,
                "decision_date": str(decision_date or ""),
                "case_title": case_title or case_id,
                "source_url": source_url or "",
                "excerpt": excerpt or "",
                "data": data,
            })
        except Exception as e:
            print(f"略過格式異常案件 {case_id}：{e}")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_count": len(cases),
        "cases": cases,
    }

    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已匯出 {len(cases)} 筆分析判決至 {out_path}")


if __name__ == "__main__":
    export_json()
