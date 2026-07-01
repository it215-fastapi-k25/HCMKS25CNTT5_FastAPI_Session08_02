import re
from enum import Enum
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

app = FastAPI(
    title="IT Asset Management API",
    description="API quản lý tài sản thiết bị công nghệ và lịch cấp phát cho nhân sự",
    version="1.0.0",
)


# ==========================================================
# 1. ENUM - Các giá trị chuẩn hoá
# ==========================================================

class AssetStatus(str, Enum):
    """Trạng thái hiện tại của tài sản thiết bị."""
    READY = "READY"
    ALLOCATED = "ALLOCATED"
    REPAIRING = "REPAIRING"
    SCRAPPED = "SCRAPPED"


# Regex chuẩn kiểm tra định dạng email (local-part @ domain . tld)
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


# ==========================================================
# 2. PYDANTIC MODELS - Định nghĩa dữ liệu đầu vào/đầu ra
# ==========================================================

class AssetCreate(BaseModel):
    """Dữ liệu đầu vào khi khai báo tài sản thiết bị mới (POST /assets)."""
    serial_number: str = Field(..., min_length=1, description="Số serial, không được trùng")
    model: str = Field(..., min_length=2, max_length=255, description="Tên model thiết bị (2-255 ký tự)")
    stock_available: int = Field(..., ge=0, description="Số lượng tồn kho khả dụng, >= 0")
    status: AssetStatus = Field(..., description="Trạng thái: READY/ALLOCATED/REPAIRING/SCRAPPED")


class AssetUpdate(BaseModel):
    """Dữ liệu đầu vào khi cập nhật tài sản (PUT /assets/{asset_id})."""
    serial_number: str = Field(..., min_length=1)
    model: str = Field(..., min_length=2, max_length=255)
    stock_available: int = Field(..., ge=0)
    status: AssetStatus


class Asset(AssetCreate):
    """Model trả về cho client, có thêm id."""
    id: int


class AllocationCreate(BaseModel):
    """Dữ liệu đầu vào khi đăng ký cấp phát thiết bị (POST /allocations)."""
    asset_id: int = Field(..., description="ID tài sản thiết bị được cấp phát")
    employee_email: str = Field(..., description="Email nhân sự nhận thiết bị, phải đúng định dạng")
    allocated_quantity: int = Field(..., gt=0, description="Số lượng cấp phát, > 0")
    start_date: str = Field(..., description="Ngày bắt đầu cấp phát, định dạng YYYY-MM-DD")
    duration_months: int = Field(..., ge=1, le=12, description="Thời gian mượn (tháng), từ 1 đến 12")

    @field_validator("employee_email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        # Kiểm tra định dạng email bằng Regex chuẩn theo yêu cầu đề bài
        if not EMAIL_REGEX.match(v):
            raise ValueError("employee_email không đúng định dạng email hợp lệ")
        return v


class Allocation(AllocationCreate):
    """Model trả về cho client, có thêm id."""
    id: int


assets: List[dict] = [
    {"id": 1, "serial_number": "SN-MAC-01", "model": "MacBook Pro M3", "stock_available": 5, "status": "READY"},
    {"id": 2, "serial_number": "SN-DELL-02", "model": "Dell UltraSharp 27", "stock_available": 10, "status": "READY"},
    {"id": 3, "serial_number": "SN-THINK-03", "model": "ThinkPad X1 Carbon", "stock_available": 0, "status": "REPAIRING"},
]

allocations: List[dict] = [
    {
        "id": 1,
        "asset_id": 1,
        "employee_email": "dev.nguyen@company.com",
        "allocated_quantity": 1,
        "start_date": "2026-07-01",
        "duration_months": 12,
    }
]

# Biến đếm id tiếp theo, tránh việc tính max(id)+1 khi danh sách rỗng
_next_asset_id = 4
_next_allocation_id = 2


# ==========================================================
# 4. HÀM TIỆN ÍCH (helper functions)
# ==========================================================

def find_asset_by_id(asset_id: int) -> Optional[dict]:
    """Tìm asset trong danh sách theo id, trả về None nếu không có."""
    for a in assets:
        if a["id"] == asset_id:
            return a
    return None


def find_allocation_by_id(allocation_id: int) -> Optional[dict]:
    for al in allocations:
        if al["id"] == allocation_id:
            return al
    return None


def serial_number_exists(serial_number: str, exclude_id: Optional[int] = None) -> bool:
    """Kiểm tra serial_number đã tồn tại chưa (không phân biệt hoa/thường).
    exclude_id: dùng khi update, để không tự so trùng với chính bản ghi đang sửa."""
    for a in assets:
        if exclude_id is not None and a["id"] == exclude_id:
            continue
        if a["serial_number"].lower() == serial_number.lower():
            return True
    return False


# ==========================================================
# 5. API - ASSETS (Tài sản thiết bị)
# ==========================================================

@app.post("/assets", response_model=Asset, status_code=status.HTTP_201_CREATED, tags=["Assets"])
def create_asset(payload: AssetCreate):
    """Khai báo tài sản thiết bị mới.
    Quy tắc: serial_number phải duy nhất (không phân biệt hoa/thường)."""
    global _next_asset_id

    if serial_number_exists(payload.serial_number):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"serial_number '{payload.serial_number}' đã tồn tại, vui lòng chọn giá trị khác",
        )

    new_asset = payload.model_dump()
    new_asset["id"] = _next_asset_id
    _next_asset_id += 1

    assets.append(new_asset)
    return new_asset


