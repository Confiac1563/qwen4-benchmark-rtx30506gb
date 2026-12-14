<!-- bench-run f10a2b3c -->
Bạn là một kỹ sư phần mềm C++ có kinh nghiệm review code production.

Dưới đây là một hàm tiện ích trong dự án xử lý dữ liệu cảm biến:

```cpp
#include <vector>
#include <cstdint>

std::int32_t sum_even(const std::vector<std::int32_t>& samples) {
    std::int32_t total;
    for (std::size_t i = 0; i <= samples.size(); ++i) {
        if (samples[i] % 2 == 0) {
            total += samples[i];
        }
    }
    return total;
}
```

Bối cảnh sử dụng: hàm được gọi mỗi 100 ms trên buffer khoảng 4096 mẫu, chạy trên thiết bị nhúng
64-bit, biên dịch bằng GCC 13 với cờ `-O2 -Wall -Wextra -Wconversion`, bật sanitizer trong CI
(`-fsanitize=address,undefined`). Dữ liệu đầu vào đến từ cảm biến nhiệt độ nên có thể chứa giá trị âm
và có thể rỗng khi cảm biến chưa khởi tạo xong.

Yêu cầu cụ thể:

1. Liệt kê TẤT CẢ lỗi của đoạn code trên, phân loại rõ: lỗi biên dịch (nếu có), lỗi logic,
   hành vi không xác định (undefined behavior), và vấn đề về hiệu năng. Với mỗi lỗi, chỉ rõ dòng
   gây lỗi và giải thích tại sao nó sai.
2. Viết lại hàm cho đúng, giữ nguyên chữ ký hàm, sử dụng range-based for và kiểu dữ liệu phù hợp.
   Không dùng thư viện ngoài std.
3. Nêu độ phức tạp thời gian và bộ nhớ phụ của phiên bản đã sửa, so sánh ngắn gọn với bản gốc.
4. Viết 3 test case quan trọng bằng assert (hoặc khung test đơn giản): vector rỗng, vector toàn số lẻ,
   và vector có cả số âm lẫn số dương. Test phải biên dịch được độc lập với phần code ở trên.
5. Nếu phải chọn giữa việc trả về 0 khi vector rỗng và việc ném exception, hãy đề xuất một lựa chọn
   và giải thích trong 2-3 câu, dựa trên bối cảnh thiết bị nhúng nói trên.

Định dạng trả lời: chỉ dùng tiếng Việt, chia thành các mục 1-5 rõ ràng, code đặt trong khối ```cpp.
Không lan man, không nhắc lại đề bài.