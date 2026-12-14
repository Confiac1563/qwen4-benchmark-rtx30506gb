# 📊 Benchmark & Review — Qwen4-35B-A3B (Ora 3.5bpw) trên Acer Nitro ANV15-41

> **Ghi chú:** Số liệu dưới đây đo thật trên máy, ngày 2026-12-14. Ba mức prompt (Ngắn / Trung / Dài) là
> prompt code thật, độ dài token đếm bằng chính tokenizer của model qua `usage.prompt_tokens`.
> Các dòng 8K / 16K trong bảng tốc độ là `rustingstrata bench` (prose tổng hợp) — xem ghi chú A/B
> ngay dưới bảng vì hai phương pháp cho tốc độ rất khác nhau.

---

## 1. Tóm Tắt Nhanh & Khuyến Nghị (TL;DR)

- **Tên Model & Phiên bản test:** `Qwen4-35B-A3B (Ora 3.5bpw, 2 shard — 25.15 GB)` trên
  `RustingStrata 1.8.2`, ctx 32K, KV q4, MTP 2 draft
- **Điểm đánh giá tổng thể:** `7.5/10`
- **Tóm tắt 1 câu:** Chất lượng review/debug code vượt xa mức mong đợi của một máy 6 GB VRAM (bắt đúng
  `cur.sku == sku`, comparator `(int)(a-b)` sai chiều + overflow, `ConcurrentModificationException`,
  rò rỉ `FileWriter`, sai số `double` cho tiền tệ) nhưng model **cực kỳ dài dòng** — một câu trả lời
  code thường 1.300–7.000 token, prefill thật chỉ 144–238 tok/s (chậm hơn bench tổng hợp ~3 lần), và
  bài suy luận logic dễ kẹt vòng lặp thay vì chốt "vô nghiệm".
- **Phân loại đối tượng người dùng:**
  - **Ai NÊN tải:** Dev laptop 6 GB VRAM + 16 GB RAM cần review/debug code C++/Java/Python, trích xuất
    thông tin từ tài liệu < 8K token, OCR hoá đơn/ảnh chụp màn hình, viết tiếng Việt.
  - **Ai NÊN bỏ qua:** Người cần agent loop nhiều bước / structured reasoning (dễ lặp), cần chạy song
    song 2 model (đã ngốn 5.6/6.1 GB VRAM), cần prefill nhanh cho prompt 16K+ (26 giây/lần),
    hoặc cần câu trả lời gọn để nhét vào pipeline tự động.
- **Cấu hình phần cứng tối thiểu đề xuất:**
  - **Chạy mượt hoàn toàn trên GPU:** Không khả thi trên GPU 6 GB — bản 3.5bpw cần ~25 GB weight.
    Cần GPU ≥ 24 GB VRAM mới giữ được phần lớn expert trong VRAM.
  - **Chạy kết hợp GPU + RAM (Offload):** `6 GB VRAM + 16 GB RAM` là **đủ** (đo được: VRAM đỉnh
    5.64/6.14 GB, RAM hệ thống đỉnh 12.45/16 GB, process ~9.4 GB).

---

## 2. Môi Trường Test & Thiết Lập Kỹ Thuật

### A. Cấu Hình Phần Cứng & Hệ Thống
- **Ngày thực hiện:** `2026-12-14`
- **Hệ điều hành (OS):** Windows 11 Pro, build `10.0.28000`
- **CPU:** AMD Ryzen 5 6600H (6 core / 12 thread, 3.3 GHz)
- **RAM Hệ thống:** 16 GB (16.053.040 KB khả dụng) — Trống trước khi chạy: `10.4 GB`
- **GPU & VRAM:** NVIDIA RTX 3050 Laptop 6 GB GDDR6 (6.144 MiB, sm_86), TGP đo được 12–55 W
- **NPU (nếu có):** Không dùng (iGPU Radeon 660M để trống)
- **Chế độ nguồn & Nhiệt độ phòng:** Cắm sạc (pin 79%, AC), power scheme `ULTRA`; nhiệt độ phòng
  không đo (phòng thường, ~25 °C)
