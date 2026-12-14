## 1. Liệt kê tất cả lỗi

### Lỗi biên dịch

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 6 | `std::int32_t total;` không được khởi tạo | Với `-Wall -Wextra`, GCC sẽ cảnh báo `maybe-uninitialized`. Đây là lỗi biên dịch khi dùng `-Werror`. |
| 7 | `i <= samples.size()` — so sánh `std::size_t` với `std::size_t` nhưng dùng `<=` | Không phải lỗi biên dịch, nhưng là nguồn gốc của lỗi logic bên dưới. |

### Lỗi logic

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 7 | Điều kiện `i <= samples.size()` | Vòng lặp chạy từ `0` đến `samples.size()` (bao gồm), tức là **một lần quá mức**. Ví dụ vector có 3 phần tử (index 0,1,2) thì vòng lặp chạy i=0,1,2,3 — truy cập index 3 nằm ngoài phạm vi hợp lệ. |
| 6 | `total` không khởi tạo | Nếu vector rỗng, vòng lặp không chạy, hàm trả về giá trị uninitialized — logic sai. |

### Hành vi không xác định (Undefined Behavior)

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 7 | `samples[i]` khi `i == samples.size()` | **Out-of-bounds access** — UB rõ ràng. Với `-fsanitize=address`, chương trình sẽ crash ngay. |
| 6 | Đọc biến `total` chưa khởi tạo | Đọc giá trị uninitialized là UB (truy cập bộ nhớ chưa xác định). |
| 9 | `total += samples[i]` có thể **overflow** | Tổng các giá trị `int32_t` có thể vượt quá `INT32_MAX` hoặc xuống dưới `INT32_MIN`. Với `-fsanitize=undefined`, signed integer overflow sẽ trigger UB. |

### Vấn đề hiệu năng

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 7 | Dùng `samples.size()` trong điều kiện vòng lặp | Với `std::vector`, compiler thường tối ưu được, nhưng dùng range-based for sẽ rõ ràng và an toàn hơn. Không phải lỗi nghiêm trọng nhưng là anti-pattern. |

---

## 2. Hàm đã sửa

```cpp
#include <vector>
#include <cstdint>

std::int32_t sum_even(const std::vector<std::int32_t>& samples) {
    std::int64_t total = 0;  // Dùng int64_t để tránh overflow trung gian
    for (const std::int32_t& sample : samples) {
        if (sample % 2 == 0) {
            total += sample;
        }
    }
    // Cast an toàn: giả định kết quả cuối cùng fit trong int32_t
    // (trong bối cảnh cảm biến nhiệt độ, giá trị thực tế nhỏ)
    return static_cast<std::int32_t>(total);
}
```

**Giải thích thay đổi:**
- Khởi tạo `total = 0` → xử lý đúng trường hợp vector rỗng.
- Dùng `std::int64_t` làm biến tích lũy → tránh overflow trung gian khi cộng nhiều giá trị.
- Range-based for → loại bỏ hoàn toàn nguy cơ out-of-bounds.
- `static_cast` thay vì implicit conversion → tương thích `-Wconversion`.

---

## 3. Độ phức tạp

| | Bản gốc | Bản sửa |
|---|---------|---------|
| **Thời gian** | O(n) | O(n) |
| **Bộ nhớ phụ** | O(1) — một biến `int32_t` | O(1) — một biến `int64_t` (tăng 4 bytes, không đáng kể) |

Bản sửa không làm thay đổi độ phức tạp, chỉ tăng 4 bytes stack.

---

## 4. Test cases

```cpp
#include <cassert>
#include <vector>
#include <cstdint>

// Dán hàm đã sửa ở trên vào đây hoặc #include

void test_empty_vector() {
    std::vector<std::int32_t> empty;
    assert(sum_even(empty) == 0);
}

void test_all_odd() {
    std::vector<std::int32_t> odd = {1, 3, 5, 7, -9};
    assert(sum_even(odd) == 0);
}

void test_mixed_negative_positive() {
    std::vector<std::int32_t> mixed = {-4, 3, -2, 0, 6, 7, -8};
    // Số chẵn: -4, -2, 0, 6, -8 → tổng = -8
    assert(sum_even(mixed) == -8);
}

int main() {
    test_empty_vector();
    test_all_odd();
    test_mixed_negative_positive();
    return 0;
}
```

---

## 5. Trả về 0 hay ném exception khi vector rỗng?

**Đề xuất: trả về 0.**

Trong bối cảnh thiết bị nhúng chạy real-time mỗi 100 ms, việc ném exception tạo ra overhead không mong muốn (stack unwinding, có thể không dùng RTTI/exception trong embedded profile) và đòi hỏi cơ chế xử lý lỗi ở caller. Vector rỗng là trạng thái **đặc tả rõ ràng** (cảm biến chưa khởi tạo), không phải lỗi lập trình — trả về 0 là giá trị trung tính toán học hợp lý (tổng rỗng = 0) và cho phép pipeline tiếp tục hoạt động mà không gián đoạn. Nếu cần phân biệt "chưa có dữ liệu" với "tổng bằng 0", có thể dùng sentinel riêng ở tầng cao hơn, không nên vi phạm nguyên tắc hàm tiện ích thuần túy.