import time
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright
from db import insert_case_if_new

SEARCH_QUERIES = [
    {"category": "INSURANCE", "keyword": "保險"},
    {"category": "TRAFFIC", "keyword": "精神慰撫金"},
]

def run_crawl(days_back: int = 30):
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

                page.wait_for_timeout(4000)

                # 同時收集主頁與所有 frame 中的連結
                all_hrefs = []
                for frame in page.frames:
                    try:
                        hrefs = frame.eval_on_selector_all(
                            "a[href]",
                            "els => els.map(e => ({href: e.getAttribute('href') || '', text: (e.innerText || '').trim()}))"
                        )
                        for item in hrefs:
                            h = item["href"]
                            if any(k in h.lower() for k in ["data.aspx", "jdoc", "jid", "qryresult"]):
                                all_hrefs.append(item)
                    except Exception:
                        pass

                print(f"找到 {len(all_hrefs)} 筆候選連結")

                for item in all_hrefs[:10]:  # 測試階段先抓前 10 筆，確認流程順暢
                    href = item["href"]
                    title = item["text"]
                    detail_url = href if href.startswith("http") else f"https://judgment.judicial.gov.tw/FJUD/{href.lstrip('/')}"
                    detail_page = context.new_page()
                    try:
                        detail_page.goto(detail_url, timeout=30000)
                        detail_page.wait_for_timeout(1500)
                        body_text = detail_page.locator("body").inner_text()
                        case_id = href.split("id=")[-1].split("&")[0] if "id=" in href else (title[:60] or detail_url[-40:])
                        if case_id and len(body_text) > 200:
                            is_new = insert_case_if_new(
                                case_id=case_id,
                                source="COURT",
                                category=q["category"],
                                decision_date=now_tw.strftime("%Y-%m-%d"),
                                text=body_text,
                            )
                            if is_new:
                                total_new += 1
                                print(f"新增判決：{case_id}")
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
    run_crawl(days_back=30)
