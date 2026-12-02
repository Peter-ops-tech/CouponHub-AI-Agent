
"""CouponHub 作業 4：讀取有授權的公開優惠資料。"""
import ssl
import csv
import io
from datetime import datetime, timezone
from urllib.request import Request, urlopen

# 臺北市政府公開優惠資料集（CSV）
SOURCE_NAME = "臺北市政府特約優惠商店及優惠項目一覽表"

SOURCE_URL = (
    "https://data.taipei/api/frontstage/tpeod/"
    "dataset/resource.download"
    "?rid=d3d1dc53-355c-4838-9aa8-d75e98ba10c4"
)

MAX_BYTES = 500_000


def fetch_public_offers():
    """下載公開 CSV，解析成 Python dict 清單。"""

    request = Request(
        SOURCE_URL,
        headers={
            "User-Agent": "CouponHub-Educational-Project/1.0",
            "Accept": "text/csv,application/octet-stream",
        },
    )

    # 設定超時與大小限制，避免無限等待或下載過大資料
    context = ssl.create_default_context()

    # 針對此資料來源的憑證相容性調整
    context.verify_flags &= ~ssl.VERIFY_X509_STRICT

    with urlopen(request, timeout=15, context=context) as response:
        raw = response.read(MAX_BYTES + 1)

    if len(raw) > MAX_BYTES:
        raise ValueError("來源資料超過大小限制。")

    # 常見的臺灣公開 CSV 編碼
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = raw.decode("cp950")

    reader = csv.DictReader(io.StringIO(content))

    if not reader.fieldnames:
        raise ValueError("CSV 缺少欄位標題。")

    records = []
    for row in reader:
        record = {
            str(key).strip(): str(value or "").strip()
            for key, value in row.items()
            if key is not None
        }
        records.append(record)

    return {
        "source_name": SOURCE_NAME,
        "source_url": SOURCE_URL,
        "retrieved_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "count": len(records),
        "records": records,
    }


if __name__ == "__main__":
    print("開始讀取公開優惠資料...")

    try:
        result = fetch_public_offers()

        print("\n來源：", result["source_name"])
        print("取得時間：", result["retrieved_at"])
        print("資料筆數：", result["count"])

        if result["records"]:
            print("\nCSV 欄位：")
            print(list(result["records"][0].keys()))

            print("\n前 3 筆資料預覽：")
            for index, record in enumerate(
                result["records"][:3], start=1
            ):
                print(f"\n第 {index} 筆")
                for key, value in record.items():
                    print(f"{key}: {value[:120]}")

        print("\n讀取流程完成。")
        print("未修改正式 SQLite 資料庫。")

    except Exception as error:
        print(f"\n讀取失敗：{type(error).__name__}: {error}")
        print("請檢查資料來源狀態及網路連線。")
