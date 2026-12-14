Dưới đây là một báo cáo sự cố nội bộ:

---
BÁO CÁO SỰ CỐ NGÀY 28/11/2026 — HỆ THỐNG ĐẶT VÉ "VE24"

Phiên bản tài liệu: 3.2 | Người lập: nhóm SRE | Trạng thái: đã đóng

1. BỐI CẢNH

Hệ thống VE24 gồm 3 dịch vụ: gateway (Go), seatmap (Node.js) và payment (Python). Mỗi dịch vụ chạy
trên cụm Kubernetes riêng, đặt tại hai region: ap-southeast-1 (chính) và ap-northeast-1 (dự phòng).
Region dự phòng chỉ được bật thủ công bởi trưởng ca on-call.

2. DÒNG THỜI GIAN

- 19:02 — Sự kiện âm nhạc tại Hà Nội mở bán, lưu lượng tăng từ 400 lên 41.000 request/giây trong 90 giây.
- 19:03 — gateway bắt đầu trả 503. Tỷ lệ lỗi đo được: 63%.
- 19:05 — seatmap báo CPU 100% trên 12/12 pod, p99 latency 14.8 giây.
- 19:07 — payment vẫn khoẻ, nhưng số giao dịch thành công giảm còn 120/phút (bình thường 2.400/phút).
- 19:09 — kỹ sư trực ca tăng replica seatmap từ 12 lên 40. Không có cải thiện, vì nút thắt nằm ở
  connection pool tới PostgreSQL: mỗi pod mở tối đa 5 kết nối, tổng 60 kết nối, trong khi PostgreSQL
  chỉ cho phép 100 kết nối và đã dùng 38 kết nối cho các job báo cáo.
- 19:14 — phát hiện 38 kết nối báo cáo thuộc job "daily-settlement" chạy sai lịch do lỗi cron
  (chạy mỗi 5 phút thay vì mỗi ngày một lần lúc 02:00). Job này chiếm 62% thời gian CPU của database.
- 19:18 — tắt job daily-settlement. Tỷ lệ lỗi gateway giảm còn 11% sau 40 giây.
- 19:21 — bật region dự phòng ap-northeast-1. Lưu lượng được chia 70/30.
- 19:26 — tỷ lệ lỗi về 0.3%. Sự cố kết thúc. Tổng thời gian ảnh hưởng: 24 phút.
- 19:40 — rollback cấu hình replica về 12 pod.

3. THIỆT HẠI

- Số vé bán được trong sự cố: 8.940 vé (kế hoạch 25.000).
- Số giao dịch bị trừ tiền nhưng không giữ được ghế: 37 giao dịch. Đã hoàn tiền toàn bộ ngày 30/11.
- Ước tính doanh thu mất: 4,1 tỷ VND.
- Không mất dữ liệu. Bản sao lưu gần nhất lúc 02:00 cùng ngày, đã kiểm tra toàn vẹn.

4. NGUYÊN NHÂN GỐC

Lỗi cấu hình cron của job daily-settlement (biểu thức "*/5 * * * *" thay vì "0 2 * * *") khiến job
chạy 288 lần/ngày. Job này mở 38 kết nối thường trực và giữ transaction dài, làm cạn connection pool
của seatmap. Khi seatmap không lấy được kết nối, nó giữ request trong hàng đợi, khiến gateway timeout
và trả 503. Việc tăng replica chỉ làm tăng số kết nối cạnh tranh, khiến tình hình xấu hơn.

Yếu tố thứ hai: quy trình thay đổi cấu hình cron không có review bắt buộc. Thay đổi được đẩy trực tiếp
lúc 17:55 ngày 27/11 bởi một thực tập sinh có quyền ghi vào ConfigMap production.

5. VIỆC ĐÃ LÀM SAU SỰ CỐ

- Thêm giới hạn kết nối riêng cho job báo cáo (tối đa 10), hoàn thành 02/12.
- Bật review bắt buộc cho mọi thay đổi ConfigMap production, hoàn thành 01/12.
- Thêm alert khi số kết nối PostgreSQL vượt 70, hoàn thành 02/12.
- Di chuyển job daily-settlement sang cụm riêng, dự kiến 15/12.
- Chưa làm: tách connection pool theo dịch vụ (dự kiến quý 1/2027).

6. BÀI HỌC

- Tăng replica không phải lúc nào cũng là cách xử lý đúng; cần xác định nút thắt trước.
- Cần biết chính xác job nào đang chiếm tài nguyên database trong giờ cao điểm.
- Region dự phòng hoạt động tốt nhưng mất 3 phút để bật, nên cần tự động hoá.
- Cảnh báo về số kết nối database quan trọng hơn cảnh báo CPU.
---

Dựa HOÀN TOÀN vào báo cáo trên, trả lời:

1. Job nào là nguyên nhân gốc, biểu thức cron sai là gì, và đúng ra phải là gì?
2. Tại sao việc tăng replica từ 12 lên 40 pod lại không cải thiện tình hình? Nêu con số cụ thể.
3. Có bao nhiêu giao dịch bị trừ tiền nhưng không giữ được ghế, và đã xử lý thế nào, khi nào?
4. Việc nào trong mục 5 CHƯA hoàn thành, và dự kiến khi nào?
5. Nếu chỉ được chọn một thay đổi để ngăn sự cố lặp lại, bạn chọn gì và vì sao? (trả lời dựa trên
   dữ kiện trong báo cáo, không thêm giả định ngoài báo cáo)

Trả lời ngắn gọn, mỗi câu tối đa 3 dòng, không suy diễn ngoài văn bản.