## 1. Liệt kê tất cả lỗi

### Lỗi biên dịch

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 6 | `std::int32_t total;` — biến không được khởi tạo | Với `-Wall -Wextra`, GCC sẽ cảnh báo `-Wmaybe-uninitialized`. Không phải lỗi cứng, nhưng là bug thực tế vì `total += ...` đọc giá trị rác. |
| 7 | `i <= samples.size()` — so sánh `std::size_t` với `std::vector::size_type` | Về mặt kiểu thì cùng loại nên không lỗi biên dịch, nhưng đây là nguồn gốc của lỗi logic bên dưới. |

### Lỗi logic

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 7 | Điều kiện vòng lặp `i <= samples.size()` | Dùng `<=` thay vì `<`. Khi `i == samples.size()`, truy cập `samples[i]` là **out-of-bounds**. Vòng lặp chạy thừa 1 lần. |
| 7 | Vòng lặp không xử lý trường hợp vector rỗng | Khi `samples` rỗng, `size() == 0`, vòng lặp vẫn vào với `i = 0` và truy cập `samples[0]` — out-of-bounds ngay lần đầu. |

### Hành vi không xác định (Undefined Behavior)

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 7 | `samples[i]` khi `i == samples.size()` | Truy cập ngoài biên vector → UB. Sanitizer (`-fsanitize=address`) sẽ bắt được và crash. |
| 6 | Đọc giá trị chưa khởi tạo của `total` rồi cộng dồn | UB theo chuẩn C++ (sử dụng giá trị không xác định). UBSan có thể phát hiện. |

### Vấn đề hiệu năng

| Dòng | Lỗi | Giải thích |
|------|-----|------------|
| 7 | Dùng index thay vì iterator/range-based for | Với `-O2`, GCC thường tối hóa được, nhưng range-based for rõ ràng hơn và tránh khả năng lỗi off-by-one. Không phải lỗi nghiêm trọng nhưng là anti-pattern. |

---

## 2. Hàm đã sửa

```cpp
#include <vector>
#include <cstdint>

std::int32_t sum_even(const std::vector<std::int32_t>& samples) {
    std::int32_t total = 0;
    for (const std::int32_t sample : samples) {
        if (sample % 2 == 0) {
            total += sample;
        }
    }
    return total;
}
```

**Thay đổi:**
- Khởi tạo `total = 0` → loại bỏ UB đọc giá trị rác.
- Range-based for → loại bỏ lỗi out-of-bounds, xử lý tự nhiên vector rỗng (vòng lặp không chạy).
- Giữ nguyên chữ ký hàm, không thêm thư viện ngoài.

---

## 3. Độ phức tạp

| | Bản gốc | Bản sửa |
|---|---------|---------|
| **Thời gian** | O(n) — duyệt n+1 phần tử (1 lần thừa) | O(n) — duyệt đúng n phần tử |
| **Bộ nhớ phụ** | O(1) | O(1) |

Bản sửa thực chất nhanh hơn một chút vì không truy cập phần tử thừa ngoài biên.

---

## 4. Test case

```cpp
#include <cassert>
#include <vector>
#include <cstdint>

// Dán hàm sum_even ở trên vào đây

int main() {
    // Test 1: Vector rỗng
    {
        std::vector<std::int32_t> empty;
        assert(sum_even(empty) == 0);
    }

    // Test 2: Vector toàn số lẻ
    {
        std::vector<std::int32_t> odd = {1, 3, 5, 7, -9};
        assert(sum_even(odd) == 0);
    }

    // Test 3: Vector có cả số âm lẫn số dương
    {
        std::vector<std::int32_t> mixed = {-4, 3, 6, -2, 7, 0, -8};
        // Số chẵn: -4, 6, -2, 0, -8 → tổng = -8
        assert(sum_even(mixed) == -8);
    }

    return 0;
}
```

---

## 5. Trả về 0 hay ném exception khi vector rỗng?

**Đề xuất: trả