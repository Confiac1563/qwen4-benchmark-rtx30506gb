# Review Pull Request — Module Thanh Toán

---

## 1. Danh sách lỗi chi tiết

### 1.1. Lỗi Import & Khởi tạo

| # | Vị trí | Mô tả | Hậu quả thực tế |
|---|---------|-------|------------------|
| 1 | `from datetime import datetime` | `datetime.utcnow()` đã bị **deprecated** từ Python 3.12 | Sinh `DeprecationWarning`; nếu bật `-W error` sẽ crash |
| 2 | `HTTPException` được raise bên trong `record_payment()` | Nếu module `record_payment` được import/tái sử dụng ngoài context FastAPI, `HTTPException` có thể không được import đúng | Traceback `HTTPException is not defined` trong một số trường hợp |
| 3 | `import json, time, threading, hashlib, logging` | Gộp nhiều import trên một dòng, khó theo dõi dependency | Khó maintain, khó phát hiện import thừa/thiếu |

### 1.2. Lỗi Idempotency (Trùng lặp)

| # | Vị trí | Mô tả | Hậu quả thực tế |
|---|---------|-------|------------------|
| 4 | `_checksum(p.dict())` dùng `json.dumps()` | `json.dumps()` **không đảm bảo thứ tự key** giữa các phiên bản Python/runtime khác nhau. Cùng một payload có thể sinh ra checksum khác nhau | **Hai request cùng `idempotency_key` nhưng tính ra checksum khác → ghi hai entry → tính tiền hai lần** |
| 5 | Checksum dùng `md5` | MD5 không phải là hàm chống trùng lặp mật khẩu; hơn nữa, nó được dùng cho mục đích idempotency chứ không phải checksum dữ liệu | Không cần thiết; `idempotency_key` do client gửi đã là khoá tự nhiên |
| 6 | `idempotency_key` mặc định `""` | Nếu client quên gửi, tất cả request không có key đều dùng chung checksum `""` → **xung đột giữa các order khác nhau** | Request hợp lệ bị từ chối là duplicate |
| 7 | Kiểm tra `if key in LEDGER` **trước** `with LOCK` | Hai worker/thread có thể cùng đọc thấy key chưa tồn tại, rồi cùng ghi | **Race condition → double entry** |

### 1.3. Lỗi Concurrency & Multi-Worker

| # | Vị trí | Mô tả | Hậu quả thực tế |
|---|---------|-------|------------------|
| 8 | `LEDGER = {}` là biến module-level | Với `workers=4` trong uvicorn, **mỗi worker là một process riêng** → mỗi process có bản `LEDGER` độc lập | **Request cùng order_id rơi vào worker khác → không thấy entry cũ → ghi trùng** |
| 9 | `threading.Lock` chỉ bảo vệ trong 1 process | Lock không có tác dụng giữa các process | **Hai worker cùng xử lý một order, cả hai đều ghi entry** |
| 10 | `global LEDGER` trong `record_payment` | Gán lại biến global không cần thiết (chỉ mutate dict), gây hiểu nhầm | Code khó đọc, không gây lỗi runtime nhưng là anti-pattern |

### 1.4. Lỗi Tiền tệ & Làm tròn

| # | Vị trí | Mô tả | Hậu quả thực tế |
|---|---------|-------|------------------|
| 11 | `amount: float` trong Pydantic model | Float không chính xác cho tiền tệ. `0.1 + 0.2 != 0.3` | **Sai số tích luỹ → lệch 0.01 so với kế toán** |
| 12 | `total += e["amount"] * 100` rồi `/ 100` | Nhân float với 100 rồi chia 100 không giải quyết được vấn đề float | **Vẫn sai số float** |
| 13 | Không validate `amount` theo precision của currency | VND không có decimal, USD/EUR có 2 decimal |接受 amount = 100.123 VND → sai nghiệp vụ |

### 1.5. Lỗi Persistence

| # | Vị trí | Mô tả | Hậu quả thực tế |
|---|---------|-------|------------------|
| 14 | `LEDGER = {}` chỉ lưu trong RAM | **Không có cơ chế lưu trữ bền vững** | **Container restart → mất toàn bộ ledger → đối soát cuối ngày lệch** |

### 1.6. Lỗi Retry

| # | Vị trí | Mô tả | Hậu quả thực tế |
|---|---------|-------|------------------|
| 15 | `retry()`