# Review Kiến trúc Module `OrderService`

---

## 1. Danh sách lỗi theo mức độ nghiêm trọng

| # | Mức độ | Vị trí | Mô tả lỗi | Hậu quả thực tế | Cách sửa |
|---|--------|--------|-----------|------------------|----------|
| 1 | **Critical** | `ORDERS`, `AUDIT`, `counter`, `taxRate` (static fields) | Dùng `HashMap`, `ArrayList`, `int`, `double` static không có đồng bộ hoá, chia sẻ giữa 32 worker trong cùng JVM | Mất dữ liệu, `ConcurrentModificationException`, trùng ID, sai tiền | Thay bằng Spring Bean có scope phù hợp + DB persistence; dùng `ConcurrentHashMap` nếu vẫn in-memory |
| 2 | **Critical** | `createOrder`, `addItem`, `recalculate`, `applyDiscount`, `revenueByCustomer` | Dùng `double` cho tiền tệ | Sai số dấu phẩy động (ví dụ `0.1 + 0.2 ≠ 0.3`), kế toán không đối soát được | Dùng `BigDecimal` với `RoundingMode.HALF_UP` và scale=2 |
| 3 | **Critical** | `removeItem` | So sánh `cur.sku == sku` (so sánh tham chiếu, không phải nội dung) | Không bao giờ xoá item đúng, hoặc xoá nhầm | Dùng `Objects.equals(cur.sku, sku)` hoặc `cur.sku.equals(sku)` |
| 4 | **Critical** | `archiveAll` | Xóa phần tử khỏi `ORDERS` (HashMap) trong khi đang duyệt `ORDERS.values()` | `ConcurrentModificationException` → crash, mất toàn bộ đơn hàng | Dùng `Iterator.remove()` hoặc thu thập key rồi xóa sau |
| 5 | **Critical** | `checkout` → `sendReceipt` | Ghi file rồi không đóng `FileWriter` (rò rỉ tài nguyên); nếu pod bị kill giữa lúc ghi file và cập nhật status → mất tiền | Receipt đã gửi nhưng đơn vẫn `NEW` → khách bị charge 2 lần hoặc không được ghi nhận | Dùng try-with-resources; ghi vào DB/queue trước, gửi receipt sau (event-driven) |
| 6 | **Critical** | `counter = counter + 1` | Không atomic, không synchronized | Hai luồng đọc cùng giá trị → sinh ra ID trùng nhau → ghi đè đơn hàng | Dùng `AtomicLong`, Snowflake ID, hoặc DB sequence |
| 7 | **High** | `createOrder` | Tính thuế: `total + total * taxRate` nhưng `addItem` tính `item.quantity * item.unitPrice * (1 + taxRate)` → công thức không nhất quán | Tổng tiền sai khi thêm item vào đơn hiện có | Thống nhất một công thức duy nhất trong `recalculate()` |
| 8 | **High** | `checkout` | Không có null-check khi `ORDERS.get(orderId)` trả về null | `NullPointerException` → 500 error, không rõ nguyên nhân | Kiểm tra null, ném `OrderNotFoundException` |
| 9 | **High** | `cancel` | Không kiểm tra trạng thái đơn (đơn đã PAID vẫn cancel, restock nhưng không hoàn tiền) | Khách bị restock nhưng không được hoàn tiền; kế toán không khớp | Kiểm tra trạng thái, nếu PAID thì trigger refund flow |
| 10 | **High** | `applyDiscount` | Không validate `percent` âm hoặc ≥ 100 ngoài khoảng `(0, 100)` → nếu `percent = -50` thì tăng tiền | Có thể tăng giá đơn hàng | Validate chặt hơn, dùng `BigDecimal` |
| 11 | **High** | `topSpenders` | Comparator `(int)(a.getValue() - b.getValue())` → overflow khi giá trị lớn, và sắp xếp **tăng dần** thay vì giảm dần | Kết quả sai, có thể ClassCastException hoặc kết quả đảo ngược | Dùng `Comparator.comparing(...).reversed()` |
| 12 | **Medium** | `Order`, `Item` | Tất cả field `public`, không có constructor phòng vệ, không có `equals`/`hashCode` | Không thể dùng làm key trong Set/Map, dễ bị thay đổi từ bên ngoài | Đóng gói, immutable, override `equals`/`hashCode` |
| 13 | **Medium** | `exportCsv` | Không thêm `\n` giữa các dòng, không escape dấu phẩy trong field | File CSV không hợp lệ, parse sai | Thêm `\n`, escape đúng chuẩn RFC 4180 |
| 14 | **Medium** | `AUDIT` | `List<String>` không giới hạn kích thước, không có timestamp | Phình vô hạn trong RAM, không đối soát được thời điểm | Dùng DB/append-only log, thêm timestamp ISO-8601 |
| 15 | **Medium** | `findByCustomer` | Duyệt toàn bộ `ORDERS.values()` → O(n) với 2 triệu đơn | P99 > 200 ms khi dữ liệu lớn | Index theo `customerId` trong DB |
| 16 | **Low** | `createOrder` | `items.size() == 0` thay vì `items.isEmpty()` | Không phải lỗi nhưng không idiomatic | Dùng `isEmpty()` |
| 17 | **Low** | `sendReceipt` | Ghi file local (`receipts/`) → không hoạt động trong container, mất khi pod restart | Receipt không được lưu | Gửi qua message queue hoặc lưu object storage |
| 18 | **Low** | `InventoryException` | Dùng cho lỗi "already paid" → sai ngữ nghĩa | Khó debug, sai exception type | Tạo `OrderAlreadyPaidException` riêng |

