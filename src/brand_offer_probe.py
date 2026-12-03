
"""CouponHub：第一個品牌優惠官方來源讀取測試。

只讀取網頁與輸出關鍵片段。
不呼叫 LLM，也不寫入 SQLite。
"""

import re
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


from src.brand_sources import BRAND_SOURCES

SOURCE_URL = (
    "https://www.pizzahut.com.tw/promotions/"
    "?mode=cpSch&type=plu"
)


class VisibleTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden_depth += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden_depth = max(0, self.hidden_depth - 1)

    def handle_data(self, data):
        if self.hidden_depth:
            return

        text = re.sub(r"\s+", " ", data).strip()

        if text:
            self.parts.append(text)


def main():
    print("=== CouponHub 品牌官方優惠讀取測試 ===")
    print("品牌：必勝客")
    print("來源：", SOURCE_URL)

    request = Request(
        SOURCE_URL,
        headers={
            "User-Agent": "CouponHub-Course-Prototype/0.1",
        },
    )

    try:
        with urlopen(request, timeout=15) as response:
            content_type = response.headers.get(
                "Content-Type", ""
            )

            if "text/html" not in content_type.lower():
                print("停止：來源不是 HTML 網頁。")
                return

            raw = response.read(600001)

            if len(raw) > 600000:
                print("停止：網頁超出讀取上限。")
                return

            html = raw.decode("utf-8", errors="replace")

            print("HTTP 狀態：", response.status)
            print("實際連線網址：", response.geturl())
            print("HTML 大小：", len(raw), "bytes")
        parser = VisibleTextParser()
        parser.feed(html)
        print("可見文字段數：", len(parser.parts))
        print("文字範例：", parser.parts[:5])
        
        keywords = ("優惠", "外帶", "比薩", "折", "套餐")
        matches = [
            part
            for part in parser.parts
            if any(word in part for word in keywords)
        ]

        print("\n=== 官方頁面關鍵片段 ===")

        if not matches:
            print("沒有找到指定關鍵字，需人工檢查。")
        else:
            for part in list(dict.fromkeys(matches))[:12]:
                print("-", part[:250])

        print("\n本次只讀取官方網頁。")
        print("尚未產生優惠草稿，也未修改 SQLite。")

    except HTTPError as error:
        print(f"HTTP {error.code}：網站拒絕或無法提供內容。")
        print("不繞過網站限制，改採人工核對來源。")

    except (URLError, TimeoutError, OSError) as error:
        print(
            "讀取失敗：",
            type(error).__name__,
            str(error),
        )


if __name__ == "__main__":
    main()
