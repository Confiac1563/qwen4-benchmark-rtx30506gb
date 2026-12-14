1. **Job "daily-settlement"** là nguyên nhân gốc. Biểu thức cron sai là `"*/5 * * * *"` (chạy mỗi 5 phút, 288 lần/ngày), đúng ra phải là `"0 2 * * *"` (chạy một lần lúc 02:00 mỗi ngày).

2. Vì nút thắt nằm ở **connection pool tới PostgreSQL**, không phải ở số pod. Mỗi pod mở tối đa 5 kết nối, 12 pod đã dùng 60 kết nối; PostgreSQL chỉ cho phép 100 và đã có 38 kết nối cho job báo cáo. Tăng lên 40 pod chỉ làm tăng số kết nối cạnh tranh tranh giành cùng một pool giới hạn 100, khiến tình hình xấu hơn.

3. **37 giao dịch** bị trừ tiền nhưng không giữ được ghế. Đã **hoàn tiền toàn bộ ngày 30/11**.

4. **Tách connection pool theo dịch vụ** chưa hoàn thành, dự kiến **quý 1/2027**.

5. **Bật review bắt buộc cho mọi thay đổi ConfigMap production.** Nguyên nhân gốc trực tiếp là lỗi cron do thực tập sinh đẩy trực tiếp không qua review; nếu thay đổi đó bị chặn, sự cố sẽ không xảy ra. Đây là biện pháp phòng ngừa tại nguồn, hiệu quả hơn các biện pháp xử lý triệu chứng (giới hạn kết nối, alert, tách cụm) vốn chỉ giảm thiểu tác động khi sự cố đã xảy ra.