<!-- bench-run e5c3a8f2 -->
Bạn là principal engineer phụ trách review kiến trúc cho team backend của một sàn thương mại điện tử.
Team đang chuẩn bị đưa module `OrderService` (Java 21, Spring Boot 3) từ prototype lên production.
Module sẽ được gọi đồng thời bởi 32 worker trong một cụm, mỗi ngày khoảng 2 triệu đơn, dữ liệu lưu tạm
trong bộ nhớ trước khi đồng bộ sang PostgreSQL. Yêu cầu phi chức năng: p99 < 200 ms, không mất dữ liệu
khi một node chết, số tiền phải chính xác đến từng đồng (không sai số dấu phẩy động), và log phải đủ để
đối soát với kế toán.

Dưới đây là toàn bộ file nguồn hiện tại:

```java
package vn.shop.order;

import java.util.*;
import java.util.concurrent.*;
import java.util.stream.Collectors;
import java.io.*;
import java.math.BigDecimal;
import java.time.LocalDateTime;

public class OrderService {

    private static final Map<String, Order> ORDERS = new HashMap<>();
    private static final List<String> AUDIT = new ArrayList<>();
    private static double taxRate = 0.08;
    private static int counter = 0;

    public static class Order {
        public String id;
        public String customerId;
        public double total;
        public String status;
        public LocalDateTime createdAt;
        public List<Item> items = new ArrayList<>();

        public Order(String id, String customerId) {
            this.id = id;
            this.customerId = customerId;
            this.status = "NEW";
            this.createdAt = LocalDateTime.now();
        }
    }

    public static class Item {
        public String sku;
        public int quantity;
        public double unitPrice;
        public String currency;

        public Item(String sku, int quantity, double unitPrice, String currency) {
            this.sku = sku;
            this.quantity = quantity;
            this.unitPrice = unitPrice;
            this.currency = currency;
        }
    }

    public static class InventoryException extends RuntimeException {
        public InventoryException(String msg) { super(msg); }
    }

    public static String createOrder(String customerId, List<Item> items) {
        if (items.size() == 0) {
            throw new IllegalArgumentException("empty order");
        }
        counter = counter + 1;
        String id = "ORD-" + counter;
        Order order = new Order(id, customerId);
        order.items.addAll(items);
        double total = 0;
        for (Item it : items) {
            if (it.quantity < 0) {
                throw new IllegalArgumentException("bad quantity");
            }
            total = total + it.quantity * it.unitPrice;
        }
        order.total = total + total * taxRate;
        ORDERS.put(id, order);
        AUDIT.add("create " + id + " " + total);
        return id;
    }

    public static void addItem(String orderId, Item item) {
        Order order = ORDERS.get(orderId);
        order.items.add(item);
        order.total = order.total + item.quantity * item.unitPrice * (1 + taxRate);
    }

    public static void removeItem(String orderId, String sku) {
        Order order = ORDERS.get(orderId);
        Iterator<Item> it = order.items.iterator();
        while (it.hasNext()) {
            Item cur = it.next();
            if (cur.sku == sku) {
                it.remove();
            }
        }
        recalculate(order);
    }

    public static void recalculate(Order order) {
        double total = 0;
        for (Item it : order.items) {
            total += it.quantity * it.unitPrice;
        }
        order.total = total * (1 + taxRate);
    }

    public static void checkout(String orderId) {
        Order order = ORDERS.get(orderId);
        if (order.status.equals("NEW")) {
            order.status = "PAID";
            AUDIT.add("checkout " + orderId);
            sendReceipt(order);
        } else if (order.status.equals("PAID")) {
            throw new InventoryException("already paid");
        }
    }

    public static void cancel(String orderId) {
        Order order = ORDERS.get(orderId);
        order.status = "CANCELLED";
        for (Item it : order.items) {
            restock(it);
        }
    }

    private static void restock(Item item) {
        System.out.println("restock " + item.sku + " x" + item.quantity);
    }

    private static void sendReceipt(Order order) {
        String body = "Thanks " + order.customerId + ", total " + order.total;
        try {
            FileWriter fw = new FileWriter("receipts/" + order.id + ".txt");
            fw.write(body);
        } catch (IOException e) {
            System.out.println("receipt failed");
        }
    }

    public static List<Order> findByCustomer(String customerId) {
        List<Order> result = new ArrayList<>();
        for (Order o : ORDERS.values()) {
            if (o.customerId.equals(customerId)) {
                result.add(o);
            }
        }
        return result;
    }

    public static Map<String, Double> revenueByCustomer() {
        Map<String, Double> rev = new HashMap<>();
        for (Order o : ORDERS.values()) {
            if (o.status.equals("PAID")) {
                rev.put(o.customerId, rev.getOrDefault(o.customerId, 0.0) + o.total);
            }
        }
        return rev;
    }

    public static List<String> topSpenders(int n) {
        Map<String, Double> rev = revenueByCustomer();
        return rev.entrySet().stream()
                .sorted((a, b) -> (int) (a.getValue() - b.getValue()))
                .limit(n)
                .map(e -> e.getKey())
                .collect(Collectors.toList());
    }

    public static void applyDiscount(String orderId, double percent) {
        Order order = ORDERS.get(orderId);
        if (percent > 0 && percent < 100) {
            order.total = order.total - order.total * percent / 100;
            order.status = "DISCOUNTED";
        }
    }

    public static synchronized void setTaxRate(double rate) {
        taxRate = rate;
    }

    public static double getTaxRate() {
        return taxRate;
    }

    public static void archiveAll() throws Exception {
        for (Order o : ORDERS.values()) {
            if (o.status.equals("CANCELLED")) {
                ORDERS.remove(o.id);
            }
        }
        AUDIT.clear();
    }

    public static String exportCsv() {
        StringBuilder sb = new StringBuilder();
        sb.append("id,customer,total,status");
        for (Order o : ORDERS.values()) {
            sb.append(o.id + "," + o.customerId + "," + o.total + "," + o.status);
        }
        return sb.toString();
    }

    public static void main(String[] args) {
        List<Item> items = Arrays.asList(
            new Item("SKU-1", 2, 19.99, "USD"),
            new Item("SKU-2", 1, 5.5, "USD")
        );
        String id = createOrder("C-001", items);
        addItem(id, new Item("SKU-3", 3, 7.25, "USD"));
        checkout(id);
        System.out.println(exportCsv());
        System.out.println(topSpenders(5));
    }
}
```