- **Driver & Compute Backend:** NVIDIA Driver `621.40` | CUDA `13.5` | backend `cuda` (sm_86)

### B. Chi Tiết Tệp Nén & Tham Số Inference
- **Kiến trúc Model:** MoE (Tổng tham số: `35 B` | Kích hoạt: `~3 B`/token)
- **Nguồn cung cấp & Định dạng:** GGUF nội bộ, 2 shard
  (`Qwen4-35B-A3B-Ora-3.5bpw-00001-of-00002.gguf` + `...-00002-of-00002.gguf`)
- **Mức Quantization & Dung lượng:** `Ora 3.5bpw (mixed)` — `14.42 + 10.73 = 25.15 GB`
  (≈ 5.7 bit/tham số nếu tính trên 35B ⇒ phần expert nén 3.5bpw, phần attention/embed giữ bit cao hơn)
  | **Imatrix:** Không xác nhận được (engine không báo; bản "Ora" là mixed-precision, không rõ có imatrix hay không)
- **File Multimodal (`mmproj`):** `mmproj-Q8_0.gguf` (`Q8_0`, 0.57 GB) — đã test Vision
- **Engine & Phiên bản:** `RustingStrata 1.8.2` (bản `1.8.4` đã phát hành, chưa update)
- **Cấu hình Offload & Bộ nhớ:**
  - Expert trên GPU: `2139 / 10496` expert (`2442 MB`); weight + state `2645 MB`
  - CPU Threads (`-t`): `5` | Prefill chunk: `1024` | vram-margin: `0`
  - KV cache: `q4` — `180 MB @ 32K` (prefill buffer `346 MB`)
  - Speculative Decoding: `MTP 2 draft` (native MTP head, không dùng DFlash2)
  - Load: 12.5 s (page cache ấm) + warm-up 512 token / 5.4 s | `--auto-unload 1800`
  - **Chưa calibrate** ("not calibrated on this machine, the defaults are used")
- **Tham số Sampling cố định:** `temp = 0.0` | `top_p = 1.0` | `min_p = 0` | `repeat_penalty = 1.0`
  | `seed = 42` | `reasoning_effort = none` (thinking budget 16384)

---

## 3. Hiệu Năng Tốc Độ & Tài Nguyên

### A. Tốc Độ Theo Từng Mức Ngữ Cảnh (Context Scaling)

| Mức Context Test | Prompt Tokens | Generated Tokens | Prompt Processing (PP - `tok/s`) | Token Generation (TG - `tok/s`) | TTFT (Giây) | VRAM Dùng (GB) | RAM Dùng (GB) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Ngắn — chat thật (B)** | `562` | `1.308` | `143,7` | `29,5` | `3,9` | `5,62` | `12,15` |
| **Trung — chat thật (B)** | `1.650` | `5.000` (cắt) | `194,1` | `31,3` | `8,5` | `5,64` | `12,45` |
| **Dài — chat thật (B)** | `3.214` | `7.000` (cắt) | `237,5` | `32,9` | `13,5` | `5,63` | `12,22` |
| **Ngắn — bench tổng hợp (A)** | `512` | `256` | `270,0` (147–393) | `58,8` (55–62) | ≈1,9 | — | — |
| **Trung bình — bench (A)** | `4.096` | `256` | `681,1` (675–687) | `62,8` (62–64) | ≈6,0 | — | — |
| **Dài — bench (A)** | `8.192` | `256` | `678,3` (675–681) | `62,5` (62–63) | ≈12,1 | — | — |
| **Rất dài — bench (A)** | `16.384` | `256` | `632,0` (631–632) | `56,5` (53–60) | ≈25,9 | — | — |

**Ghi chú A/B — đọc kỹ trước khi so sánh:**
- **(A) `rustingstrata bench`** prefill một đoạn prose lặp lại → expert hit rate **90,4 %** và MTP
  nhận **1360/1360 draft (100 %)**. Đây là **cận trên lý thuyết**, không phải trải nghiệm thật.
