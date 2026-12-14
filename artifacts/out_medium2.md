# Review Pull Request — Payment Service

---

## 1. Danh sách lỗi chi tiết

### 1.1. Lỗi Import & Cấu hình

| # | Lỗi | Hậu quả thực tế |
|---|------|-----------------|
| 1 | `HTTPException` import đúng trong file này nhưng `retry()` bắt `Exception` chung, bao gồm cả `HTTPException` → lỗi nghiệp vụ 4xx bị retry 4 lần | Một request sai số tiền bị gửi lại 4 lần, tốn tài nguyên, delay thêm 7 giây trước khi trả lỗi |
| 2 | `config.py` tồn tại nhưng không được import ở bất kỳ đâu | `DB_URL`, `REDIS_URL`, `MAX_RETRIES`, `LOG_LEVEL` không có tác dụng |
| 3 | `main.py` chạy `workers=4` nhưng code dùng `threading.Lock` + biến module `LEDGER` | Mỗi worker có bản sao LEDGER riêng → mất tính nhất quán |

### 1.2. Lỗi Idempotency & Concurrency

| # | Lỗi | Hậu quả thực tế |
|---|------|-----------------|
| 4 | **Checksum dùng `json.dumps(p.dict())`** thay vì `idempotency_key` do client cung cấp. Thứ tự key trong dict có thể thay đổi giữa các phiên bản Python/library → cùng một payload có thể sinh ra checksum khác nhau | Hai request giống hệt nhau nhưng bị coi là khác nhau → **tính tiền hai lần** |
| 5 | **Kiểm tra duplicate (`if key in LEDGER`) nằm NGOÀI lock** → race condition giữa check và write | Hai worker cùng check thấy chưa tồn tại, cùng ghi → **double entry** |
| 6 | **`LEDGER` là biến module, không phải shared state** giữa các worker uvicorn | Mỗi worker có ledger riêng, không có locking nào bảo vệ giữa các process |
| 7 | **`global LEDGER`** trong `record_payment` không cần thiết (chỉ mutate, không reassign) | Gây hiểu lầm cho developer, không gây lỗi runtime nhưng là code smell |

### 1.3. Lỗi Tiền tệ & Làm tròn

| # | Lỗi | Hậu quả thực tế |
|---|------|-----------------|
| 8 | **`amount: float`** trong Pydantic model | Float không chính xác cho tiền tệ. Ví dụ: `0.1 + 0.2 = 0.30000000000000004` |
| 9 | **`total += e["amount"] * 100`** rồi chia lại `/100` | Phép nhân chia float gây mất chính xác → **lệch 0.01** so với kế toán |
| 10 | Không validate `amount` theo số chữ số thập phân hợp lệ của từng currency (VND = 0, USD/EUR = 2) | Có thể ghi amount `100.999` VND |

### 1.4. Lỗi Persistence

| # | Lỗi | Hậu quả thực tế |
|---|------|-----------------|
| 11 | **`LEDGER = {}`** là dict in-memory | Container restart → **toàn bộ ledger mất**, đối soát cuối ngày lệch |
| 12 | Không có WAL, không có database | Không thể recover, không audit trail |

### 1.5. Lỗi Hiệu năng & Kiến trúc

| # | Lỗi | Hậu quả thực tế |
|---|------|-----------------|
| 13 | **`/ledger/{order_id}`** tính tổng bằng cách iterate toàn bộ entries mỗi lần gọi | 500 req/s × N entries → CPU tăng dần, **p99 > 3s** |
| 14 | **`time.sleep()`** trong `retry()` blocking event loop (FastAPI sync endpoint nhưng uvicorn workers có thể bị ảnh hưởng) | Thread bị block, giảm throughput |
| 15 | **`hashlib.md5`** cho checksum | MD5 không collision-resistant, dù không phải mục đích security nhưng không nên dùng |
| 16 | **`datetime.utcnow()`** deprecated từ Python 3.12 | Warning, nên dùng `datetime.now(timezone.utc)` |
| 17 | Log dùng `log.info` nhưng team ghi nhận có chỗ dùng `print` | Khó truy vết trong production |

### 1.6. Lỗi Validation & Error Handling

| # | Lỗi | Hậu quả thực tế |
|---|------|-----------------|
| 18 | `idempotency_key: str = ""` — mặc định rỗng, không bắt buộc | Client quên gửi key → không có idempotency protection |
| 19 | Không validate `order_id`, `customer_id` (có thể rỗng, quá dài) | Dữ liệu rác vào ledger |
| 20 | `retry()` không phân biệt lỗi tạm thời vs lỗi nghiệp vụ | Lỗi 400 bị retry → phản hồi chậm, log nhiễu |

---

## 2. Module đã sửa hoàn chỉnh