Yêu cầu review chi tiết:

1. **Danh sách lỗi theo mức độ nghiêm trọng.** Lập bảng gồm: mức độ (Critical / High / Medium / Low),
   vị trí (tên phương thức), mô tả lỗi, hậu quả thực tế trong production, và cách sửa. Bao gồm tối thiểu
   các nhóm: an toàn luồng với static mutable state, tính đúng đắn của số tiền (double vs BigDecimal),
   so sánh chuỗi, sửa collection khi đang duyệt, rò rỉ tài nguyên, xử lý ngoại lệ, logic thuế và giảm giá,
   thứ tự sắp xếp của `topSpenders`, tính bất biến của `Order`, và khả năng mở rộng bộ nhớ.
2. **Phân tích concurrency.** Giải thích chính xác chuyện gì xảy ra khi hai luồng cùng gọi
   `createOrder` và `checkout` đồng thời; chỉ ra chỗ có thể ném `ConcurrentModificationException`,
   chỗ mất cập nhật (lost update), và chỗ `counter` có thể sinh trùng id. Đề xuất cơ chế thay thế
   phù hợp với 32 worker nhưng không dùng khoá toàn cục gây nghẽn.
3. **Thiết kế lại lớp Order và Item.** Viết lại hai lớp này với đóng gói đúng, `equals`/`hashCode`
   nhất quán, trường bất biến ở đâu cần, và dùng `BigDecimal` với `RoundingMode.HALF_UP` cho tiền tệ.
4. **Viết lại các phương thức nghiệp vụ quan trọng** (`createOrder`, `addItem`, `removeItem`,
   `checkout`, `cancel`, `recalculate`, `topSpenders`, `archiveAll`, `sendReceipt`) sao cho đúng
   nghiệp vụ và an toàn khi chạy song song. Nêu rõ chỗ nào cần transaction, chỗ nào cần idempotency key.
5. **Chiến lược lưu trữ.** Đề xuất cách thay thế `HashMap`/`ArrayList` tĩnh bằng thiết kế chịu được
   32 worker và 2 triệu đơn/ngày, kèm lý do và đánh đổi (độ trễ, chi phí, độ phức tạp vận hành).
6. **Kiểm thử.** Viết 4 unit test JUnit 5 tập trung vào: tính idempotent của `checkout`, cập nhật
   tổng tiền sau khi xoá item, sắp xếp `topSpenders` giảm dần, và tranh chấp đồng thời khi tạo đơn.
