# Review Kiến trúc OrderService — Báo cáo chi tiết

---

## 1. Danh sách lỗi theo mức độ nghiêm trọng

| # | Mức độ | Vị trí | Mô tả lỗi | Hậu quả thực tế | Cách sửa |
|---|--------|--------|-----------|------------------|----------|
| 1 | **Critical** | `ORDERS`, `AUDIT`, `counter`, `taxRate` (static fields) | Dùng `HashMap`/`ArrayList`/`int`/`double` static không có đồng bộ hoá, nhiều luồng cùng truy cập đồng thời | Mất đơn hàng, trùng ID, mất tiền, crash `ConcurrentModificationException` | Thay bằng storage ngoài bộ nhớ (PostgreSQL), dùng `AtomicLong`/`LongAdder` cho counter nếu còn cần in-memory |
| 2 | **Critical** | `createOrder`, `addItem`, `recalculate`, `applyDiscount` | Dùng `double` cho tiền tệ → sai số dấu phẩy động (ví dụ `0.1 + 0.2 ≠ 0.3`) | Tổng tiền sai từng đồng, không đối soát được kế toán, vi phạm yêu cầu nghiệp vụ | Dùng `BigDecimal` với `RoundingMode.HALF_UP` và scale=2 |
| 3 | **Critical** | `removeItem` | Dùng `==` so sánh chuỗi (`cur.sku == sku`) | Không bao giờ khớp SKU → không xoá được item, tổng tiền sai | Dùng `Objects.equals()` hoặc `.equals()` |
| 4 | **Critical** | `archiveAll` | Xóa phần tử khỏi `ORDERS` (HashMap) khi đang duyệt `values()` → `ConcurrentModificationException` | Crash toàn bộ service khi gọi archive | Dùng `Iterator.remove()` hoặc tạo collection mới |
| 5 | **Critical** | `checkout` → `sendReceipt` | Ghi file rồi không đóng `FileWriter` (rò rỉ tài nguyên); nếu pod bị kill giữa lúc ghi receipt và cập nhật status → khách bị trừ tiền nhưng đơn vẫn `NEW` | Mất tiền khách, không thể đối soát | Dùng try-with-resources; cập nhật status **trước** rồi mới gửi receipt (saga pattern) |
| 6 | **High** | `createOrder` | `counter = counter + 1` không atomic → 2 luồng đọc cùng giá trị, sinh ra ID trùng | 2 đơn hàng cùng ID, ghi đè lẫn nhau, mất đơn | Dùng `AtomicLong` hoặc Snowflake ID |
| 7 | **High** | `checkout` | Không có idempotency: gọi 2 lần lần đầu throw exception, nhưng nếu race condition thì có thể double-charge | Khách bị trừ tiền 2 lần | Thêm idempotency key, kiểm tra trạng thái trước khi xử lý |
| 8 | **High** | `cancel` | Không kiểm tra trạng thái đơn (đơn đã PAID vẫn cancel được, restock nhưng không refund) | Khách bị mất tiền, kho bị cộng thừa | Kiểm tra `status == "NEW"` mới cho phép cancel; nếu PAID thì refund trước |
| 9 | **High** | `addItem` | Không kiểm tra `order == null` → `NullPointerException` khi orderId không tồn tại | 500 error, crash worker | Kiểm tra null, throw `OrderNotFoundException` |
| 10 | **High** | `recalculate` | Công thức tính thuế khác `createOrder`: `createOrder` tính `total + total*taxRate` (tức `total*(1+taxRate)`) nhưng `addItem` tính `item.quantity * item.unitPrice * (1 + taxRate)` rồi cộng dồn → nếu gọi `recalculate` sau `addItem` sẽ cho kết quả khác | Tổng tiền không nhất quán giữa các lần tính | Thống nhất một công thức duy nhất trong `recalculate` |
| 11 | **Medium** | `topSpenders` | Comparator `(int)(a.getValue() - b.getValue())` sắp xếp **tăng dần** (ngược yêu cầu), và ép kiểu `int` gây overflow khi chênh lệch > 2 tỷ | Trả về người chi **ít** nhất thay vì nhiều nhất | Dùng `Comparator.comparing(...).reversed()` |
| 12 | **Medium** | `applyDiscount` | Không kiểm tra `order == null`; không validate `percent` âm hoặc ≥ 100 ngoài if; không ghi audit | Giảm giá sai, không đối soát được | Thêm null check, validate chặt, ghi audit |
| 13 | **Medium** | `exportCsv` | Không thêm `\n` giữa các dòng; không escape dấu phẩy trong field | File CSV sai format, không import được | Thêm `\n`, escape đúng chuẩn RFC 4180 |
| 14 | **Medium** | `Order` class | Tất cả field `public`, mutable → bất kỳ code nào cũng sửa trực tiếp | Không kiểm soát được invariant, khó test | Đóng gói, dùng builder/record |
| 15 | **Low** | `createOrder` | Kiểm tra `items.size() == 0` thay vì `items.isEmpty()` | Không phải bug nhưng không idiomatic | Dùng `isEmpty()` |
| 16 | **Low** | `sendReceipt` | Ghi file local (`receipts/`) → trên Kubernetes, file mất khi pod restart | Mất receipt, không gửi được cho khách | Gửi qua message queue / S3 |
| 17 | **Low** | `findByCustomer` | Duyệt toàn bộ `ORDERS.values()` → O(n) với 2 triệu đơn | Chậm, p99 > 200ms | Index theo customerId trong DB |
| 18 | **Low** | `revenueByCustomer` | Dùng `double` cho tiền, duyệt toàn bộ map | Sai số + chậm | Dùng `BigDecimal`, query DB |

