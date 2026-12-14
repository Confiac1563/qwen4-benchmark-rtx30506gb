```json
{
  "invoice_id": "A-7741",
  "customer": "Nguyen Van Minh",
  "date": "2026-11-09",
  "currency": "USD",
  "items": [
    {
      "sku": "SKU-11",
      "qty": 3,
      "unit_price": 12.50,
      "line_total": 37.50
    },
    {
      "sku": "SKU-42",
      "qty": 1,
      "unit_price": 99.99,
      "line_total": 99.99
    },
    {
      "sku": "SKU-08",
      "qty": 5,
      "unit_price": 4.20,
      "line_total": 21.00
    }
  ],
  "subtotal": 158.49,
  "tax": 12.68,
  "total": 171.17,
  "status": "PAID",
  "ref": "9F2C-88AB"
}
```

### Kiểm tra phép tính

Tổng tiền trong ảnh **không khớp** với phép tính của các dòng hàng. Cụ thể:

- Tổng các dòng hàng: 37.50 + 99.99 + 21.00 = **158.49** (khớp với Subtotal)
- Thuế 8%: 158.49 × 0.08 = **12.6792** → làm tròn là **12.68** (khớp với Tax)
- Tổng đúng phải là: 158.49 + 12.68 = **171.17**

Tuy nhiên, nếu tính chính xác không làm tròn thuế: 158.49 + 12.6792 = **171.1692** → làm tròn là **171.17**. Vậy thực ra **khớp**. Nhưng nếu làm tròn từng bước thì cũng ra 171.17. Kết luận: **không có sự lệch** giữa các con số hiển thị.

*(Nếu bạn cần kiểm tra lại với làm tròn khác, cho tôi biết quy tắc làm tròn cụ thể.)*

### Dòng code trong ảnh

```
def f(x): return x*2  # note: bug
```