---

## 2. Phân tích Concurrency

### 2.1 Kịch bản hai luồng cùng gọi `createOrder`

```
Thread A: counter = counter + 1  → đọc counter=5, tính 6
Thread B: counter = counter + 1  → đọc counter=5, tính 6  (chưa thấy update của A)
Thread A: ORDERS.put("ORD-6", orderA)
Thread B: ORDERS.put("ORD-6", orderB)  → GHI ĐÈ đơn của A!
```

**Hậu quả:** Đơn hàng của Thread A bị mất hoàn toàn. Khách hàng A trả tiền nhưng không có đơn.

### 2.2 Kịch bản `checkout` đồng thời

```
Thread A: order.status.equals("NEW") → true, set "PAID"
Thread B: order.status.equals("NEW") → true (chưa thấy update), set "PAID"
→ sendReceipt() được gọi 2 lần → khách bị charge 2 lần
```

### 2.3 `ConcurrentModificationException`

Xảy ra tại:
- `archiveAll()`: `for (Order o : ORDERS.values()) { ORDERS.remove(...) }`
- `removeItem()`: `it.remove()` trên `order.items` an toàn (dùng Iterator), nhưng nếu luồng khác gọi `addItem` cùng lúc trên cùng `order.items` (ArrayList không thread-safe) → CME hoặc mất phần tử.

### 2.4 Lost update

- `counter = counter + 1` không atomic (đọc-modify-viết 3 bước).
- `order.total = order.total + ...` trong `addItem` không atomic.
- `AUDIT.add(...)` trên `ArrayList` không thread-safe → mất entry audit.

### 2.5 Giải pháp đề xuất (32 worker, không khoá toàn cục)

| Vấn đề | Giải pháp |
|---------|-----------|
| Sinh ID | **Snowflake ID** hoặc **UUID v7** (time-ordered, không cần coordination) |
| Lưu trữ đơn hàng | **PostgreSQL** với row-level locking (`SELECT ... FOR UPDATE`) khi checkout |
| Audit log | **Append-only** vào Kafka topic hoặc DB table, không giữ trong RAM |
| Tax rate | Đọc từ **config server** (Spring Cloud Config) hoặc DB, cache local với TTL |
| Checkout idempotent | **Idempotency key** (UUID do client gửi) lưu trong DB với unique constraint |
| In-memory cache (nếu cần) | **Caffeine** cache với `ConcurrentHashMap` backend, eviction policy rõ ràng |

**Không dùng `synchronized` toàn cục** vì sẽ serialize 32 worker → throughput giảm xuống 1. Thay vào đó:
- Optimistic locking (version column) cho update đơn hàng.
- Pessimistic locking (`FOR UPDATE`) chỉ khi checkout (critical section ngắn).

---

## 3. Thiết kế lại lớp `Order` và `Item`