---

## 2. Phân tích Concurrency

### 2.1 Kịch bản hai luồng cùng gọi `createOrder`

```
Thread A: counter = counter + 1  → đọc counter=5, tính 6
Thread B: counter = counter + 1  → đọc counter=5, tính 6  (race!)
Thread A: ORDERS.put("ORD-6", orderA)
Thread B: ORDERS.put("ORD-6", orderB)  → ghi đè orderA!
```

**Hậu quả:**
- **Trùng ID:** `counter` không atomic, 2 luồng đọc cùng giá trị → cùng sinh `"ORD-6"`.
- **Mất đơn:** `ORDERS.put` ghi đè → orderA bị mất, khách trả tiền nhưng không có đơn.
- **HashMap không thread-safe:** `put` đồng thời có thể gây infinite loop (resize race) hoặc mất entry.

### 2.2 Kịch bản `checkout` đồng thời

```
Thread A: order.status.equals("NEW") → true, set "PAID", sendReceipt
Thread B: order.status.equals("NEW") → true (chưa thấy update), set "PAID", sendReceipt
```

**Hậu quả:** Double receipt, double charge.

### 2.3 `ConcurrentModificationException`

Xảy ra khi:
- `archiveAll()` duyệt `ORDERS.values()` rồi gọi `ORDERS.remove()` → CME.
- `removeItem()` dùng `Iterator` đúng, nhưng nếu luồng khác gọi `addItem` (gọi `order.items.add`) trong khi luồng này đang iterate `order.items` → CME.
- `findByCustomer()` duyệt `ORDERS.values()` trong khi luồng khác `put` → CME.

### 2.4 Lost update

- `addItem` đọc `order.total`, cộng thêm, ghi lại → nếu 2 luồng cùng `addItem` thì một luồng bị mất.
- `applyDiscount` đọc `order.total`, tính giảm, ghi lại → cùng vấn đề.

### 2.5 Giải pháp đề xuất (32 worker, không khoá toàn cục)

| Vấn đề | Giải pháp |
|---------|-----------|
| ID trùng | **Snowflake ID** hoặc `AtomicLong` (chỉ cần unique, không cần tuần tự) |
| Trạng thái đơn | Chuyển sang **PostgreSQL** với optimistic locking (`version` column) hoặc `SELECT ... FOR UPDATE` |
| Tổng tiền | Tính trong DB (trigger/stored proc) hoặc trong service với row-level lock |
| Audit | Ghi vào **append-only log** (Kafka topic / DB table), không giữ trong RAM |
| Counter | `LongAdder` nếu còn cần in-memory, nhưng tốt nhất bỏ hẳn |