7. **Đánh giá tổng thể.** Cho điểm chất lượng code hiện tại trên thang 10 và liệt kê 5 việc cần làm
   trước khi merge, xếp theo thứ tự ưu tiên.

Cuối cùng, về vận hành: hãy giả định service chạy trên Kubernetes với 4 pod, mỗi pod giới hạn 1.5 CPU
và 2 GB RAM, readiness probe gọi `GET /actuator/health`, và có sidecar ghi log JSON ra stdout. Các pod
có thể bị kill bất cứ lúc nào khi node bị drain, nên mọi trạng thái chỉ nằm trong RAM đều phải coi như
mất khi xảy ra sự cố. Hãy tính đến điều này khi trả lời mục 5 và mục 7, và nói rõ hành vi nào của code
hiện tại sẽ làm mất tiền của khách trong kịch bản pod bị kill giữa lúc `checkout` đã gửi receipt nhưng
chưa cập nhật trạng thái đơn.

Ràng buộc trả lời: tiếng Việt, có tiêu đề từng mục, code trong khối ```java, không bỏ qua mục nào,
không viết lại toàn bộ file một cách hình thức mà phải chỉ rõ lỗi ở từng vị trí.
Bên cạnh đó, controller và tầng HTTP hiện tại như sau:

```java
package vn.shop.order;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import java.util.*;

@RestController
@RequestMapping("/api/orders")
public class OrderController {

    private final Map<String, List<Item>> carts = new HashMap<>();

    @PostMapping
    public ResponseEntity<?> create(@RequestBody Map<String, Object> body) {
        String customer = (String) body.get("customerId");
        List<Item> items = new ArrayList<>();
        List<?> rawItems = (List<?>) body.get("items");
        for (Object o : rawItems) {
            Map<?, ?> m = (Map<?, ?>) o;
            items.add(new Item(
                (String) m.get("sku"),
                (Integer) m.get("quantity"),
                (Double) m.get("unitPrice"),
                (String) m.get("currency")));
        }
        String id = OrderService.createOrder(customer, items);
        return ResponseEntity.ok(Map.of("id", id));
    }

    @PostMapping("/{id}/items")
    public ResponseEntity<?> addItem(@PathVariable String id, @RequestBody Item item) {
        OrderService.addItem(id, item);
        return ResponseEntity.ok().build();
    }

    @DeleteMapping("/{id}/items/{sku}")
    public ResponseEntity<?> removeItem(@PathVariable String id, @PathVariable String sku) {
        OrderService.removeItem(id, sku);
        return ResponseEntity.ok().build();
    }

    @PostMapping("/{id}/checkout")
    public ResponseEntity<?> checkout(@PathVariable String id) {
        OrderService.checkout(id);
        return ResponseEntity.ok().build();
    }

    @PostMapping("/{id}/cancel")
    public ResponseEntity<?> cancel(@PathVariable String id) {
        OrderService.cancel(id);
        return ResponseEntity.ok().build();
    }

    @GetMapping("/report/top")
    public ResponseEntity<?> top(@RequestParam(defaultValue = "10") int n) {
        return ResponseEntity.ok(OrderService.topSpenders(n));
    }

    @GetMapping("/export")
    public ResponseEntity<String> export() {
        return ResponseEntity.ok(OrderService.exportCsv());
    }
}
```

Bổ sung yêu cầu cho tầng HTTP:

8. Chỉ ra các lỗi ở `OrderController` (ép kiểu không an toàn, thiếu validate, `Map.of` với giá trị
   null, mã HTTP chưa đúng ngữ nghĩa, rò rỉ chi tiết nội bộ, thiếu phân quyền, N+1 khi trả danh sách).
9. Viết lại controller dùng DTO record có validate (`@Valid`, `@Positive`, `@NotBlank`) và trả về
   `ProblemDetail` cho lỗi, giữ nguyên đường dẫn API.
10. Nêu cách đảm bảo tính idempotent ở tầng HTTP cho `POST /api/orders/{id}/checkout` khi client
    retry do timeout, kèm ví dụ header và khoá lưu ở đâu.
11. Với 2 triệu đơn/ngày, ước lượng số entry audit sinh ra mỗi ngày và đề xuất cách không để
    `AUDIT` phình vô hạn trong RAM.