- **(B) Chat thật** (prompt code/tiếng Việt) → expert hit rate chỉ **68–80 %**, MTP nhận **77,7 %**
  (600/772 draft). Vì expert thiếu VRAM phải tính trên CPU, prefill thật rơi xuống **144–238 tok/s**
  (≈ 3 lần chậm hơn bench) và decode còn **29–33 tok/s** (≈ 2 lần chậm hơn bench).
- **Con số nên dùng để lập kế hoạch là nhóm (B).** TG gần như không giảm theo độ dài ngữ cảnh trong
  khoảng 0–7K (29,5 → 32,9 tok/s); prefill mới là thứ đau: 3,2K token mất **13,5 s** trước token đầu.
- Dung lượng VRAM gần như cố định **5,6 GB** ở mọi mức context đo được (KV q4 chỉ 180 MB @32K).
  RAM hệ thống đỉnh **12,45 GB** — còn ~3,5 GB cho OS, nên **không chạy song song** app nặng.

### B. Ghi Nhận Nhiệt Độ & Điểm Nghẽn Phần Cứng
- **Hiện tượng tràn VRAM (Spillover sang Shared GPU Memory):** **Không.** VRAM đỉnh 5.636/6.144 MB.
  Phần thiếu không "tràn" mà được engine chủ động offload expert sang RAM/CPU (8357/10496 expert
  chạy CPU) — đây là thiết kế, không phải sự cố.
- **Mức tải & Nhiệt độ đỉnh:** GPU `99 %` (`88,3 °C` - `55,0 W`) | CPU: không đo nhiệt độ, nhưng
  5 thread expert chạy liên tục trong suốt 226 s sinh token dài nhất.
- **Hiện tượng giảm xung (Thermal/Power Throttling):** **Không rõ rệt.** Nhiệt độ chạm 88 °C nhưng
  decode giữ 32–33 tok/s suốt 7.000 token liên tục; bench 16K còn 56,5 tok/s so với 62,8 tok/s @4K
  (giảm ~10 %, do context dài chứ không phải do throttle).
- **Nghẽn thật sự:** băng thông RAM/PCIe cho expert (đo được **374 MB/token**, ~24,5 GB/s) chứ không
  phải compute của GPU.

---

## 4. Hệ Quy Chiếu So Sánh Đối Đầu (Baseline Comparison)

*Cùng máy, cùng engine, cùng `--gpu --kv q4 --threads 5 --ctx 32768`, `bench --pp 4096,16384 --tg 128
--reps 1`. Cột chất lượng của 2 đối thủ **chưa đo** trong lần này (chỉ đo tốc độ).*

| Tiêu Chí So Sánh | Model Chính (`Qwen4-35B-A3B Ora 3.5bpw`) | Đối Thủ 1 (`Groot-19B-A3B Q4_K_S`) | Đối Thủ 2 (`Qwen3.5-4B IQ4_XS`, dense) |
| :--- | :---: | :---: | :---: |
| **Dung lượng file (`GB`)** | 25,15 (2 shard) | 10,20 | 2,27 |
| **PP @ 4K Context (`tok/s`)** | `681,1` (bench) / `~240` (chat thật) | `414,6` | `1.284,6` |
| **TG @ 4K Context (`tok/s`)** | `62,8` (bench) / `~31` (chat thật) | `44,6` | `41,7` |
| **TG @ 16K Context (`tok/s`)** | `56,5` (bench) / `~33` (chat thật) | `42,8` | `38,7` |
| **Perplexity (PPL)** | `2,41` (asyncio corpus, 3×4096) | chưa đo | chưa đo |
| **Tỷ lệ Pass bài test thực tế** | `4/6` (+1 partial, 1 fail) | chưa test | chưa test |
| **Nhận xét nhanh** | Chậm nhất khi prefill, nhưng **nhanh nhất khi decode** nhờ MTP 2 draft; chất lượng code tốt nhất trong 3 | MoE 19B, không có MTP; prefill khá, decode 44,6 tok/s — lựa chọn "nhẹ hơn 2,5 lần" nếu không cần chất lượng review sâu | Dense 4B chạy trọn trên GPU, prefill nhanh gấp ~5 lần; decode 41,7 tok/s. **Chất lượng chưa đo** — không kết luận được là hơn hay kém |

