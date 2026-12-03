
"""CouponHub：八大品牌官方來源設定。

此檔僅保存來源，不抓取網頁、不產生優惠、
不寫入正式 SQLite。
"""

from urllib.parse import urlparse


BRAND_SOURCES = {
    "麥當勞": {
        "category": "美食",
        "url": "https://www.mcdonalds.com/tw/zh-tw/digital/mcdappoffer.html",
    },
    "肯德基": {
        "category": "美食",
        "url": "https://www.kfcclub.com.tw/coupon",
    },
    "必勝客": {
        "category": "美食",
        "url": "https://www.pizzahut.com.tw/promotions/",
    },
    "momo": {
        "category": "商城",
        "url": "https://www.momoshop.com.tw/",
    },
    "蝦皮": {
        "category": "商城",
        "url": "https://shopee.tw/mall",
    },
    "PChome": {
        "category": "商城",
        "url": "https://24h.pchome.com.tw/activity/coupon",
    },
    "foodpanda": {
        "category": "外送",
        "url": "https://www.foodpanda.com.tw/contents/deals",
    },
    "Uber Eats": {
        "category": "外送",
        "url": "https://www.ubereats.com/tw/promo",
    },
}


def main():
    print("=== CouponHub 八大品牌來源檢查 ===")

    assert len(BRAND_SOURCES) == 8

    for brand, info in BRAND_SOURCES.items():
        url = info["url"]

        assert urlparse(url).scheme == "https"
        assert urlparse(url).hostname

        print(
            f"{info['category']}｜"
            f"{brand}｜{url}"
        )

    print("\n八大品牌設定完成。")
    print("本次未抓取優惠，也未修改 SQLite。")


if __name__ == "__main__":
    main()
