## 1. Liệt kê tất cả lỗi

### Lỗi biên dịch

**Dòng 6 — `std::int32_t total;` không được khởi tạo**

Biến `total` được khai báo nhưng không gán giá trị ban đầu. Nếu vòng lặp không bao giờ vào nhánh `if` (ví dụ: vector toàn số lẻ), hàm trả về giá trị uninitialized — UB. GCC với `-Wall -Wextra` sẽ cảnh báo `-Wmaybe-uninitialized`.

### Lỗi logic

**Dòng 7 — Điều kiện vòng lặp `i <= samples.size()` gây out-of-bounds**

Vòng lặp chạy từ `i = 0` đến `i = samples.size()` (bao gồm). Khi `i == samples.size()`, truy cập `samples[i]` vượt quá chỉ số hợp lệ (hợp lệ là `0` đến `size() - 1`). Đây là lỗi off-by-one kinh điển.

### Hành vi không xác định (Undefined Behavior)

**Dòng 7 — Out-of-bounds access**

Như đã nêu ở trên, `samples[samples.size()]` là UB. Với `-fsanitize=address`, chương trình sẽ crash ngay khi chạy.

**Dòng 6 — Đọc giá trị uninitialized**

Sử dụng biến `total` chưa khởi tạo trong phép `+=` là UB theo chuẩn C++. `-fsanitize=undefined` (cụ thể `-Wmaybe-uninitialized` hoặc MSan) có thể phát hiện.

### Vấn đề hiệu năng

**Dòng 7 — `samples.size()` gọi lại mỗi lần lặp**

Mặc dù `std::vector::size()` là O(1), nhưng trong vòng lặp `for` thông thường, compiler không nhất thiết cache giá trị này. Dùng range-based for hoặc cache vào biến cục bộ sẽ tốt hơn. (Lưu ý: với `-O2`, GCC thường tối ưu được, nhưng đây là practice không tốt.)

---

## 2. Hàm đã sửa

```cpp
#include <vector>
#include <cstdint>

std::int32_t sum_even(const std::vector<std::int32_t>& samples) {
    std::int32_t total = 0;
    for (const std::int32_t& sample : samples) {
        if (sample % 2 == 0) {
            total += sample;
        }
    }
   