**Điểm đáng chú ý:** `Qwen3.5-4B` (dense, 2,27 GB, nằm trọn trong VRAM) lại **decode chậm hơn** cả
`Qwen4-35B-A3B` (MoE offload) — 41,7 so với 62,8 tok/s trên bench. Đây là minh chứng rõ nhất cho việc
MoE + offload thắng dense nhỏ khi máy yếu.

---

## 5. Đánh Giá Chất Lượng & Bài Test Thực Tế

### A. Bảng Chấm Điểm Theo Nhóm Tác Vụ Cố Định

| Nhóm Tác Vụ | Mô Tả Bài Test Cố Định | Kết Quả | Điểm (`1-5`) | Ghi Chú Lỗi |
| :--- | :--- | :---: | :---: | :--- |
| **1. Coding & Debug** | (Ngắn 562 tok) sửa hàm C++ `sum_even` có uninit + off-by-one; (Dài 3.214 tok) review file Java 250 dòng với 20 lỗi cài sẵn | **Pass** | **5** | Bắt đủ: `total` chưa khởi tạo, `i <= size()`, signed overflow, `cur.sku == sku`, `(int)(a-b)` **sai chiều + overflow > 2 tỷ**, `ConcurrentModificationException` trong `archiveAll`, `FileWriter` không `close()`, `double` cho tiền tệ, `Map.of` với `null`, `taxRate` static không `volatile`. Lỗi nhỏ: xếp nhầm "lỗi biên dịch" cho vài mục (thực ra là UB/logic). |
| **2. Suy luận (Reasoning)** | Bài logic 3 người × 3 ngôn ngữ, **cố tình vô nghiệm** (bẫy) | **Fail** | **2** | Phát hiện đúng mâu thuẫn ở bước 7 nhưng **không chốt "vô nghiệm"**; lặp lại cùng một chuỗi "mâu thuẫn" ở bước 5→6→7→8→9 rồi bị cắt token. Vòng lặp ngữ nghĩa, không phải lặp từ. |
| **3. Xử lý tài liệu (RAG)** | Báo cáo sự cố 1.314 token, 5 câu hỏi có đáp án nằm rải rác | **Pass** | **5** | Đúng cả 5: `daily-settlement`, `*/5 * * * *` vs `0 2 * * *`, 60 kết nối vs 100 + 38, 37 giao dịch hoàn tiền 30/11, "tách connection pool" chưa xong — quý 1/2027. Không bịa. |
| **4. Tuân thủ định dạng** | Xuất **duy nhất** 1 JSON theo schema 6 tầng, 12 trường, tính thuế 8 % | **Pass** | **4** | JSON hợp lệ, đúng schema, không kèm markdown/giải thích, tính `subtotal`/`tax`/`grand_total` chính xác, `created_at` đổi đúng UTC (14:35 UTC+7 → 07:35Z). **Lỗi:** đơn có item giá USD lẫn VND — model lặng lẽ **bỏ item USD khỏi tổng** thay vì cảnh báo. |
| **5. Tiếng Việt & Ngữ cảnh** | Dịch đoạn văn kỹ thuật về backpressure + giải thích thành ngữ "nước đến chân mới nhảy" trong ngữ cảnh SRE | **Partial** | **4** | Bản dịch tự nhiên, giữ đúng thuật ngữ (queue depth, retry storm, 503). **Lỗi:** rò rỉ chữ Hán **"自嘲"** giữa câu tiếng Việt trong bảng so sánh sắc thái thành ngữ. |
| **6. Vision / Đa phương thức** | Ảnh hoá đơn PNG 900×520 (chữ do máy vẽ) — OCR + kiểm tra phép tính + chép 1 dòng code | **Pass** | **4** | OCR **chính xác 100 %** (mã hoá đơn, khách, 3 dòng hàng, subtotal 158.49, tax 12.68, total 171.17, ref 9F2C-88AB, cả dòng `def f(x): return x*2  # note: bug`). **Lỗi:** mở đầu bằng "Tổng tiền **không khớp**", rồi tự sửa lại thành "khớp" — tự mâu thuẫn trong cùng câu trả lời. |

