# Báo Cáo Phân Tích: API Quản Lý Tài Sản Thiết Bị Công Nghệ (IT Asset Management)

**Sinh viên:** Thinh
**Lớp:** HNKS25CNTT1
**Môn học:** Web Backend Development (FastAPI)

---

## 1. Tóm tắt bài toán

Xây dựng API quản lý:
- **Assets** (tài sản thiết bị CNTT): CRUD đầy đủ + tìm kiếm/lọc kết hợp theo `keyword`, `status`, `min_stock`.
- **Allocations** (cấp phát thiết bị): Đăng ký cấp phát với 4 lớp kiểm tra nghiệp vụ, giải quyết các sự cố vận hành thủ công đã nêu trong đề bài (cấp trùng thiết bị, bàn giao thiết bị lỗi/bảo trì, vượt tồn kho, không tra cứu nhanh được cấu hình phù hợp).

---

## 2. Sơ đồ luồng xử lý (ASCII Flow Diagram)

### 2.1. Luồng `POST /allocations` — trọng tâm của bài toán

```
                        ┌───────────────────────────────┐
                        │  Client gửi POST /allocations  │
                        │  {asset_id, employee_email,    │
                        │   allocated_quantity, ...}     │
                        └────────────────┬────────────────┘
                                         │
                        ┌────────────────▼────────────────┐
                        │ Pydantic validate:                │
                        │ - allocated_quantity > 0 ?         │
                        │ - duration_months trong [1,12] ?   │
                        │ - employee_email khớp Regex ?      │
                        └────────────────┬────────────────┘
                              Không hợp lệ │ Hợp lệ
                        ┌─────────────────┴─────────────────┐
                        ▼                                     ▼
                  422 Unprocessable             ┌───────────────────────────┐
                  Entity (tự động, gồm cả        │ (1) asset_id tồn tại?      │
                  lỗi Regex email)                └────────────┬───────────────┘
                                                       Không │      │ Có
                                             ┌───────────────┘      └───────────────┐
                                             ▼                                       ▼
                                  404 Asset not found              ┌──────────────────────────┐
                                                                    │ (2) asset.status ==       │
                                                                    │     READY ?                │
                                                                    └────────────┬────────────────┘
                                                                       Không │      │ Có
                                                            ┌──────────────────┘      └──────────────┐
                                                            ▼                                          ▼
                                              400 Asset không READY               ┌──────────────────────────┐
                                                                                   │ (3) allocated_quantity <= │
                                                                                   │     stock_available ?     │
                                                                                   └────────────┬────────────────┘
                                                                                      Không │      │ Có
                                                                          ┌──────────────────┘      └──────────────┐
                                                                          ▼                                         ▼
                                                            400 Vượt tồn kho khả dụng           201 Created - lưu allocation
```

### 2.2. Luồng lọc `GET /assets` (kết hợp nhiều query param)

```
GET /assets?keyword=MacBook&status=READY&min_stock=2
        │
        ▼
  assets (toàn bộ danh mục)
        │
        ├── keyword? ──▶ lọc serial_number/model chứa "macbook" (không phân biệt hoa/thường)
        │
        ├── status? ───▶ lọc status == "READY" (khớp chính xác)
        │
        └── min_stock? ▶ lọc stock_available >= 2
        │
        ▼
  Trả về danh mục đã lọc (AND logic - áp dụng tuần tự từng điều kiện)
```

### 2.3. Luồng kiểm tra Regex cho `employee_email`

```
employee_email = "designer.tran@company.com"
        │
        ▼
EMAIL_REGEX = ^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$
        │
        ├── Khớp regex? ──▶ Có  ──▶ giữ nguyên giá trị, tiếp tục xử lý
        │
        └── Khớp regex? ──▶ Không ──▶ raise ValueError ──▶ FastAPI trả 422
                                       kèm message "employee_email không đúng định dạng email hợp lệ"
```

---

## 3. Bảng đối chiếu quy tắc nghiệp vụ → Implementation

| # | Quy tắc trong đề bài | Nơi xử lý trong code | Mã lỗi trả về |
|---|---|---|---|
| 1 | `serial_number` phải duy nhất | `serial_number_exists()` gọi trong `POST /assets` và `PUT /assets/{id}` | `400 Bad Request` |
| 2 | `model` bắt buộc, độ dài 2-255 ký tự | `Field(min_length=2, max_length=255)` trong `AssetCreate`/`AssetUpdate` | `422 Unprocessable Entity` |
| 3 | `stock_available` là số nguyên >= 0 | `Field(..., ge=0)` trong Pydantic model | `422 Unprocessable Entity` |
| 4 | `status` chỉ nhận READY/ALLOCATED/REPAIRING/SCRAPPED | `AssetStatus(str, Enum)` | `422 Unprocessable Entity` |
| 5 | Không tìm thấy asset theo id | `find_asset_by_id()` trả `None` → raise HTTPException | `404 "Asset not found"` |
| 6 | `asset_id` trong allocation phải tồn tại | Kiểm tra (1) trong `create_allocation()` | `404 "Asset not found"` |
| 7 | Asset phải đang `READY` mới được bàn giao | Kiểm tra (2) | `400 Bad Request` |
| 8 | `allocated_quantity` là số nguyên > 0 | `Field(..., gt=0)` trong `AllocationCreate` | `422 Unprocessable Entity` |
| 9 | `allocated_quantity` không vượt `stock_available` | Kiểm tra (3) | `400 Bad Request` |
| 10 | `employee_email` phải đúng định dạng email (Regex) | `field_validator` + `EMAIL_REGEX` trong `AllocationCreate` | `422 Unprocessable Entity` |
| 11 | `duration_months` từ 1 đến 12 | `Field(..., ge=1, le=12)` trong `AllocationCreate` | `422 Unprocessable Entity` |