@app.get("/assets", response_model=List[Asset], tags=["Assets"])
def get_assets(
    keyword: Optional[str] = Query(None, description="Tìm theo serial_number hoặc model, không phân biệt hoa/thường"),
    status_filter: Optional[AssetStatus] = Query(None, alias="status", description="Lọc chính xác theo trạng thái"),
    min_stock: Optional[int] = Query(None, ge=0, description="Lọc asset có stock_available >= giá trị này"),
):
    """Xem danh mục toàn bộ tài sản thiết bị, hỗ trợ kết hợp nhiều bộ lọc cùng lúc
    (AND logic): keyword + status + min_stock."""
    result = assets

    if keyword:
        keyword_lower = keyword.lower()
        result = [
            a for a in result
            if keyword_lower in a["serial_number"].lower() or keyword_lower in a["model"].lower()
        ]

    if status_filter:
        result = [a for a in result if a["status"] == status_filter.value]

    if min_stock is not None:
        result = [a for a in result if a["stock_available"] >= min_stock]

    return result


@app.get("/assets/{asset_id}", response_model=Asset, tags=["Assets"])
def get_asset(asset_id: int):
    """Lấy thông tin chi tiết một tài sản thiết bị theo id."""
    asset = find_asset_by_id(asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return asset


@app.put("/assets/{asset_id}", response_model=Asset, tags=["Assets"])
def update_asset(asset_id: int, payload: AssetUpdate):
    """Cập nhật cấu hình thông tin tài sản thiết bị.
    Quy tắc: serial_number (sau khi update) vẫn phải duy nhất trong toàn hệ thống."""
    asset = find_asset_by_id(asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    if serial_number_exists(payload.serial_number, exclude_id=asset_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"serial_number '{payload.serial_number}' đã tồn tại, vui lòng chọn giá trị khác",
        )

    asset["serial_number"] = payload.serial_number
    asset["model"] = payload.model
    asset["stock_available"] = payload.stock_available
    asset["status"] = payload.status.value

    return asset


@app.delete("/assets/{asset_id}", status_code=status.HTTP_200_OK, tags=["Assets"])
def delete_asset(asset_id: int):
    """Xóa tài sản thiết bị khỏi hệ thống."""
    asset = find_asset_by_id(asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    assets.remove(asset)
    return {"message": f"Asset {asset_id} đã được xóa thành công"}


# ==========================================================
# 6. API - ALLOCATIONS (Cấp phát thiết bị)
# ==========================================================

@app.post("/allocations", response_model=Allocation, status_code=status.HTTP_201_CREATED, tags=["Allocations"])
def create_allocation(payload: AllocationCreate):
    """Thực hiện đăng ký cấp phát thiết bị.

    Thứ tự kiểm tra nghiệp vụ (business rules), dừng ngay tại điều kiện đầu tiên bị vi phạm:
      1. asset_id phải tồn tại trong danh mục      -> 404
      2. asset phải đang ở trạng thái READY         -> 400
      3. allocated_quantity phải <= stock_available -> 400
         (allocated_quantity > 0 và duration_months trong [1,12] đã được Pydantic
          đảm bảo qua Field(gt=0) / Field(ge=1, le=12))
      4. employee_email đã được validate định dạng Regex ngay tại tầng Pydantic (422 nếu sai)
    """
    global _next_allocation_id

    # (1) Kiểm tra asset tồn tại
    asset = find_asset_by_id(payload.asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    # (2) Asset phải đang READY mới được bàn giao
    if asset["status"] != AssetStatus.READY.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Asset '{asset['serial_number']}' hiện không ở trạng thái READY (đang: {asset['status']})",
        )

    # (3) Số lượng cấp phát không được vượt tồn kho khả dụng
    if payload.allocated_quantity > asset["stock_available"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"allocated_quantity ({payload.allocated_quantity}) vượt quá stock_available "
                f"của asset ({asset['stock_available']})"
            ),
        )

    new_allocation = payload.model_dump()
    new_allocation["id"] = _next_allocation_id
    _next_allocation_id += 1

    allocations.append(new_allocation)
    return new_allocation


@app.get("/allocations", response_model=List[Allocation], tags=["Allocations"])
def get_allocations():
    """Lấy danh sách lịch sử cấp phát thiết bị."""
    return allocations