### B. Kiểm Tra Hành Vi & Độ Ổn Định
- **Tình trạng lặp từ / kẹt vòng lặp (Repetition Loop):** **Có, mức trung bình** — không lặp từ vô
  nghĩa, nhưng bài logic lặp **cùng một lập luận 5–6 lần** ("mâu thuẫn với DK 1") mà không tiến triển.
  Trong 4 bài còn lại không thấy hiện tượng này.
- **Độ dài suy nghĩ (CoT Bloat):** **Nghiêm trọng.** `reasoning_effort=none` (không bật thinking) mà
  vẫn sinh: ngắn 1.308 tok, trung **5.000 tok (cắt)**, dài **7.000 tok (cắt)**. Model coi mọi yêu cầu
  là "viết báo cáo đầy đủ": dùng bảng, tiêu đề con, sơ đồ ASCII, ước lượng dung lượng DB. Hệ quả thực
  tế: **2/3 bài không hoàn thành** trong ngân sách token hợp lý (medium mới xong 4/9 mục, long 5/11 mục).
- **Tỷ lệ từ chối ảo (False Refusal):** **Không có.** Không từ chối nhầm câu nào, kể cả bài yêu cầu
  phân tích code có lỗi bảo mật.

---

## 6. Bằng Chứng Trực Quan: Ví Dụ Output Thực Tế

### Ví Dụ 1 (PASS): RAG trên báo cáo sự cố — trích đúng từng con số

- **Prompt đầu vào (rút gọn):**
  > "Dựa HOÀN TOÀN vào báo cáo trên, trả lời: 1. Job nào là nguyên nhân gốc, biểu thức cron sai là gì...
  > 2. Tại sao tăng replica 12→40 pod không cải thiện? Nêu con số cụ thể. 3. Bao nhiêu giao dịch bị trừ
  > tiền mà không giữ được ghế, xử lý thế nào, khi nào? 4. Việc nào chưa hoàn thành, dự kiến khi nào?"
- **Quá trình suy nghĩ `think`:** Không có (reasoning_effort=none). Trả lời trực tiếp.
- **Câu trả lời thực tế của Model:**
  ```text
  1. Job "daily-settlement" là nguyên nhân gốc. Biểu thức cron sai là "*/5 * * * *" (chạy mỗi 5 phút,
     288 lần/ngày), đúng ra phải là "0 2 * * *" (chạy một lần lúc 02:00 mỗi ngày).

  2. Vì nút thắt nằm ở connection pool tới PostgreSQL, không phải ở số pod. Mỗi pod mở tối đa
     5 kết nối, 12 pod đã dùng 60 kết nối; PostgreSQL chỉ cho phép 100 và đã có 38 kết nối cho job
     báo cáo. Tăng lên 40 pod chỉ làm tăng số kết nối cạnh tranh tranh giành cùng một pool giới hạn
     100, khiến tình hình xấu hơn.

  3. 37 giao dịch bị trừ tiền nhưng không giữ được ghế. Đã hoàn tiền toàn bộ ngày 30/11.

  4. Tách connection pool theo dịch vụ chưa hoàn thành, dự kiến quý 1/2027.
  ```
- **Nhận xét của Reviewer:** Đúng 4/4, kể cả phép trừ ngầm 100 − 38 = 62 < 60 kết nối mà 12 pod cần.
  Điểm trừ duy nhất là lặp từ "cạnh tranh tranh giành" — lỗi ngôn ngữ nhỏ, không ảnh hưởng nội dung.

### Ví Dụ 2 (FAIL): Suy luận logic — phát hiện mâu thuẫn nhưng không chốt được