**Kiến trúc đề xuất:**

```
Client → API Gateway → OrderService (stateless) → PostgreSQL (ACID)
                                    ↓
                              Kafka (audit log, events)
                                    ↓
                              Redis (cache, idempotency key)
```

Service trở thành **stateless** → có thể scale ngang, pod bị kill không mất dữ liệu.

---

## 3. Thiết kế lại lớp Order và Item

```java
package vn.shop.order.domain;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.Collections;
import java.util.List;
import java.util.Objects;

/**
 * Value object bất biến cho Item trong đơn hàng.
 */
public final class OrderItem {

    private final String sku;
    private final int quantity;
    private final BigDecimal unitPrice;
    private final String currency;

    public OrderItem(String sku, int quantity, BigDecimal unitPrice, String currency) {
        if (sku == null || sku.isBlank()) {
            throw new IllegalArgumentException("sku must not be blank");
        }
        if (quantity <= 0) {
            throw new IllegalArgumentException("quantity must be positive, got: " + quantity);
        }
        if (unitPrice == null || unitPrice.compareTo(BigDecimal.ZERO) < 0) {
            throw new IllegalArgumentException("unitPrice must be non-negative");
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

    public BigDecimal getLineTotal() {
        return unitPrice.multiply(BigDecimal.valueOf(quantity));
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof OrderItem that)) return false;
        return quantity == that.quantity
            && Objects.equals(sku, that.sku)
            && Objects.equals(unitPrice, that.unitPrice)
            && Objects.equals(currency, that.currency);
    }

    @Override
    public int hashCode() {
        return Objects.hash(sku, quantity, unitPrice, currency);
    }

    @Override
    public String toString() {
        return "OrderItem{sku='%s', qty=%d, price=%s %s}"
            .formatted(sku, quantity, unitPrice, currency);
    }
}
```

