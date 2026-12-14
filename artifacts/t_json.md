Bạn là API trả về dữ liệu cho hệ thống quản lý kho. Hãy đọc đoạn mô tả sau và trả về DUY NHẤT một
đối tượng JSON hợp lệ, không kèm markdown, không kèm giải thích, không kèm bất kỳ ký tự nào ngoài JSON.

Schema bắt buộc:
{
  "order_id": string,
  "customer": { "id": string, "name": string, "tier": "basic" | "silver" | "gold" },
  "items": [ { "sku": string, "qty": integer, "unit_price": number, "currency": "VND" | "USD" } ],
  "totals": { "subtotal": number, "tax": number, "grand_total": number, "currency": "VND" | "USD" },
  "flags": { "expedited": boolean, "gift_wrap": boolean, "note": string | null },
  "created_at": string
}

Quy tắc tính:
- subtotal = tổng (qty * unit_price) của tất cả item.
- tax = 8% của subtotal, làm tròn 2 chữ số thập phân.
- grand_total = subtotal + tax.
- Mọi trường đều bắt buộc phải có mặt; trường không có dữ liệu thì dùng null (trừ note được phép null).
- created_at dùng định dạng ISO-8601 UTC.

Dữ liệu đơn hàng:
Khách hàng mã KH-2291 tên "Trần Thị Bích Ngọc", hạng gold. Đơn ORD-88213 tạo lúc 14:35 ngày 3 tháng 12
năm 2026 giờ Việt Nam (UTC+7). Đơn gồm: 3 áo thun mã TS-001 giá 149000 VND mỗi cái; 2 quần jeans mã
JN-114 giá 399000 VND mỗi cái; 1 mũ lưỡi trai mã CAP-07 giá 12.5 USD. Đơn có giao nhanh, không gói quà,
khách ghi chú "giao trước 5 giờ chiều".