- **Prompt đầu vào (rút gọn):**
  > "An, Bình, Chi mỗi người dùng đúng 1 trong C++/Java/Python... 1. Người dùng Python không phải
  > người lớn tuổi nhất. 2. An không dùng Java. 3. Chi lớn tuổi hơn người dùng C++.
  > 4. Bình không dùng Python và không phải người trẻ nhất. 5. Người dùng Java ít tuổi hơn An.
  > 6. Chi không dùng Python. Hỏi: mỗi người dùng gì, thứ tự tuổi? Nếu có nhiều hơn một lời giải,
  > liệt kê TẤT CẢ."
- **Quá trình suy nghĩ `think` (tóm tắt):** Suy luận đúng hướng: DK4+DK6 ⇒ An = Python; DK3 ⇒ Chi
  không thể dùng C++ ⇒ Chi = Java, Bình = C++; DK3+DK5 ⇒ An > Chi > Bình; nhưng DK1 nói An ≠ lớn
  nhất ⇒ **mâu thuẫn**. Đến đây đúng.
- **Câu trả lời thực tế của Model (trích nguyên văn):**
  ```text
  ## Bước 7: Xem lại — có phải tôi đã bỏ sót?
  ...
  → An > Chi > Bình → An lớn nhất. **Mâu thuẫn với DK 1.**
  Vậy liệu có cách xếp tuổi nào khác không? Không — ba ràng buộc trên xác định duy nhất một thứ tự.

  ## Bước 8: Thử lại — có thể Bình dùng Java?
  Quay lại: tôi đã loại Bình dùng Java vì "Chi dùng C++ → Chi > Chi mâu thuẫn." Nhưng hãy kiểm tra
  kỹ hơn: Nếu Bình = Java, Chi = C++, An = Python: - Dữ kiện 3: Chi > C → Chi > Chi → mâu thuẫn.

  ## Bước 9: Thử hoán đổi vai trò
  ... (lặp lại đúng lập luận của Bước 7) ...

  ## Bước 10: Kết luận lại — xem xét mọi hoán vị
  | # | An | Bình | Chi | DK2 | DK4 | DK6 | DK3 | Hợp lệ? |
  | 5 | Python | C++ | Java | ✓ | ✓ | ✓ | ✓ | ✓ |
  | 6 |
  ```
  *(bị cắt ở đây — hết 1.400 token)*
- **Nhận xét của Reviewer:** Đây là **đáp án đúng nhưng không bao giờ được nói ra**: bộ ràng buộc
  **vô nghiệm**, và câu trả lời đúng phải là "không tồn tại lời giải". Model tìm ra mâu thuẫn ở Bước 7,
  rồi thay vì kết luận, nó quay lại xét các trường hợp đã loại (Bước 8–9 lặp y nguyên Bước 5–6), và
  chết ở bước 10 giữa bảng hoán vị. Đây là lỗi **thiếu khả năng "dừng và khẳng định phủ định"** —
  nguy hiểm với agent loop vì nó sẽ không bao giờ tự kết thúc.

---

## 7. Tổng Kết, Lệnh Tái Lập & Chốt Quyết Định

