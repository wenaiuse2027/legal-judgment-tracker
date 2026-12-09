import os
import json
import time
from datetime import datetime, timezone
from google import genai
from google.genai import types
from db import get_conn

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "25"))

SYSTEM_INSTRUCTION = """你是台灣保險法與車禍民事損害賠償分析引擎，只能輸出合法 JSON。
若 category 為 INSURANCE：
{"outcome":"保戶全勝|保戶一部勝訴|保險公司勝訴","insurer":"保險公司","product_type":"險種","core_dispute":"核心爭點","claimed_amount":0,"awarded_amount":0,"key_reasons":["理由"]}
若 category 為 TRAFFIC：
{"injuries":["傷勢"],"disability_level":"無或等級","hospital_days":0,"rest_days":0,"plaintiff_fault_ratio":0,"consolatio_assessed_before_fault":0,"consolatio_final_awarded":0}
"""

def run_extraction():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT case_id, source, category, decision_date, summary_excerpt
                FROM raw_cases
                WHERE ai_status = 'PENDING'
                ORDER BY decision_date DESC
                LIMIT %s
            """, (BATCH_SIZE,))
            rows = cur.fetchall()

        if not rows:
            print("目前沒有待分析的新判決。")
            return

        for case_id, source, category, decision_date, excerpt in rows:
            try:
                resp = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=f"類別：{category}\n日期：{decision_date}\n判決內容：\n{excerpt}",
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        response_mime_type="application/json",
                        temperature=0.1,
                    ),
                )
                parsed = json.loads(resp.text)

                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO structured_cases (case_id, source, category, decision_date, structured_json, updated_at)
                        VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                        ON CONFLICT (case_id) DO UPDATE SET
                            structured_json = EXCLUDED.structured_json,
                            updated_at = EXCLUDED.updated_at
                    """, (case_id, source, category, decision_date, json.dumps(parsed, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
                    cur.execute("""
                        UPDATE raw_cases
                        SET ai_status = 'DONE', summary_excerpt = ''
                        WHERE case_id = %s
                    """, (case_id,))
                conn.commit()
                print(f"已完成：{case_id}")
                time.sleep(4.5)  # 配合免費版每分鐘 15 次上限，每筆間隔 4.5 秒
            except Exception as e:
                err_msg = str(e)
                print(f"處理失敗 {case_id}：{err_msg}")
                if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                    print("觸發每分鐘頻率限制，休息 45 秒後繼續...")
                    time.sleep(45)
                else:
                    with conn.cursor() as cur:
                        cur.execute("UPDATE raw_cases SET ai_status = 'ERROR' WHERE case_id = %s", (case_id,))
                    conn.commit()

if __name__ == "__main__":
    run_extraction()