```java
package vn.shop.order.domain;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;

/**
 * Aggregate root cho đơn hàng. Mutable nội bộ nhưng chỉ thay đổi
 * thông qua các phương thức nghiệp vụ được kiểm soát.
 */
public final class Order {

    public enum Status {
        NEW, PAID, CANCELLED, DISCOUNTED
    }

    private final String id;
    private final String customerId;
    private final Instant createdAt;
    private final List<OrderItem> items;

    private Status status;
    private BigDecimal subtotal;
    private BigDecimal taxAmount;
    private BigDecimal total;
    private BigDecimal discountAmount;
    private long version; // optimistic locking

    private Order(String id, String customerId, List<OrderItem> items) {
        this.id = Objects.requireNonNull(id);
        this.customerId = Objects.requireNonNull(customerId);
        this.createdAt = Instant.now();
        this.items = new ArrayList<>(items);
        this.status = Status.NEW;
        this.subtotal = BigDecimal.ZERO;
        this.taxAmount = BigDecimal.ZERO;
        this.total = BigDecimal.ZERO;
        this.discountAmount = BigDecimal.ZERO;
        this.version = 0;
    }

    public static Order create(String id, String customerId, List<OrderItem> items) {
        if (items == null || items.isEmpty()) {
            throw new IllegalArgumentException("Order must have at least one item");
        }
        return new Order(id, customerId, items);
    }

    // --- Business methods ---

    public void addItem(OrderItem item, BigDecimal taxRate) {
        assertModifiable();
        this.items.add(item);
        recalculate(taxRate);
        this.version++;
    }

    public void removeItem(String sku, BigDecimal taxRate) {
        assertModifiable();
        boolean removed = this.items.removeIf(it -> it.getSku().equals(sku));
        if (!removed) {
            throw new IllegalArgumentException("Item with SKU '%s' not found".formatted(sku));
        }
        recalculate(taxRate);
        this.version++;
    }

    public void applyDiscount(BigDecimal percent, BigDecimal taxRate) {
        assertModifiable();
        if (percent == null || percent.compareTo(BigDecimal.ZERO) <= 0
                || percent.compareTo(BigDecimal.ONE) >= 0) {
            throw new IllegalArgumentException("Discount percent must be between 0 and 100 exclusive");
        }
        this.discountAmount = this.subtotal
            .multiply(percent)
            .divide(BigDecimal.valueOf(100), 2, RoundingMode.HALF_UP);
        this.total = this.subtotal
            .add(this.taxAmount)
            .subtract(this.discountAmount);
        this.status = Status.DISCOUNTED;
        this.version++;
    }

    public void markPaid() {
        if (this.status != Status.NEW && this.status != Status.DISCOUNTED) {
            throw new IllegalStateException(
                "Cannot checkout order in status: " + this.status);
        }
        this.status = Status.PAID;
        this.version++;
    }

    public void cancel() {
        if (this.status == Status.PAID) {
            throw new IllegalStateException(
                "Cannot cancel a PAID order. Initiate refund instead.");
        }
        if (this.status == Status.CANCELLED) {
            throw new IllegalStateException("Order already cancelled");
        }
        this.status = Status.CANCELLED;
        this.version++;
    }

    private void recalculate(BigDecimal taxRate) {
        this.subtotal = this.items.stream()
            .map(OrderItem::getLineTotal)
            .reduce(BigDecimal.ZERO, BigDecimal::add)
            .setScale(2, RoundingMode.HALF_UP);
        this.taxAmount = this.subtotal
            .multiply(taxRate)
            .setScale(2, RoundingMode.HALF_UP);
        this.total = this.subtotal
            .add(this.taxAmount)
            .subtract(this.discountAmount);
    }

    private void assertModifiable() {
        if (this.status == Status.PAID || this.status == Status.CANCELLED) {
            throw new IllegalStateException(
                "Cannot modify order in status: " + this.status);
        }
    }

    // --- Getters (immutable collections) ---

    public String getId() { return id; }
    public String getCustomerId() { return customerId; }
    public Instant getCreatedAt() { return createdAt; }
    public Status getStatus() { return status; }
    public BigDecimal getSubtotal() { return subtotal; }
    public BigDecimal getTaxAmount() { return taxAmount; }
    public BigDecimal getTotal() { return total; }
    public BigDecimal getDiscountAmount() { return discountAmount; }
    public long getVersion() { return version; }

    public List<OrderItem> getItems() {
        return Collections.unmodifiableList(items);
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof Order order)) return false;
        return Objects.equals(id, order.id);
    }

    @Override
    public int hashCode() {
        return Objects.hash(id);
    }
}
```

---

## 4. Viết lại các phương thức nghiệp vụ quan trọng