```java
package vn.shop.order.domain;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import java.util.UUID;

public final class Order {

    private final String id;
    private final String customerId;
    private final OrderStatus status;
    private final Instant createdAt;
    private final List<OrderItem> items;
    private BigDecimal subtotal;
    private BigDecimal taxAmount;
    private BigDecimal total;
    private long version; // optimistic locking

    public enum OrderStatus {
        NEW, PAID, CANCELLED, DISCOUNTED, REFUNDED
    }

    private Order(Builder builder) {
        this.id = builder.id != null ? builder.id : UUID.randomUUID().toString();
        this.customerId = Objects.requireNonNull(builder.customerId, "customerId must not be null");
        this.status = OrderStatus.NEW;
        this.createdAt = Instant.now();
        this.items = List.copyOf(builder.items);
        this.version = 0;
        recalculateTotals(builder.taxRate);
    }

    public static Builder builder() {
        return new Builder();
    }

    // Getters (immutable)
    public String getId() { return id; }
    public String getCustomerId() { return customerId; }
    public OrderStatus getStatus() { return status; }
    public Instant getCreatedAt() { return createdAt; }
    public List<OrderItem> getItems() { return items; }
    public BigDecimal getSubtotal() { return subtotal; }
    public BigDecimal getTaxAmount() { return taxAmount; }
    public BigDecimal getTotal() { return total; }
    public long getVersion() { return version; }

    // Package-private mutators (chỉ dùng bởi OrderService trong cùng package)
    void setStatus(OrderStatus newStatus) {
        // State machine validation
        if (this.status == OrderStatus.PAID && newStatus != OrderStatus.CANCELLED && newStatus != OrderStatus.REFUNDED) {
            throw new IllegalStateException("Cannot transition from PAID to " + newStatus);
        }
        if (this.status == OrderStatus.CANCELLED) {
            throw new IllegalStateException("Cannot modify a cancelled order");
        }
        this.status = newStatus;
    }

    void setTotal(BigDecimal subtotal, BigDecimal taxAmount, BigDecimal total) {
        this.subtotal = subtotal;
        this.taxAmount = taxAmount;
        this.total = total;
    }

    void incrementVersion() {
        this.version++;
    }

    private void recalculateTotals(BigDecimal taxRate) {
        BigDecimal sub = BigDecimal.ZERO;
        for (OrderItem item : items) {
            sub = sub.add(item.lineTotal());
        }
        BigDecimal tax = sub.multiply(taxRate).setScale(2, RoundingMode.HALF_UP);
        this.subtotal = sub.setScale(2, RoundingMode.HALF_UP);
        this.taxAmount = tax;
        this.total = sub.add(tax).setScale(2, RoundingMode.HALF_UP);
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (o == null || getClass() != o.getClass()) return false;
        Order order = (Order) o;
        return Objects.equals(id, order.id);
    }

    @Override
    public int hashCode() {
        return Objects.hash(id);
    }

    public static class Builder {
        private String id;
        private String customerId;
        private List<OrderItem> items = new java.util.ArrayList<>();
        private BigDecimal taxRate = new BigDecimal("0.08");

        public Builder id(String id) { this.id = id; return this; }
        public Builder customerId(String customerId) { this.customerId = customerId; return this; }
        public Builder items(List<OrderItem> items) { this.items = new java.util.ArrayList<>(items); return this; }
        public Builder taxRate(BigDecimal taxRate) { this.taxRate = taxRate; return this; }
        public Builder addItem(OrderItem item) { this.items.add(item); return this; }

        public Order build() {
            return new Order(this);
        }
    }
}
```

