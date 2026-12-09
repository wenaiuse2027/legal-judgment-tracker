import time
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright
from db import get_conn

SEARCH_QUERIES = [
    {"category": "INSURANCE", "keyword": "保險契約 理賠 給付保險金"},
    {"category": "INSURANCE", "keyword": "醫療保險 住院 實支實付"},
    {"category": "INSURANCE", "keyword": "意外傷害保險 保險事故 拒賠"},
    {"category": "TRAFFIC", "keyword": "車禍 損害賠償 精神慰撫金"},
    {"category": "TRAFFIC", "keyword": "交通事故 骨折 慰撫金"},
    {"category": "TRAFFIC", "keyword": "車禍 腦震盪 勞動能力減損"},
]

EXCLUDE_WORDS = ("執事聲", "消債", "聲請", "抗告", "裁定", "補", "救", "醫")

def ensure_extra_columns():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("ALTER TABLE structured_cases ADD COLUMN IF NOT EXISTS case_title TEXT;")
            cur.execute("ALTER TABLE structured_cases ADD COLUMN IF NOT EXISTS source_url TEXT;")
            cur.execute("ALTER TABLE raw_cases ADD COLUMN IF NOT EXISTS case_title TEXT;")
            cur.execute("ALTER TABLE raw_cases ADD COLUMN IF NOT EXISTS source_url TEXT;")
        conn.commit()

def run_crawl(days_back: int = 365):
    ensure_extra_columns()
    now_tw = datetime.now(timezone(timedelta(hours=8)))
    start_dt = now_tw - timedelta(days=days_back)

    start_roc = f"{start_dt.year - 1911:03d}{start_dt.strftime('%m%d')}"
    end_roc = f"{now_tw.year - 1911:03d}{now_tw.strftime('%m%d')}"

    total_new = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        for q in SEARCH_QUERIES:
            print(f"搜尋 [{q['category']}] 關鍵字：{q['keyword']}（民國 {start_roc} ~ {end_roc}）")
            try:
                page.goto("https://judgment.judicial.gov.tw/FJUD/Default_AD.aspx", timeout=60000)
                if page.locator("input[value='V']").count() > 0:
                    page.check("input[value='V']")
                if page.locator("#dy1").count() > 0:
                    page.fill("#dy1", start_roc[:3])
                    page.fill("#dm1", start_roc[3:5])
                    page.fill("#dd1", start_roc[5:7])
                    page.fill("#dy2", end_roc[:3])
                    page.fill("#dm2", end_roc[3:5])
                    page.fill("#dd2", end_roc[5:7])
                if page.locator("#jud_kw").count() > 0:
                    page.fill("#jud_kw", q["keyword"])
                if page.locator("#btnQry").count() > 0:
                    page.click("#btnQry")

                page.wait_for_timeout(4500)

                candidates = []
                for frame in page.frames:
                    try:
                        items = frame.eval_on_selector_all(
                            "a[href]",
                            "els => els.map(e => ({href: e.getAttribute('href') || '', text: (e.innerText || '').trim()}))"
                        )
                        for it in items:
                            h = it["href"]
                            txt = " ".join(it["text"].split())
                            if not h or not txt or "年度" not in txt:
                                continue
                            if any(w in txt for w in EXCLUDE_WORDS):
                                continue
                            if any(k in h.lower() for k in ["data.aspx", "jdoc"]):
                                candidates.append({"href": h, "text": txt})
                    except Exception:
                        pass

                print(f"篩選後找到 {len(candidates)} 筆實體判決連結")

                for item in candidates[:15]:
                    href = item["href"]
                    title = item["text"]
                    detail_url = href if href.startswith("http") else f"https://judgment.judicial.gov.tw/FJUD/{href.lstrip('/')}"
                    detail_page = context.new_page()
                    try:
                        detail_page.goto(detail_url, timeout=30000)
                        detail_page.wait_for_timeout(1500)
                        body_text = detail_page.locator("body").inner_text()
                        case_id = href.split("id=")[-1].split("&")[0] if "id=" in href else title[:80]
                        if case_id and len(body_text) > 500:
                            with get_conn() as conn:
                                with conn.cursor() as cur:
                                    cur.execute("""
                                        INSERT INTO raw_cases (case_id, source, category, decision_date, summary_excerpt, ai_status, case_title, source_url)
                                        VALUES (%s, 'COURT', %s, %s, %s, 'PENDING', %s, %s)
                                        ON CONFLICT (case_id) DO NOTHING
                                        RETURNING case_id
                                    """, (case_id, q["category"], now_tw.strftime("%Y-%m-%d"), body_text[:12000], title, detail_url))
                                    inserted = cur.fetchone()
                                conn.commit()
                            if inserted:
                                total_new += 1
                                print(f"新增判決：{title[:35]}")
                    except Exception as e:
                        print(f"讀取單筆失敗：{e}")
                    finally:
                        detail_page.close()
                    time.sleep(1)

            except Exception as e:
                print(f"查詢 [{q['category']}] 發生錯誤：{e}")

        browser.close()

    print(f"本次爬蟲結束，共新增 {total_new} 筆新判決。")

if __name__ == "__main__":
    run_crawl(days_back=365)
