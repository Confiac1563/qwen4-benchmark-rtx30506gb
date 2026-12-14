# Review Kiến trúc Module `OrderService` — Sàn Thương Mại Điện Tử

---

## 1. Danh sách lỗi theo mức độ nghiêm trọng

| # | Mức độ | Vị trí | Mô tả lỗi | Hậu quả thực tế | Cách sửa |
|---|--------|--------|-----------|------------------|----------|
| 1 | **Critical** | `ORDERS`, `AUDIT`, `counter`, `taxRate` (static fields) | Dùng `HashMap`/`ArrayList`/`int`/`double` static không có đồng bộ hoá, chia sẻ giữa 32 worker trong cùng JVM (hoặc nhiều pod). | Mất dữ liệu đơn hàng, ghi đè trạng thái, crash `ConcurrentModificationException`, sai tiền. | Thay bằng storage ngoài bộ nhớ (PostgreSQL + cache), dùng `ConcurrentHashMap` tạm thời nếu vẫn giữ in-memory. |
| 2 | **Critical** | `createOrder`, `addItem`, `recalculate`, `applyDiscount` | Dùng `double` cho tiền tệ → sai số dấu phẩy động (ví dụ `0.1 + 0.2 ≠ 0.3`). | Tổng tiền sai từng đồng, không đối soát được kế toán, vi phạm yêu cầu "chính xác đến từng đồng". | Dùng `BigDecimal` với `RoundingMode.HALF_UP` và scale=2. |
| 3 | **Critical** | `counter = counter + 1` trong `createOrder` | Race condition: nhiều luồng đọc cùng giá trị `counter` → sinh ra trùng ID đơn hàng. | Hai đơn hàng cùng ID, ghi đè nhau, mất đơn của khách. | Dùng `AtomicLong`, Snowflake ID, hoặc ID sinh từ DB sequence. |
| 4 | **Critical** | `archiveAll()` | Xóa phần tử khỏi `HashMap` đang duyệt bằng `for-each` → ném `ConcurrentModificationException`. | Crash service khi archive, mất toàn bộ audit log. | Dùng `Iterator.remove()` hoặc tạo collection mới. |
| 5 | **Critical** | `ORDERS` (in-memory) | Toàn bộ đơn hàng chỉ nằm trong RAM. Pod bị kill (Kubernetes drain) → mất tất cả đơn chưa sync. | Mất tiền khách đã thanh toán, không thể hoàn tiền, vi phạm SLA. | Ghi vào PostgreSQL/WAL trước khi trả response; dùng event sourcing hoặc write-ahead log. |
| 6 | **High** | `removeItem` — `cur.sku == sku` | So sánh chuỗi bằng `==` (so sánh reference) thay vì `.equals()`. | Không bao giờ xóa được item, tổng tiền sai. | Dùng `cur.sku.equals(sku)`. |
| 7 | **High** | `checkout` — `order.status.equals("PAID")` | Nếu `order` là null (ID không tồn tại) → `NullPointerException`. | 500 error, khách không thanh toán được. | Kiểm tra null trước khi truy cập. |
| 8 | **High** | `sendReceipt` — `FileWriter` | Không đóng `FileWriter` (rò rỉ tài nguyên/file handle). | Sau nhiều đơn, exhaust file descriptor → crash. | Dùng try-with-resources. |
| 9 | **High** | `sendReceipt` | Ghi file local `"receipts/"` — không hoạt động trong container, mất khi pod restart. | Receipt không được gửi, không có bằng chứng giao dịch. | Gửi qua message queue (Kafka) hoặc ghi vào DB + S3. |
| 10 | **High** | `addItem` | Không kiểm tra `order` null, không kiểm tra trạng thái đơn (đơn đã PAID vẫn thêm item được). | Khách thêm item vào đơn đã thanh toán → sai tiền. | Validate trạng thái đơn trước khi sửa. |
| 11 | **High** | `cancel` | Không kiểm tra trạng thái đơn (đơn đã PAID vẫn cancel, restock nhưng không hoàn tiền). | Hàng tồn kho bị cộng lại nhưng tiền không hoàn → sai kế toán. | Chỉ cho phép cancel đơn NEW; đơn PAID phải qua quy trình refund. |
| 12 | **Medium** | `topSpenders` | `(int)(a.getValue() - b.getValue())` — ép kiểu từ double sang int gây overflow và mất thứ tự; sắp xếp **tăng dần** thay vì giảm dần. | Kết quả sai hoàn toàn, top spenders thực ra là bottom spenders. | Dùng `Comparator.comparing(...).reversed()` trên `BigDecimal`. |
| 13 | **Medium** | `applyDiscount` | Không kiểm tra đơn đã PAID hay chưa; không validate `percent` âm hoặc ≥100 đúng cách (cho phép 0). | Giảm giá cho đơn đã thanh toán → sai tiền. | Chỉ áp dụng discount trước checkout; validate range. |
| 14 | **Medium** | `exportCsv` | Không escape dấu phẩy trong field; thiếu dòng mới (`\n`) giữa các record. | File CSV không parse được, dữ liệu corrupted. | Dùng CSV library (OpenCSV, Jackson CSV). |
| 15 | **Medium** | `AUDIT` (static `ArrayList`) | Không bao giờ xóa, phình vô hạn trong RAM; không đồng bộ hoá. | OOM sau vài ngày; mất audit khi pod restart. | Ghi audit vào DB/log append-only; dùng ring buffer nếu cần in-memory. |
| 16 | **Medium** | `Order` class | Tất cả field `public`, mutable, không có constructor bảo toàn bất biến. | Bất kỳ code nào cũng sửa trực tiếp → không kiểm soát được. | Đóng gói, dùng builder, field `final` cho thứ bất biến. |
| 17 | **Low** | `createOrder` | `items.size() == 0` thay vì `items.isEmpty()`. | Không phải bug nhưng không idiomatic. | Dùng `isEmpty()`. |
| 18 | **Low** | `checkout` | Dùng `InventoryException` cho lỗi "already paid" — sai ngữ nghĩa. | Khó debug, exception không đúng loại. | Tạo `IllegalStateException` hoặc custom `OrderAlreadyPaidException`. |
| 19 | **Low** | `setTaxRate` | `synchronized` trên static method nhưng `getTaxRate` không synchronized → đọc giá trị stale. | Thuế có thể sai trong một khoảng thời gian ngắn. | Dùng `volatile` hoặc `AtomicReference`. |
| 20 | **Low** | `findByCustomer` | Duyệt toàn bộ `ORDERS` O(n) — không có index. | Với 2 triệu đơn/ngày, mỗi query duyệt hàng triệu phần tử → p99 >> 200ms. | Dùng index theo `customerId` (DB index hoặc secondary map). |

---

## 2. Phân tích Concurrency

### 2.1 Kịch bản hai luồng cùng gọi `createOrder` đồng thời

```
Thread A: counter = counter + 1  → đọc counter=5, tính 6
Thread B: counter = counter + 1  → đọc counter=5, tính 6  (