import hashlib
import hmac
import re

from fastapi import Header, HTTPException, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import TEN_DANG_NHAP_ADMIN, cau_hinh
from app.models import TaiKhoanAdmin

_bo_ky_token = URLSafeTimedSerializer(cau_hinh.khoa_bi_mat, salt="admin-token")
_DINH_DANG_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


def bam_mat_khau(mat_khau: str) -> str:
    # băm mật khẩu bằng SHA-256 (khớp với hàm SHA2(..., 256) trong MySQL)
    return hashlib.sha256(mat_khau.encode()).hexdigest()


def khop_mat_khau(mat_khau_nhap: str, mat_khau_luu: str) -> bool:
    # hỗ trợ cả mật khẩu đã băm SHA-256 (khuyên dùng) lẫn mật khẩu thường nếu nhập tay trong DB
    if _DINH_DANG_SHA256.fullmatch(mat_khau_luu):
        return hmac.compare_digest(bam_mat_khau(mat_khau_nhap), mat_khau_luu.lower())
    return hmac.compare_digest(mat_khau_nhap.encode(), mat_khau_luu.encode())


def xac_thuc_tai_khoan_admin(phien: Session, ten_dang_nhap: str, mat_khau: str) -> TaiKhoanAdmin | None:
    # kiểm tra tài khoản đang hoạt động trong bảng tai_khoan_admin
    tai_khoan = phien.scalar(
        select(TaiKhoanAdmin).where(TaiKhoanAdmin.ten_dang_nhap == ten_dang_nhap, TaiKhoanAdmin.dang_dung.is_(True))
    )
    if tai_khoan is None or not khop_mat_khau(mat_khau, tai_khoan.mat_khau):
        return None
    return tai_khoan


def bam_ip(ip: str | None) -> str | None:
    # băm địa chỉ IP kèm khóa bí mật để thống kê mà không lưu IP thật của khách
    if not ip:
        return None
    return hashlib.sha256(f"{cau_hinh.khoa_bi_mat}:{ip}".encode()).hexdigest()


def tao_token_admin(ten_dang_nhap: str = TEN_DANG_NHAP_ADMIN, vai_tro: str = "admin") -> str:
    # tạo token đăng nhập có chữ ký và thời hạn cho admin
    return _bo_ky_token.dumps({"admin": True, "sub": ten_dang_nhap, "vai_tro": vai_tro})


def yeu_cau_admin(authorization: str | None = Header(default=None)) -> None:
    # chặn các API admin nếu chưa đăng nhập hoặc token sai/hết hạn
    loi = HTTPException(status.HTTP_401_UNAUTHORIZED, "Chưa đăng nhập hoặc phiên đã hết hạn")
    if not authorization or not authorization.startswith("Bearer "):
        raise loi
    try:
        du_lieu = _bo_ky_token.loads(authorization[7:], max_age=cau_hinh.thoi_han_token_gio * 3600)
    except (BadSignature, SignatureExpired):
        raise loi
    if du_lieu.get("admin") is not True:
        raise loi
