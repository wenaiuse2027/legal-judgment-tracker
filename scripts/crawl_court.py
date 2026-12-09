import time
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright
from db import insert_case_if_new

SEARCH_QUERIES = [
    {"category": "INSURANCE", "keyword": "保險契約 理賠"},
    {"category": "TRAFFIC", "keyword": "損害賠償 精神慰撫金"},
]

COURT_NAMES = {
    "最高法院", "臺灣高等法院", "智慧財產及商業法院",
    "臺灣高等法院 臺中分院", "臺灣高等法院 臺南分院",
    "臺灣高等法院 高雄分院", "臺灣高等法院 花蓮分院",
    "臺灣臺北地方法院", "臺灣士林地方法院", "臺灣新北地方法院",
    "臺灣桃園地方法院", "臺灣新竹地方法院", "臺灣苗栗地方法院",
    "臺灣臺中地方法院", "臺灣彰化地方法院", "臺灣南投地方法院",
    "臺灣雲林地方法院", "臺灣嘉義地方法院", "臺灣臺南地方法院",
    "臺灣高雄地方法院", "臺灣橋頭地方法院", "臺灣屏東地方法院",
    "臺灣宜蘭地方法院", "臺灣花蓮地方法院", "臺灣臺東地方法院",
    "臺灣澎湖地方法院", "福建高等法院金門分院", "福建金門地方法院", "福建連江地方法院",
    "查詢結果"
}

def run_crawl(days_back: int = 14):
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
                            if not h or not txt:
                                continue
                            if txt in COURT_NAMES or txt.isdigit():
                                continue
                            if any(k in h.lower() for k in ["data.aspx", "jdoc"]):
                                candidates.append({"href": h, "text": txt})
                    except Exception:
                        pass

                print(f"過濾後找到 {len(candidates)} 筆疑似判決連結")

                for item in candidates[:10]:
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
                            is_new = insert_case_if_new(
                                case_id=case_id,
                                source="COURT",
                                category=q["category"],
                                decision_date=now_tw.strftime("%Y-%m-%d"),
                                text=body_text,
                            )
                            if is_new:
                                total_new += 1
                                print(f"新增判決：{case_id} | {title[:30]}")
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
    run_crawl(days_back=14)
