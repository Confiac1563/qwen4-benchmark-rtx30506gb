<!-- bench-run 9d02fb13 -->
Bạn là senior engineer đang review một pull request trong một service Python xử lý thanh toán.
Service chạy Python 3.12, dùng FastAPI, chạy trong container 1 vCPU / 512 MB RAM, và phải chịu được
khoảng 200 request/giây ở mức tải đỉnh.

Dưới đây là module gốc do một thực tập sinh viết:

```python
import json, time, threading, hashlib, logging
from datetime import datetime
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()
log = logging.getLogger("payments")

LEDGER = {}          # order_id -> list of entries
LOCK = threading.Lock()
RETRY_DELAYS = [1, 2, 4]

class Payment(BaseModel):
    order_id: str
    amount: float
    currency: str
    customer_id: str
    idempotency_key: str = ""

def _checksum(payload):
    raw = json.dumps(payload).encode()
    return hashlib.md5(raw).hexdigest()

def _now():
    return datetime.utcnow().isoformat()

def record_payment(p: Payment):
    global LEDGER
    key = _checksum(p.dict())
    if key in LEDGER:
        return {"status": "duplicate", "key": key}
    if p.amount <= 0:
        raise HTTPException(400, "amount must be positive")
    if p.currency not in ("VND", "USD", "EUR"):
        raise HTTPException(400, "unsupported currency")
    entry = {
        "key": key,
        "amount": p.amount,
        "currency": p.currency,
        "at": _now(),
        "customer": p.customer_id,
    }
    with LOCK:
        entries = LEDGER.setdefault(p.order_id, [])
        entries.append(entry)
    log.info("recorded %s", key)
    return {"status": "ok", "entry": entry}

@app.post("/payments")
def create_payment(p: Payment):
    return record_payment(p)

def retry(fn, *args):
    for delay in RETRY_DELAYS:
        try:
            return fn(*args)
        except Exception:
            time.sleep(delay)
    return fn(*args)

@app.get("/ledger/{order_id}")
def get_ledger(order_id: str):
    total = 0
    for e in LEDGER.get(order_id, []):
        total += e["amount"] * 100
    return {"order_id": order_id, "total": total / 100}
```

Ngoài ra, team đã ghi lại các triệu chứng sau trong 2 tuần chạy staging:

- Đôi khi một request bị tính tiền hai lần dù client gửi cùng `idempotency_key`; nguyên nhân nghi ngờ
  nằm ở cách tính khoá chống trùng.
- Log production có nhiều dòng `Duplicate key` xen kẽ các dòng thanh toán hợp lệ, nhưng không có
  request nào thực sự trùng.
- Khi container restart, toàn bộ ledger biến mất và đối soát cuối ngày lệch.
- Một số request trả về tổng tiền lệch 0.01 so với kỳ vọng của kế toán.
- Thỉnh thoảng service trả 500 với traceback `HTTPException is not defined` hoặc lỗi thiếu import.
- Dưới tải 200 rps, CPU tăng dần và p99 latency vượt 3 giây sau khoảng 10 phút.
- Có lần hai worker xử lý cùng một order và cả hai đều ghi entry, dù đã có LOCK.

Yêu cầu:

1. Chỉ ra từng lỗi trong code (import, kiểu dữ liệu, concurrency, idempotency, persistence,
   làm tròn tiền tệ, xử lý lỗi, hiệu năng) và giải thích hậu quả thực tế của nó.
2. Viết lại module đã sửa hoàn chỉnh. Ràng buộc: dùng `Decimal` cho tiền tệ, dùng
   `idempotency_key` do client cung cấp làm khoá chống trùng, thay `threading.Lock` bằng cơ chế an
   toàn với nhiều worker, không thêm dependency ngoài stdlib + FastAPI + pydantic, giữ nguyên các route.
3. Đề xuất cách lưu ledger bền vững trong giới hạn 512 MB RAM, kèm lý do chọn.
4. Viết một test bằng pytest kiểm tra tính idempotent khi hai request đồng thời.
5. Nêu 3 rủi ro còn lại sau khi sửa mà team nên theo dõi.

Trả lời bằng tiếng Việt, có mục rõ ràng, code trong khối ```python.
Ngoài ra, phần cấu hình và hạ tầng liên quan:

```python
# config.py
import os

DB_URL = os.environ.get("DB_URL")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
TAX_TABLE = {"VN": 0.08, "US": 0.07, "EU": 0.2}

# main.py
import uvicorn
from app import app

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, workers=4)
```

Ghi chú từ team vận hành (cần tính đến khi sửa):

- Container chạy 4 worker uvicorn nhưng biến `LEDGER` là biến module, nên mỗi worker giữ một bản
  ledger riêng; request được load-balance ngẫu nhiên giữa các worker.
- Kế toán đối soát theo đơn vị tiền tệ gốc, không quy đổi, nên mọi phép cộng phải giữ đúng đơn vị.
- Khách hàng có thể gửi lại request sau timeout 30 giây của gateway; gateway không tự retry.
- Log hiện được ghi bằng `print` ở nhiều chỗ thay vì logger, gây khó truy vết.
- `retry()` đang được dùng cho cả lỗi nghiệp vụ (sai số tiền) lẫn lỗi mạng, khiến một request sai
  bị gửi lại 4 lần trước khi trả lỗi.
- Endpoint `/ledger/{order_id}` bị gọi khoảng 500 lần/giây bởi dashboard nội bộ, luôn trả về toàn bộ
  danh sách entry rồi tính tổng ở client.
- Có yêu cầu mới: mỗi entry phải lưu thêm `trace_id` để nối với hệ thống tracing (OpenTelemetry),
  và phải giữ tương thích ngược với client cũ đang đọc trường `at` dạng ISO-8601.
- Không được đổi tên route, không được đổi mã lỗi HTTP hiện có, và mọi thay đổi schema response phải
  là tuỳ chọn (client cũ không được vỡ).

Yêu cầu bổ sung:

6. Chỉ ra những chỗ việc chạy 4 worker làm hành vi hiện tại sai khác so với chạy 1 worker, và cách
   khắc phục tối thiểu (không cần thay toàn bộ kiến trúc).
7. Viết lại phần `retry` để chỉ retry lỗi tạm thời, có backoff luỹ thừa kèm jitter, và không retry
   lỗi 4xx.
8. Đề xuất schema lưu entry mới có `trace_id` mà vẫn tương thích ngược.
9. Nêu cách giảm tải cho endpoint `/ledger/{order_id}` khi bị gọi 500 lần/giây mà không đổi hợp đồng API.