```python
"""
Payment Service — đã sửa, Python 3.12, FastAPI, 1 vCPU / 512 MB RAM.
"""

import json
import logging
import os
import random
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, field_validator

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
log = logging.getLogger("payments")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DB_PATH = os.environ.get("LEDGER_DB_PATH", "/data/ledger.db")
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))
RETRY_BASE_DELAY = 0.5  # giây
RETRY_MAX_DELAY = 8.0   # giây

SUPPORTED_CURRENCIES = {"VND", "USD", "EUR"}
CURRENCY_DECIMALS = {"VND": 0, "USD": 2, "EUR": 2}

# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------

class Payment(BaseModel):
    order_id: str
    amount: str  # nhận string để parse sang Decimal chính xác
    currency: str
    customer_id: str
    idempotency_key: str

    @field_validator("order_id", "customer_id", "idempotency_key")
    @classmethod
    def not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be empty")
        if len(v) > 128:
            raise ValueError("must be <= 128 characters")
        return v

    @field_validator("currency")
    @classmethod
    def valid_currency(cls, v: str) -> str:
        if v not in SUPPORTED_CURRENCIES:
            raise ValueError(f"unsupported currency: {v}")
        return v

    @field_validator("amount")
    @classmethod
    def valid_amount(cls, v: str) -> str:
        try:
            d = Decimal(v)
        except InvalidOperation:
            raise ValueError("amount must be a valid decimal string")
        if d <= 0:
            raise ValueError("amount must be positive")
        return v


class PaymentResponse(BaseModel):
    status: str
    entry: Optional[dict] = None


class LedgerResponse(BaseModel):
    order_id: str
    total: str  # string để giữ chính xác Decimal
    entries: list[dict]


# ---------------------------------------------------------------------------
# Database Layer (SQLite WAL mode — shared across workers)
# ---------------------------------------------------------------------------

_db_lock = threading.Lock()


def _init_db(path: str) -> sqlite3.Connection:
    """Khởi tạo SQLite với WAL mode cho phép nhiều worker đọc/ghi an toàn."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            idempotency_key TEXT NOT NULL,
            order_id TEXT NOT NULL,
            amount TEXT NOT NULL,          -- Decimal as string
            currency TEXT NOT NULL,
            customer_id TEXT NOT NULL,
            trace_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,      -- ISO-8601 UTC
            UNIQUE(idempotency_key)
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_payments_order_id
        ON payments(order_id)
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_totals (
            order_id TEXT PRIMARY KEY,
            total TEXT NOT NULL DEFAULT '0',
            entry_count INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.commit()
    return conn


# Global connection — mỗi worker process có một connection riêng
# SQLite WAL cho phép nhiều connection cùng đọc/ghi an toàn
_db_conn: Optional[sqlite3.Connection] = None


def get_db() -> sqlite3.Connection:
    global _db_conn
    if _db_conn is None:
        _db_conn = _init_db(DB_PATH)
    return _db_conn


# ---------------------------------------------------------------------------
# Retry Helper — chỉ retry lỗi tạm thời, backoff luỹ thừa + jitter
# ---------------------------------------------------------------------------

class TransientError(Exception):
    """Lỗi tạm thời, có thể retry."""
    pass


def retry_with_backoff(fn, *args, max_retries: int = MAX_RETRIES, **kwargs):
    """
    Retry với exponential backoff + jitter.
    - Chỉ retry TransientError hoặc sqlite3.OperationalError (database locked).
    - KHÔNG retry HTTPException (lỗi 4xx nghiệp vụ).
    """
    last_exception = None
    for attempt in range(max_retries + 1):
        try:
            return fn(*args, **kwargs)
        except (TransientError, sqlite3.OperationalError) as e:
            last_exception = e
            if attempt < max_retries:
                delay = min(RETRY_BASE_DELAY * (2 ** attempt), RETRY_MAX_DELAY)
                jitter = random.uniform(0, delay * 0.1)
                time.sleep(delay + jitter)
                log.warning(
                    "Retry %d/%d after error: %s (delay=%.2fs)",
                    attempt + 1, max_retries, e, delay + jitter
                )
            else:
                log.error("All %d retries exhausted: %s", max_retries, e)
                raise TransientError(f"Operation failed after {max_retries} retries") from e
        # HTTPException và các lỗi khác không được retry — raise ngay
    raise last_exception  # không bao giờ tới đây nhưng an toàn


# ---------------------------------------------------------------------------
# Core Logic
# ---------------------------------------------------------------------------

def _quantize_amount(amount_str: str, currency: str) -> Decimal:
    """Làm tròn amount về số chữ số thập phân hợp lệ của currency."""
    d = Decimal(amount_str)
    places = CURRENCY_DECIMALS