- **Câu lệnh CLI đầy đủ đã dùng:**
  ```bash
  # 1) Server dùng để đo chat thật (3 mức prompt + 4 test phụ + vision)
  rustingstrata.exe serve ^
    --model C:\Users\Admin\llm\Qwen4-35B-A3B\Qwen4-35B-A3B-Ora-3.5bpw-00001-of-00002.gguf ^
    --gpu --backend cuda --ctx 32768 --kv q4 ^
    --reasoning-effort none --thinking-budget 16384 ^
    --mmproj C:\Users\Admin\llm\Qwen4-35B-A3B\mmproj-Q8_0.gguf ^
    --chunk 1024 --vram-margin 0 --threads 5 --mtp 2 ^
    --addr 127.0.0.1:8998 --alias qwen4-35b-a3b --no-webui

  # 2) Đo context scaling (bảng mục 3A, nhóm A)
  rustingstrata.exe bench --model <cùng gguf> --gpu --backend cuda --ctx 32768 --kv q4 ^
    --threads 5 --mtp 2 --chunk 1024 --vram-margin 0 ^
    --pp 512,4096,8192,16384 --tg 256 --reps 2 --json-out bench.json

  # 3) PPL trên corpus code (asyncio, Python 3.12 stdlib, 506 KB)
  rustingstrata.exe perplexity --model <cùng gguf> --gpu --backend cuda --ctx 32768 --kv q4 ^
    --threads 5 --mtp 2 --chunk 1024 --ctx-len 4096 --chunks 3 --file corpus.txt
  ```
  > Kết quả PPL: **2,4090** (3 chunk × 4096, 6.141 token được chấm; từng chunk: 2,85 / 2,22 / 2,41).
  > Lưu ý: corpus là code Python stdlib lặp boilerplate nên PPL thấp hơn văn xuôi; dùng để so sánh
  > giữa các quant/model, không phải điểm tuyệt đối.

- **Ưu điểm nổi bật (Pros):**
  - **Chất lượng code/review thuộc nhóm tốt nhất chạy được trên 6 GB VRAM**: bắt được cả lỗi tinh vi
    (string `==` trong Java, comparator cast `(int)` overflow, CME khi xoá trong `for-each`,
    `Map.of` với `null`).
  - **Decode nhanh hơn cả model 4B dense** trên cùng máy (62,8 vs 41,7 tok/s bench) nhờ MoE 3B active
    + MTP 2 draft nhận 77,7 %.
  - **Tiếng Việt tự nhiên**, không dịch máy; RAG trích số liệu chính xác tuyệt đối.
  - **Vision dùng được thật**: OCR hoá đơn chính xác đến từng chữ số với `mmproj-Q8_0` 0,57 GB.
  - Không false refusal, không lặp từ vô nghĩa, ổn định qua 7.000 token liên tục ở 88 °C.

- **Nhược điểm / Điểm nghẽn (Cons):**
  - **Dài dòng bệnh lý**: 1.308 tok cho bài ngắn; 2/3 bài lớn bị cắt ở 5.000/7.000 token khi chưa
    xong việc. Phải đặt `max_tokens` ≥ 8K hoặc thêm ràng buộc "tối đa N dòng" vào prompt.
  - **Prefill thật chậm**: 144–238 tok/s ⇒ prompt 16K mất ~26 s trước token đầu (bench tổng hợp báo
    632 tok/s — đừng tin con số đó khi lập kế hoạch).
  - **Suy luận logic yếu**: kẹt vòng lặp khi gặp bài vô nghiệm; không tự kết luận.
  - **Ngốn gần hết RAM**: 12,45/16 GB ⇒ không mở được IDE + browser nặng khi đang chạy.
  - **Chưa calibrate**: engine tự nhắc chạy `rustingstrata calibrate` — có thể cải thiện chunk/MTP
    vài % nữa (chưa làm trong lần đo này).
  - Lỗi ngôn ngữ lẻ tẻ: rò rỉ chữ Hán ("自嘲"), tự mâu thuẫn trong kết luận vision.

- **Trạng thái chốt (Decision):**
  - [x] **KEEP (Giữ lại dùng chính)** — Cho tác vụ: review/debug code C++/Java/Python, trích xuất
        thông tin từ tài liệu < 8K, OCR ảnh hoá đơn, viết/ dịch tiếng Việt. **Bắt buộc** đặt
        `max_tokens ≥ 8192` và thêm câu "trả lời tối đa N mục, không viết lại toàn bộ file".
  - [ ] **BACKUP (Dự phòng)** — Dùng khi cần: chạy song song với app khác (khi đó dùng Groot-19B-A3B
        10,2 GB hoặc Qwen3.5-4B 2,27 GB để nhường RAM).
  - [ ] **DROP (Xóa)** — Lý do: không. Với 25 GB đĩa, đây là model code tốt nhất chạy được trên máy này.