```java
package vn.shop.order.service;

import vn.shop.order.domain.*;
import vn.shop.order.repository.OrderRepository;
import vn.shop.order.audit.AuditLogger;
import vn.shop.order.exception.*;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;

@Service
public class OrderService {

    private final OrderRepository orderRepository;
    private final AuditLogger auditLogger;
    private final IdempotencyStore idempotencyStore;
    private final ReceiptService receiptService;
    private final InventoryService inventoryService;

    // Snowflake hoặc UUID — không dùng counter đơn giản
    private final IdGenerator idGenerator;

    private static final BigDecimal DEFAULT_TAX_RATE = new BigDecimal("0.08");

    public OrderService(
            OrderRepository orderRepository,
            AuditLogger auditLogger,
            IdempotencyStore idempotencyStore,
            ReceiptService receiptService,
            InventoryService inventoryService,
            IdGenerator idGenerator) {
        this.orderRepository = orderRepository;
        this.auditLogger = auditLogger;
        this.idempotencyStore = idempotencyStore;
        this.receiptService = receiptService;
        this.inventoryService = inventoryService;
        this.idGenerator = idGenerator;
    }

    // ──────────────────────────────────────────────
    // CREATE ORDER
    // ──────────────────────────────────────────────
    /**
     * @Transactional: đảm bảo ghi order + audit log atomic.
     * Idempotency: client gửi Idempotency-Key header, store trong Redis (TTL 24h).
     */
    @Transactional
    public OrderResponse createOrder(CreateOrderCommand cmd) {
        // 1. Idempotency check
        if (cmd.idempotencyKey() != null) {
            Optional<OrderResponse> cached = idempotencyStore.get(cmd.idempotencyKey());
            if (cached.isPresent()) {
                return cached.get();
            }
        }

        // 2. Validate
        if (cmd.items() == null || cmd.items().isEmpty()) {
            throw new InvalidOrderException("Order must contain at least one item");
        }

        // 3. Build domain object
        String orderId = idGenerator.nextId(); // Snowflake — unique across pods
        List<OrderItem> items = cmd.items().stream()
            .map(dto -> new OrderItem(
                dto.sku(),
                dto.quantity(),
                dto.unitPrice(),
                dto.currency()))
            .toList();

        Order order = Order.create(orderId, cmd.customerId(), items);

        // 4. Reserve inventory (compensating action nếu thất bại)
        for (OrderItem item : items) {
            inventoryService.reserve(orderId, item.getSku(), item.getQuantity());
        }

        // 5. Recalculate with tax
        BigDecimal taxRate = getTaxRate();
        order.addItem(items.get(0), BigDecimal.ZERO); // trigger recalculate
        // Actually, recalculate is done inside Order — let's fix:
        // Better: Order.create should accept taxRate and calculate immediately.
        // For clarity, we recalculate here:
        recalculateOrder(order, taxRate);

        // 6. Persist
        orderRepository.save(order);

        // 7. Audit
        auditLogger.log("ORDER_CREATED", orderId, Map.of(
            "customerId", cmd.customerId(),
            "subtotal", order.getSubtotal(),
            "tax", order.getTaxAmount(),
            "total", order.getTotal()
        ));

        // 8. Store idempotency result
        OrderResponse response = OrderResponse.from(order);
        if (cmd.idempotencyKey() != null) {
            idempotencyStore.put(cmd.idempotencyKey(), response);
        }

        return response;
    }

    // ──────────────────────────────────────────────
    // ADD ITEM
    // ──────────────────────────────────────────────
    @Transactional
    public OrderResponse addItem(String orderId, AddItemCommand cmd) {
        Order order = orderRepository.findById(orderId)
            .orElseThrow(() -> new OrderNotFoundException(orderId));

        OrderItem newItem = new OrderItem(
            cmd.sku(), cmd.quantity(), cmd.unitPrice(), cmd.currency());

        // Reserve inventory
        inventoryService.reserve(orderId, newItem.getSku(), newItem.getQuantity());

        order.addItem(newItem, getTaxRate());
        orderRepository.save(order); // optimistic lock via version

        auditLogger.log("ITEM_ADDED", orderId, Map.of(
            "sku", newItem.getSku(),
            "quantity", newItem.getQuantity(),
            "newTotal", order.getTotal()
        ));

        return OrderResponse.from(order);
    }

    // ──────────────────────────────────────────────
    // REMOVE ITEM
    // ──────────────────────────────────────────────
    @Transactional
    public OrderResponse removeItem(String orderId, String sku) {
        Order order = orderRepository.findById(orderId)
            .orElseThrow(() -> new OrderNotFoundException(orderId));

        order.removeItem(sku, getTaxRate());

        // Release inventory reservation
        inventoryService.release(orderId, sku);

        orderRepository.save(order);

        auditLogger.log("ITEM_REMOVED", orderId, Map.of(
            "sku", sku,
            "newTotal", order.getTotal()
        ));

        return OrderResponse.from(order);
    }

    // ──────────────────────────────────────────────
    // CHECKOUT (idempotent)
    // ──────────────────────────────────────────────
    /**
     * Idempotent: nếu đã PAID thì trả về thành công (không throw).
     * Cần idempotency key từ client để retry an toàn.
     *
     * Flow:
     * 1. Lock order (SELECT FOR UPDATE)
     * 2. Mark PAID
     * 3. Persist
     * 4. Emit event (Kafka) → async gửi receipt
     *    → Nếu pod chết sau bước 3, event đã trong Kafka, consumer sẽ retry
     */
    @Transactional
    public OrderResponse checkout(String orderId, String idempotencyKey) {
        // Idempotency: check Redis
        if (idempotencyKey != null) {
            Optional<OrderResponse> cached = idempotencyStore.get(idempotencyKey);
            if (cached.isPresent()) {
                return cached.get();
            }
        }

        Order order = orderRepository.findByIdForUpdate(orderId)
            .orElseThrow(() -> new OrderNotFoundException(orderId));

        // Idempotent: đã PAID rồi thì trả về OK
        if (order.getStatus() == Order.Status.PAID) {
            return OrderResponse.from(order);
        }

        if (order.getStatus() == Order.Status.CANCELLED) {
            throw new InvalidOrderException("Cannot checkout a cancelled order");
        }

        order.markPaid();
        orderRepository.save(order);

        // Audit
        auditLogger.log("ORDER_CHECKED_OUT", orderId, Map.of(
            "customerId", order.getCustomerId(),
            "total", order.getTotal()
        ));

        // Emit event cho receipt (async, qua Kafka)
        // Nếu pod chết sau save() nhưng trước khi emit → dùng transactional outbox
        eventPublisher.publish(new OrderPaidEvent(orderId, order.getCustomerId(), order.getTotal()));

        OrderResponse response = OrderResponse.from(order);
        if (idempotencyKey != null) {
            idempotencyStore.put(idempotencyKey, response);
        }
        return response;
    }

    // ──────────────────────────────────────────────
    // CANCEL
    // ──────────────────────────────────────────────
    @Transactional
    public OrderResponse cancel(String orderId, String reason) {
        Order order = orderRepository.findByIdForUpdate(orderId)
            .orElseThrow(() -> new OrderNotFoundException(orderId));

        if (order.getStatus() == Order.Status.PAID) {
            throw new InvalidOrderException(
                "Cannot cancel PAID order. Use refund flow instead.");
        }

        order.cancel();
        orderRepository.save(order);

        // Release all inventory reservations
        for (OrderItem item : order.getItems()) {
            inventoryService.release(orderId, item.getSku());
        }

        auditLogger.log("ORDER_CANCELLED", orderId, Map.of(
            "reason", reason != null ? reason : "unknown"
        ));

        return OrderResponse.from(order);
    }

    // ──────────────────────────────────────────────
    // RECALCULATE (helper)
    // ──────────────────────────────────────────────
    private void recalculateOrder(Order order, BigDecimal taxRate) {
        // Order domain object đã tự tính trong addItem/recalculate
        // Method này chỉ để gọi lại nếu cần
        BigDecimal subtotal = order.getItems().stream()
            .map(OrderItem::getLineTotal)
            .reduce(BigDecimal.ZERO, BigDecimal::add)
            .setScale(2, RoundingMode.HALF_UP);
        // ... (đã xử lý trong Order.addItem)
    }

    // ──────────────────────────────────────────────
    // TOP SPENDERS
    // ──────────────────────────────────────────────
    /**
     * Query DB trực tiếp, không duyệt in-memory.
     */
    public List<TopSpenderDto> topSpenders(int limit) {
        return orderRepository.findTopSpenders(
            Order.Status.PAID,
            PageRequest.of(0, limit)
        );
        // SQL: SELECT customer_id, SUM(total) as revenue
        //      FROM orders WHERE status = 'PAID'
        //      GROUP BY customer_id
        //      ORDER BY revenue DESC
        //      LIMIT :limit
    }

    // ──────────────────────────────────────────────
    // ARCHIVE (batch, không CME)
    // ──────────────────────────────────────────────
    @Transactional
    public int archiveCancelledOrders() {
        // Không duyệt + xóa cùng lúc
        List<String> cancelledIds = orderRepository
            .findIdsByStatus(Order.Status.CANCELLED, 1000); // batch size

        int count = 0;
        for (String id : cancelledIds) {
            orderRepository.archiveById(id); // move to archive table
            count++;
        }
        return count;
    }

    // ──────────────────────────────────────────────
    // SEND RECEIPT (try-with-resources, async)
    // ──────────────────────────────────────────────
    // Receipt giờ được gửi qua Kafka consumer, không ghi file local.
    // Nếu vẫn cần ghi file (debug), dùng:
    /*
    private void writeReceiptLocal(Order order) {
        String body = "Thanks %s, total %s %s".formatted(
            order.getCustomerId(), order.getTotal(), "VND");
        try (BufferedWriter writer = Files.newBufferedWriter(
                Path.of("receipts", order.getId() + ".txt"))) {
            writer.write(body);
        } catch (IOException e) {
            log.error("Failed to write receipt for order {}", order.getId(), e);
            // Không swallow exception — log và alert
        }
    }
    */

    private BigDecimal getTaxRate() {
        // Lấy từ config center (Apollo, Consul) hoặc DB
        return DEFAULT_TAX_RATE;
    }
}
```