```java
package vn.shop.order.domain;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Objects;

public final class OrderItem {

    private final String sku;
    private final int quantity;
    private final BigDecimal unitPrice;
    private final String currency;

    public OrderItem(String sku, int quantity, BigDecimal unitPrice, String currency) {
        if (sku == null || sku.isBlank()) {
            throw new IllegalArgumentException("SKU must not be blank");
        }
        if (quantity <= 0) {
            throw new IllegalArgumentException("Quantity must be positive, got: " + quantity);
        }
        if (unitPrice == null || unitPrice.compareTo(BigDecimal.ZERO) < 0) {
            throw new IllegalArgumentException("Unit price must be non-negative");
        }
        this.sku = sku;
        this.quantity = quantity;
        this.unitPrice = unitPrice.setScale(2, RoundingMode.HALF_UP);
        this.currency = Objects.requireNonNull(currency, "currency must not be null");
    }

    public String getSku() { return sku; }
    public int getQuantity() { return quantity; }
    public BigDecimal getUnitPrice() { return unitPrice; }
    public String getCurrency() { return currency; }

    public BigDecimal lineTotal() {
        return unitPrice.multiply(BigDecimal.valueOf(quantity)).setScale(2, RoundingMode.HALF_UP);
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (o == null || getClass() != o.getClass()) return false;
        OrderItem item = (OrderItem) o;
        return quantity == item.quantity
            && Objects.equals(sku, item.sku)
            && Objects.equals(unitPrice, item.unitPrice)
            && Objects.equals(currency, item.currency);
    }

    @Override
    public int hashCode() {
        return Objects.hash(sku, quantity, unitPrice, currency);
    }

    @Override
    public String toString() {
        return "OrderItem{sku='%s', qty=%d, price=%s %s}".formatted(sku, quantity, unitPrice, currency);
    }
}
```

**Điểm cải thiện chính:**
- `final` class, `final` fields → immutable where possible.
- `BigDecimal` cho tiền, scale=2, `HALF_UP`.
- Builder pattern cho `Order` → dễ test, không có constructor quá tải.
- `equals`/`hashCode` dựa trên `id` (business identity).
- Validation trong constructor → fail-fast.
- State machine cho `OrderStatus` → không cho phép transition sai.
- `version` cho optimistic locking.

---

## 4. Viết lại các phương thức nghiệp vụ quan trọng

```java
package vn.shop.order.service;

import vn.shop.order.domain.*;
import vn.shop.order.exception.*;
import vn.shop.order.repository.OrderRepository;
import vn.shop.order.repository.AuditLogRepository;
import vn.shop.order.event.OrderEventPublisher;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.*;

@Service
public class OrderService {

    private final OrderRepository orderRepository;
    private final AuditLogRepository auditLogRepository;
    private final OrderEventPublisher eventPublisher;
    private final TaxRateProvider taxRateProvider;

    public OrderService(OrderRepository orderRepository,
                        AuditLogRepository auditLogRepository,
                        OrderEventPublisher eventPublisher,
                        TaxRateProvider taxRateProvider) {
        this.orderRepository = orderRepository;
        this.auditLogRepository = auditLogRepository;
        this.eventPublisher = eventPublisher;
        this.taxRateProvider = taxRateProvider;
    }

    // ─────────────────────────────────────────────────────────────
    // CREATE ORDER
    // Cần transaction: ghi đơn + audit log cùng lúc
    // Idempotency: client gửi Idempotency-Key header
    // ─────────────────────────────────────────────────────────────
    @Transactional
    public Order createOrder(String customerId, List<OrderItem> items, String idempotencyKey) {
        if (items == null || items.isEmpty()) {
            throw new InvalidOrderException("Order must contain at least one item");
        }

        // Idempotency check
        Optional<Order> existing = orderRepository.findByIdempotencyKey(idempotencyKey);
        if (existing.isPresent()) {
            return existing.get();
        }

        BigDecimal taxRate = taxRateProvider.getCurrentRate();

        Order order = Order.builder()
                .customerId(customerId)
                .items(items)
                .taxRate(taxRate)
                .build();

        orderRepository.save(order);
        auditLogRepository.append("CREATE", order.getId(), customerId,
                order.getTotal().toPlainString(), Instant.now());

        eventPublisher.publishOrderCreated(order);
        return order;
    }

    // ─────────────────────────────────────────────────────────────
    // ADD ITEM
    // Cần transaction: update đơn + recalculate + audit
    // Optimistic locking qua version
    // ─────────────────────────────────────────────────────────────
    @Transactional
    public Order addItem(String orderId, OrderItem newItem) {
        Order order = orderRepository.findByIdForUpdate(orderId)
                .orElseThrow(() -> new OrderNotFoundException(orderId));

        if (order.getStatus() != Order.OrderStatus.NEW) {
            throw new InvalidOrderStateException(
                "Cannot add item to order in status: " + order.getStatus());
        }

        List<OrderItem> updatedItems =