---

## 4. Bảng trước/sau (Before vs After) — vấn đề vận hành thủ công vs API tự động

| Vấn đề vận hành thủ công (trước) | Cách API giải quyết (sau) |
|---|---|
| Cấp phát trùng một mã thiết bị cho hai nhân sự cùng lúc do theo dõi Excel thủ công | `stock_available` được kiểm tra trực tiếp tại kiểm tra (3) trước khi ghi nhận allocation, tránh cấp vượt số lượng thực tế còn khả dụng |
| Bàn giao thiết bị đang lỗi/bảo trì (REPAIRING) do nhân viên không cập nhật kịp trạng thái | Kiểm tra (2) chặn ngay tại tầng API nếu `status != READY`, trả lỗi `400` kèm trạng thái hiện tại |
| Cấp số lượng vượt tồn kho khả dụng thực tế | Kiểm tra (3) so sánh `allocated_quantity` với `stock_available`, chặn trước khi lưu dữ liệu |
| Không tra cứu nhanh thiết bị cấu hình phù hợp yêu cầu dự án | `GET /assets?keyword=...&status=READY&min_stock=...` trả kết quả tức thời, kết hợp được cả 3 điều kiện |
| Nhập sai định dạng email nhân sự khi ghi chép thủ công (thiếu `@`, thiếu domain...) | `field_validator` áp dụng `EMAIL_REGEX` ngay tại tầng Pydantic, chặn dữ liệu sai định dạng trước khi vào hệ thống |

---

## 5. Danh sách Endpoint

| Method | Endpoint | Chức năng | Status Code thành công |
|---|---|---|---|
| POST | `/assets` | Khai báo tài sản thiết bị mới | 201 |
| GET | `/assets` | Danh mục tài sản (hỗ trợ `keyword`, `status`, `min_stock`) | 200 |
| GET | `/assets/{asset_id}` | Chi tiết một tài sản | 200 |
| PUT | `/assets/{asset_id}` | Cập nhật cấu hình tài sản | 200 |
| DELETE | `/assets/{asset_id}` | Xóa tài sản khỏi hệ thống | 200 |
| POST | `/allocations` | Đăng ký cấp phát thiết bị (4 lớp kiểm tra) | 201 |
| GET | `/allocations` | Lịch sử cấp phát thiết bị | 200 |

---

## 6. Kết quả kiểm thử (test bằng `TestClient`)

Đã chạy thử toàn bộ 16 kịch bản, tất cả đều cho kết quả đúng như thiết kế:

- ✅ Lọc kết hợp `keyword=MacBook&status=READY&min_stock=2` → chỉ trả về MacBook Pro M3.
- ✅ Thêm asset với `serial_number` trùng → `400`.
- ✅ Cập nhật/Xóa asset hoạt động bình thường.
- ✅ Asset không tồn tại → `404 "Asset not found"` (áp dụng cho cả `/assets/{id}` và `/allocations`).
- ✅ `model` chỉ 1 ký tự → `422` (dưới min_length=2).
- ✅ Cấp phát thiết bị đang `REPAIRING` (ThinkPad X1) → `400`.
- ✅ Cấp phát vượt `stock_available` → `400`.
- ✅ Email sai định dạng (`not-an-email`) → `422` kèm message rõ ràng từ Regex validator.
- ✅ `duration_months = 13` (ngoài khoảng 1-12) → `422`.
- ✅ `allocated_quantity = 0` → `422` (không thỏa `gt=0`).
- ✅ Cấp phát hợp lệ → `201`, được thêm vào lịch sử `allocations`.

---

## 7. Ghi chú kỹ thuật

- `EMAIL_REGEX` được định nghĩa dạng `^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$`, áp dụng qua `field_validator` của Pydantic thay vì kiểm tra thủ công trong route — giúp lỗi được trả về ngay ở tầng validate (`422`) trước khi vào logic nghiệp vụ.
- `serial_number_exists()` có tham số `exclude_id` để tái sử dụng logic kiểm tra unique cho cả `POST` (thêm mới) và `PUT` (cập nhật, không tự đụng chính bản ghi đang sửa) — cùng pattern đã áp dụng ở bài Logistics API trước đó.
- **Lưu ý về `stock_available`:** Theo dữ liệu mẫu của đề bài, asset `SN-MAC-01` có `stock_available = 5` dù đã tồn tại 1 allocation trước đó cho chính asset này — cho thấy `stock_available` được xem là giá trị nhập/khai báo độc lập (do phòng hành chính cập nhật thủ công), **không** tự động trừ khi có allocation mới. Do đó API chỉ dừng ở việc kiểm tra `allocated_quantity <= stock_available` tại thời điểm cấp phát, không tự động điều chỉnh tồn kho sau đó. Nếu đề bài yêu cầu tự động trừ tồn kho, có thể bổ sung dòng `asset["stock_available"] -= payload.allocated_quantity` ngay sau khi tạo allocation thành công.
- Dùng `Enum(str, Enum)` cho `status` để FastAPI tự động validate giá trị hợp lệ và hiển thị dropdown gợi ý trên Swagger UI (`/docs`).