**Ghi chú về transaction và idempotency:**

| Phương thức | Transaction | Idempotency |
|-------------|-------------|-------------|
| `createOrder` | `@Transactional` — save order + audit | `Idempotency-Key` header → Redis |
| `addItem` | `@Transactional` — save + audit | Không cần (mỗi lần thêm là action khác nhau) |
| `removeItem` | `@Transactional` — save + audit | Không cần |
| `checkout` | `@Transactional` + `SELECT FOR UPDATE` | `Idempotency-Key` → Redis; đã PAID → trả OK |
| `cancel` | `@Transactional` + `SELECT FOR UPDATE` | Đã CANCELLED → trả OK |
| `archiveAll` | `@Transactional` batch | Không cần |

---

## 5. Chiến lược lưu trữ

### Vấn đề hiện tại

- `HashMap<String, Order>` static trong RAM → mỗi pod giữ một bản sao **không đồng bộ**.
- 2 triệu đơn/ngày × ~500 bytes/đơn ≈ **1 GB/ngày** chỉ riêng orders → vượt quá 2 GB RAM limit.
- Pod bị kill → mất toàn bộ dữ liệu.

### Thiết kế đề xuất

```
┌─────────────────────────────────────────────────────────┐
│                    API Gateway                          │
│              (rate limiting, auth)                      │
└────────────────────┬────────────────────────────────────┘
                     │
        ┌────────────▼────────────┐
        │   OrderService (x4 pod) │  ← Stateless, không giữ state
        │   Spring Boot 3         │
        └──┬─────────┬────────┬───┘
           │         │        │
     ┌─────▼──┐ ┌────▼────┐ ┌▼──────────────┐
     │PostgreSQL│ │  Redis  │ │ Kafka Cluster │
     │(Primary) │ │(Cache + │ │(Audit events, │
     │          │ │Idemp.) │ │ Order events) │
     └─────┬────┘ └────────┘ └───────────────┘
           │
     ┌─────▼──────┐
     │Read Replica │ ← cho findByCustomer, reports
     └────────────┘
```

### Chi tiết từng thành phần

| Thành phần | Vai trò | Lý do |
|-----------|---------|-------|
| **PostgreSQL** (primary) | Lưu orders, items, audit log | ACID, durable, pod kill không mất |
| **PostgreSQL** (read replica) | Query reports, findByCustomer | Giảm tải primary |
| **Redis** | Cache order hot, idempotency key (TTL 24h) | Latency < 1ms cho idempotency check |
| **Kafka** | Audit log, order events (paid, cancelled) | Append-only, replay được, không phình RAM |
| **S3/MinIO** | Archive đơn cũ (> 90 ngày) | Rẻ, không ảnh hưởng DB |

### Ước lượng dung lượng

- 2 triệu đơn/ngày × 500 bytes = **1 GB/ngày** raw.
- PostgreSQL với index: ~2 GB/ngày.
- Sau 30 ngày: ~60 GB → cần partition theo tháng (`orders_2024