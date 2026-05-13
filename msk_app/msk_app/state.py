"""Central state management for the EPtrade container booking management system.

This module defines the ``AppState`` class — the single Reflex state that handles:
*   Authentication (local user accounts)
*   User management (admin CRUD)
*   Booking management (CRUD + Excel import / export)
*   EPtrade (亿通) account configuration
*   EPtrade login / solver lifecycle
*   Apply queue (scan candidates → execute applies concurrently)
*   Navigation / UI chrome

All database access goes through ``rx.session()`` (SQLModel / SQLAlchemy).
Solver I/O is off-loaded to threads so the Reflex event-loop never blocks.
"""

from __future__ import annotations

import asyncio
import io
import json
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Optional

import openpyxl
import reflex as rx
from sqlmodel import select

from msk_app.models import (
    ApplyLog,
    Booking,
    EtpConfig,
    User,
    hash_password,
    verify_password,
    utc_now,
)
from msk_app.solver import Solver

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ETP_STATUS_NOT_LOGGED_IN = "未登录"
ETP_STATUS_LOGGING_IN = "登录中"
ETP_STATUS_LOGGED_IN = "已登录"
ETP_STATUS_LOGIN_FAILED = "登录失败"

APPLY_STATUS_PENDING = "pending"
APPLY_STATUS_SUCCESS = "success"
APPLY_STATUS_FAIL = "fail"
APPLY_STATUS_NOT_NEEDED = "not_needed"

APPLY_RETRY_DELAYS = [5, 15, 45]  # seconds — exponential-ish backoff
APPLY_WORKER_COUNT = 3

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _booking_to_dict(b: Booking) -> dict:
    """Serialize a *Booking* row to a plain dict for the UI."""
    return {
        "id": b.id,
        "booking_no": b.booking_no,
        "ctn_type": b.ctn_type,
        "ctn_qty": b.ctn_qty,
        "bill_id": b.bill_id,
        "need_apply": b.need_apply,
        "apply_status": b.apply_status,
        "operate_status": b.operate_status,
        "find_bill_info_status": b.find_bill_info_status,
        "find_ctnrs_rows_count": b.find_ctnrs_rows_count,
        "find_applies_rows_count": b.find_applies_rows_count,
        "apply_response": b.apply_response,
        "error_msg": b.error_msg,
        "apply_items_json": b.apply_items_json,
        "bill_id_internal": b.bill_id_internal,
        "created_at": b.created_at.isoformat() if b.created_at else "",
        "updated_at": b.updated_at.isoformat() if b.updated_at else "",
    }


def _user_to_dict(u: User) -> dict:
    """Serialize a *User* row to a plain dict for the UI."""
    return {
        "id": u.id,
        "username": u.username,
        "role": u.role,
        "is_active": u.is_active,
        "created_at": u.created_at.isoformat() if u.created_at else "",
    }


def _etp_config_to_dict(c: EtpConfig) -> dict:
    """Serialize an *EtpConfig* row to a plain dict for the UI."""
    return {
        "id": c.id,
        "username": c.username,
        "password": c.password,
        "is_active": c.is_active,
        "last_login_at": c.last_login_at.isoformat() if c.last_login_at else "",
        "created_at": c.created_at.isoformat() if c.created_at else "",
    }


def _now_str() -> str:
    """Current local time as ISO string."""
    return datetime.now().isoformat(sep=" ", timespec="seconds")


# ---------------------------------------------------------------------------
# AppState
# ---------------------------------------------------------------------------

class AppState(rx.State):
    """Global application state for the EPtrade booking manager."""

    # =====================================================================
    # 1.  Auth state
    # =====================================================================
    is_logged_in: bool = False
    current_user: dict = {}   # {id, username, role}
    login_username: str = ""
    login_password: str = ""
    login_error: str = ""

    # =====================================================================
    # 2.  User management (admin only)
    # =====================================================================
    users_list: list[dict] = []
    user_form: dict = {}      # {id, username, password, role, is_active}
    show_user_modal: bool = False
    user_error: str = ""

    # =====================================================================
    # 3.  Booking management
    # =====================================================================
    bookings_list: list[dict] = []
    booking_form: dict = {}   # {id, booking_no, ctn_type, ctn_qty}
    show_booking_modal: bool = False
    booking_error: str = ""

    # =====================================================================
    # 4.  EPtrade configuration
    # =====================================================================
    etp_configs: list[dict] = []
    etp_form: dict = {}       # {id, username, password, is_active}
    show_etp_modal: bool = False

    # =====================================================================
    # 5.  EPtrade login / solver
    # =====================================================================
    solver = None                    # type: ignore[var-annotated]  # Solver instance (not serialised)
    current_etp_username: str = ""
    current_etp_password: str = ""
    etp_login_status: str = ETP_STATUS_NOT_LOGGED_IN
    auto_reconnect: bool = True
    last_login_time: str = ""

    # =====================================================================
    # 6.  Apply queue
    # =====================================================================
    apply_candidates: list[dict] = []
    selected_candidates: list[int] = []
    current_apply_progress: str = ""
    apply_running: bool = False
    apply_results: list[dict] = []

    # =====================================================================
    # 7.  Navigation / UI
    # =====================================================================
    current_page: str = "dashboard"
    show_sidebar: bool = True

    # =====================================================================
    # Auth
    # =====================================================================

    def login(self):
        """Verify credentials against the User table and establish a session."""
        self.login_error = ""
        if not self.login_username or not self.login_password:
            self.login_error = "请输入用户名和密码"
            return

        try:
            with rx.session() as session:
                stmt = select(User).where(User.username == self.login_username)
                user = session.exec(stmt).first()

                if user is None or not user.is_active:
                    self.login_error = "用户名或密码错误"
                    return

                if not verify_password(self.login_password, user.password_hash):
                    self.login_error = "用户名或密码错误"
                    return

                self.is_logged_in = True
                self.current_user = {
                    "id": user.id,
                    "username": user.username,
                    "role": user.role,
                }
                self.login_password = ""  # clear from memory
                self.login_error = ""

        except Exception as exc:
            self.login_error = f"登录失败: {exc}"

    def logout(self):
        """Clear authentication state."""
        self.is_logged_in = False
        self.current_user = {}
        self.login_username = ""
        self.login_password = ""
        self.login_error = ""
        self.current_page = "login"

    def check_auth(self) -> list:
        """Redirect to login page if the user is not authenticated."""
        if not self.is_logged_in:
            return [rx.redirect("/login")]
        return []

    @rx.var
    def is_admin(self) -> bool:
        """Return True if the current user has the admin role."""
        return self.current_user.get("role") == "admin"

    # =====================================================================
    # User management (admin)
    # =====================================================================

    def load_users(self):
        """Load all users into *users_list*."""
        if not self.is_admin:
            return
        try:
            with rx.session() as session:
                rows = session.exec(select(User).order_by(User.id)).all()
                self.users_list = [_user_to_dict(r) for r in rows]
        except Exception as exc:
            self.user_error = f"加载用户失败: {exc}"

    def add_user(self):
        """Insert a new user from *user_form*."""
        if not self.is_admin:
            return
        self.user_error = ""

        username = self.user_form.get("username", "").strip()
        password = self.user_form.get("password", "")
        role = self.user_form.get("role", "user")
        is_active = self.user_form.get("is_active", True)

        if not username or not password:
            self.user_error = "用户名和密码不能为空"
            return

        try:
            with rx.session() as session:
                # Check for duplicate username
                existing = session.exec(
                    select(User).where(User.username == username)
                ).first()
                if existing is not None:
                    self.user_error = f"用户名 '{username}' 已存在"
                    return

                user = User(
                    username=username,
                    password_hash=hash_password(password),
                    role=role,
                    is_active=bool(is_active),
                )
                session.add(user)
                session.commit()

            self.close_user_modal()
            self.load_users()

        except Exception as exc:
            self.user_error = f"添加用户失败: {exc}"

    def update_user(self):
        """Update an existing user from *user_form*."""
        if not self.is_admin:
            return
        self.user_error = ""

        user_id = self.user_form.get("id")
        if user_id is None:
            self.user_error = "用户ID不能为空"
            return

        username = self.user_form.get("username", "").strip()
        role = self.user_form.get("role", "user")
        is_active = self.user_form.get("is_active", True)
        password = self.user_form.get("password", "")

        if not username:
            self.user_error = "用户名不能为空"
            return

        try:
            with rx.session() as session:
                user = session.get(User, user_id)
                if user is None:
                    self.user_error = "用户不存在"
                    return

                # Check duplicate if changing username
                if user.username != username:
                    dup = session.exec(
                        select(User).where(User.username == username)
                    ).first()
                    if dup is not None:
                        self.user_error = f"用户名 '{username}' 已存在"
                        return

                user.username = username
                user.role = role
                user.is_active = bool(is_active)
                if password:
                    user.password_hash = hash_password(password)
                session.add(user)
                session.commit()

            self.close_user_modal()
            self.load_users()

        except Exception as exc:
            self.user_error = f"更新用户失败: {exc}"

    def delete_user(self, user_id: int):
        """Delete a user by ID."""
        if not self.is_admin:
            return

        # Prevent self-deletion
        if user_id == self.current_user.get("id"):
            self.user_error = "不能删除当前登录用户"
            return

        try:
            with rx.session() as session:
                user = session.get(User, user_id)
                if user is not None:
                    session.delete(user)
                    session.commit()
            self.load_users()
        except Exception as exc:
            self.user_error = f"删除用户失败: {exc}"

    def set_user_form(self, field: str, value: Any):
        """Update a single field in *user_form*."""
        self.user_form[field] = value

    def open_user_modal(self, user: Optional[dict] = None):
        """Open the user add/edit modal.

        *user* – existing user dict for editing, or ``None`` for add mode.
        """
        self.user_error = ""
        if user is None:
            self.user_form = {
                "id": None,
                "username": "",
                "password": "",
                "role": "user",
                "is_active": True,
            }
        else:
            self.user_form = {
                "id": user.get("id"),
                "username": user.get("username", ""),
                "password": "",  # don't show existing password
                "role": user.get("role", "user"),
                "is_active": user.get("is_active", True),
            }
        self.show_user_modal = True

    def close_user_modal(self):
        """Close the user modal and clear form state."""
        self.show_user_modal = False
        self.user_form = {}
        self.user_error = ""

    # =====================================================================
    # Booking management
    # =====================================================================

    def load_bookings(self):
        """Load all bookings into *bookings_list*."""
        try:
            with rx.session() as session:
                rows = session.exec(
                    select(Booking).order_by(Booking.created_at.desc())
                ).all()
                self.bookings_list = [_booking_to_dict(r) for r in rows]
        except Exception as exc:
            self.booking_error = f"加载订舱数据失败: {exc}"

    def add_booking(self):
        """Insert a new booking from *booking_form*."""
        self.booking_error = ""

        booking_no = str(self.booking_form.get("booking_no", "")).strip()
        ctn_type = str(self.booking_form.get("ctn_type", "")).strip()
        ctn_qty = str(self.booking_form.get("ctn_qty", "")).strip()

        if not booking_no:
            self.booking_error = "订舱号不能为空"
            return

        try:
            with rx.session() as session:
                booking = Booking(
                    booking_no=booking_no,
                    ctn_type=ctn_type,
                    ctn_qty=ctn_qty,
                )
                session.add(booking)
                session.commit()

            self.close_booking_modal()
            self.load_bookings()

        except Exception as exc:
            self.booking_error = f"添加订舱失败: {exc}"

    def update_booking(self):
        """Update an existing booking from *booking_form*."""
        self.booking_error = ""

        booking_id = self.booking_form.get("id")
        if booking_id is None:
            self.booking_error = "订舱ID不能为空"
            return

        booking_no = str(self.booking_form.get("booking_no", "")).strip()
        ctn_type = str(self.booking_form.get("ctn_type", "")).strip()
        ctn_qty = str(self.booking_form.get("ctn_qty", "")).strip()

        if not booking_no:
            self.booking_error = "订舱号不能为空"
            return

        try:
            with rx.session() as session:
                booking = session.get(Booking, booking_id)
                if booking is None:
                    self.booking_error = "订舱记录不存在"
                    return

                booking.booking_no = booking_no
                booking.ctn_type = ctn_type
                booking.ctn_qty = ctn_qty
                booking.touch_updated()
                session.add(booking)
                session.commit()

            self.close_booking_modal()
            self.load_bookings()

        except Exception as exc:
            self.booking_error = f"更新订舱失败: {exc}"

    def delete_booking(self, booking_id: int):
        """Delete a booking by ID."""
        try:
            with rx.session() as session:
                booking = session.get(Booking, booking_id)
                if booking is not None:
                    session.delete(booking)
                    session.commit()
            self.load_bookings()
        except Exception as exc:
            self.booking_error = f"删除订舱失败: {exc}"

    def import_bookings_from_excel(self, file_data: bytes):
        """Parse Excel *file_data* and insert bookings in bulk.

        Expected columns (header row required):
        *   booking_no  (required)
        *   ctn_type    (optional)
        *   ctn_qty     (optional)
        """
        self.booking_error = ""
        imported = 0
        skipped = 0

        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_data), data_only=True)
            ws = wb.active
            if ws is None:
                self.booking_error = "Excel 文件中没有工作表"
                return

            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                self.booking_error = "Excel 文件为空"
                return

            # Map header names to column indices
            header = [str(c).strip().lower() if c is not None else "" for c in rows[0]]
            col_map = {}
            for expected in ("booking_no", "ctn_type", "ctn_qty"):
                for idx, h in enumerate(header):
                    if h.replace(" ", "_") == expected or h == expected.replace("_", ""):
                        col_map[expected] = idx
                        break

            # If no recognised header, assume column order: booking_no, ctn_type, ctn_qty
            if "booking_no" not in col_map and len(rows[0]) >= 1:
                col_map = {"booking_no": 0, "ctn_type": 1, "ctn_qty": 2}
                data_rows = rows  # no header row
            else:
                data_rows = rows[1:]

            booking_nos: list[str] = []
            new_bookings: list[Booking] = []

            for row in data_rows:
                if not row:
                    continue
                bno_col = col_map.get("booking_no", 0)
                if bno_col >= len(row):
                    continue
                bno = str(row[bno_col]).strip() if row[bno_col] is not None else ""
                if not bno:
                    skipped += 1
                    continue
                booking_nos.append(bno)
                ctn_type_col = col_map.get("ctn_type", 1)
                ctn_qty_col = col_map.get("ctn_qty", 2)
                new_bookings.append(
                    Booking(
                        booking_no=bno,
                        ctn_type=str(row[ctn_type_col]).strip()
                        if ctn_type_col < len(row) and row[ctn_type_col] is not None
                        else "",
                        ctn_qty=str(row[ctn_qty_col]).strip()
                        if ctn_qty_col < len(row) and row[ctn_qty_col] is not None
                        else "",
                    )
                )

            if not new_bookings:
                self.booking_error = "没有找到有效的订舱号"
                return

            with rx.session() as session:
                # Skip duplicates already in DB
                existing = session.exec(
                    select(Booking.booking_no).where(
                        Booking.booking_no.in_(booking_nos)
                    )
                ).all()
                existing_set = set(existing)

                to_insert = [b for b in new_bookings if b.booking_no not in existing_set]
                skipped += len(new_bookings) - len(to_insert)

                for b in to_insert:
                    session.add(b)
                session.commit()
                imported = len(to_insert)

            self.booking_error = f"导入完成: 成功 {imported} 条, 跳过 {skipped} 条"
            self.load_bookings()

        except Exception as exc:
            self.booking_error = f"导入失败: {exc}"

    def export_bookings_to_excel(self) -> bytes:
        """Generate an Excel workbook from *bookings_list* and return the bytes."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Bookings"

        # Header
        headers = [
            "ID",
            "订舱号",
            "箱型",
            "箱量",
            "提单ID",
            "需申报",
            "申报状态",
            "操作状态",
            "查单状态",
            "集装箱行数",
            "申请行数",
            "错误信息",
            "创建时间",
            "更新时间",
        ]
        ws.append(headers)

        # Data rows
        for b in self.bookings_list:
            ws.append([
                b.get("id"),
                b.get("booking_no"),
                b.get("ctn_type"),
                b.get("ctn_qty"),
                b.get("bill_id"),
                "是" if b.get("need_apply") else "否",
                b.get("apply_status"),
                b.get("operate_status"),
                b.get("find_bill_info_status"),
                b.get("find_ctnrs_rows_count"),
                b.get("find_applies_rows_count"),
                b.get("error_msg"),
                b.get("created_at"),
                b.get("updated_at"),
            ])

        # Auto-adjust column widths
        for col in ws.columns:
            max_length = 0
            col_letter = col[0].column_letter
            for cell in col:
                try:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                except Exception:
                    pass
            ws.column_dimensions[col_letter].width = min(max_length + 2, 50)

        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer.read()

    def set_booking_form(self, field: str, value: Any):
        """Update a single field in *booking_form*."""
        self.booking_form[field] = value

    def open_booking_modal(self, booking: Optional[dict] = None):
        """Open the booking add/edit modal.

        *booking* – existing booking dict for editing, or ``None`` for add mode.
        """
        self.booking_error = ""
        if booking is None:
            self.booking_form = {
                "id": None,
                "booking_no": "",
                "ctn_type": "",
                "ctn_qty": "",
            }
        else:
            self.booking_form = {
                "id": booking.get("id"),
                "booking_no": booking.get("booking_no", ""),
                "ctn_type": booking.get("ctn_type", ""),
                "ctn_qty": booking.get("ctn_qty", ""),
            }
        self.show_booking_modal = True

    def close_booking_modal(self):
        """Close the booking modal and clear form state."""
        self.show_booking_modal = False
        self.booking_form = {}
        self.booking_error = ""

    # =====================================================================
    # EPtrade configuration
    # =====================================================================

    def load_etp_configs(self):
        """Load all EPtrade account configurations."""
        try:
            with rx.session() as session:
                rows = session.exec(
                    select(EtpConfig).order_by(EtpConfig.id)
                ).all()
                self.etp_configs = [_etp_config_to_dict(r) for r in rows]
        except Exception as exc:
            # Silently log — UI shows empty list
            print(f"[load_etp_configs] error: {exc}")

    def save_etp_config(self):
        """INSERT or UPDATE an EtpConfig from *etp_form*."""
        username = str(self.etp_form.get("username", "")).strip()
        password = str(self.etp_form.get("password", "")).strip()
        is_active = self.etp_form.get("is_active", True)
        config_id = self.etp_form.get("id")

        if not username or not password:
            return

        try:
            with rx.session() as session:
                if config_id is not None:
                    cfg = session.get(EtpConfig, config_id)
                    if cfg is not None:
                        cfg.username = username
                        cfg.password = password
                        cfg.is_active = bool(is_active)
                        session.add(cfg)
                        session.commit()
                else:
                    cfg = EtpConfig(
                        username=username,
                        password=password,
                        is_active=bool(is_active),
                    )
                    session.add(cfg)
                    session.commit()

            self.etp_form = {}
            self.show_etp_modal = False
            self.load_etp_configs()

        except Exception as exc:
            print(f"[save_etp_config] error: {exc}")

    def delete_etp_config(self, config_id: int):
        """Delete an EtpConfig by ID."""
        try:
            with rx.session() as session:
                cfg = session.get(EtpConfig, config_id)
                if cfg is not None:
                    session.delete(cfg)
                    session.commit()
            self.load_etp_configs()
        except Exception as exc:
            print(f"[delete_etp_config] error: {exc}")

    def switch_active_account(self, config_id: int):
        """Set one account active and deactivate all others."""
        try:
            with rx.session() as session:
                rows = session.exec(select(EtpConfig)).all()
                for cfg in rows:
                    cfg.is_active = cfg.id == config_id
                    session.add(cfg)
                session.commit()
            self.load_etp_configs()
        except Exception as exc:
            print(f"[switch_active_account] error: {exc}")

    # =====================================================================
    # EPtrade login / solver
    # =====================================================================

    async def login_etp(self):
        """Create a *Solver*, attempt login, and update DB + status.

        Runs the blocking *Solver.login()* in a thread so the event loop
        stays responsive.
        """
        self.etp_login_status = ETP_STATUS_LOGGING_IN
        yield

        if not self.current_etp_username or not self.current_etp_password:
            self.etp_login_status = ETP_STATUS_LOGIN_FAILED
            return

        try:
            self.solver = Solver(
                self.current_etp_username, self.current_etp_password
            )
            # Run blocking login in a thread
            success = await asyncio.to_thread(self.solver.login)

            if success:
                self.etp_login_status = ETP_STATUS_LOGGED_IN
                self.last_login_time = _now_str()

                # Persist as active config
                with rx.session() as session:
                    cfg = session.exec(
                        select(EtpConfig).where(
                            EtpConfig.username == self.current_etp_username
                        )
                    ).first()
                    if cfg is not None:
                        cfg.is_active = True
                        cfg.last_login_at = utc_now()
                        session.add(cfg)
                        session.commit()
                    else:
                        # Auto-create a config entry
                        new_cfg = EtpConfig(
                            username=self.current_etp_username,
                            password=self.current_etp_password,
                            is_active=True,
                            last_login_at=utc_now(),
                        )
                        session.add(new_cfg)
                        session.commit()
                    self.load_etp_configs()

                # Start background auto-reconnect watchdog
                if self.auto_reconnect:
                    asyncio.create_task(self._auto_reconnect_loop())
            else:
                self.etp_login_status = ETP_STATUS_LOGIN_FAILED
                self.solver = None

        except Exception as exc:
            self.etp_login_status = ETP_STATUS_LOGIN_FAILED
            self.solver = None
            print(f"[login_etp] error: {exc}")
            traceback.print_exc()

        yield

    def logout_etp(self):
        """Clear the solver instance and reset status."""
        self.solver = None
        self.etp_login_status = ETP_STATUS_NOT_LOGGED_IN
        self.current_etp_username = ""
        self.current_etp_password = ""
        self.last_login_time = ""

    async def check_etp_login(self):
        """Verify solver session is still alive; re-login if configured."""
        if self.solver is None:
            self.etp_login_status = ETP_STATUS_NOT_LOGGED_IN
            return

        try:
            alive = await asyncio.to_thread(self.solver.check_login_status)
            if alive:
                self.etp_login_status = ETP_STATUS_LOGGED_IN
            else:
                self.etp_login_status = ETP_STATUS_NOT_LOGGED_IN
                if self.auto_reconnect and self.current_etp_username:
                    await self.login_etp()
        except Exception as exc:
            self.etp_login_status = ETP_STATUS_LOGIN_FAILED
            print(f"[check_etp_login] error: {exc}")

        yield

    async def _auto_reconnect_loop(self):
        """Background task: periodically check login status every 60 s."""
        while (
            self.auto_reconnect
            and self.solver is not None
            and self.etp_login_status == ETP_STATUS_LOGGED_IN
        ):
            await asyncio.sleep(60)
            try:
                if self.solver is None:
                    break
                alive = await asyncio.to_thread(self.solver.check_login_status)
                if not alive:
                    print("[auto_reconnect] Session expired, re-logging in...")
                    await self.login_etp()
            except Exception as exc:
                print(f"[auto_reconnect] error: {exc}")
                break

    def toggle_auto_reconnect(self):
        """Flip the *auto_reconnect* flag."""
        self.auto_reconnect = not self.auto_reconnect

    def set_etp_credentials(self, username: str, password: str):
        """Set the current EPtrade username / password."""
        self.current_etp_username = username
        self.current_etp_password = password

    # =====================================================================
    # Apply queue
    # =====================================================================

    async def scan_apply_candidates(self):
        """Scan every booking: operate -> findBillInfo -> findCtnrs -> findApplies.

        If all API calls succeed and the container rows list is empty,
        mark the booking as *need_apply = True*.
        Stores intermediate results back to the DB.
        Finally reloads *apply_candidates* (bookings where need_apply=True).
        """
        if self.solver is None or self.etp_login_status != ETP_STATUS_LOGGED_IN:
            self.current_apply_progress = "请先登录 EPtrade"
            return

        self.current_apply_progress = "正在扫描..."
        self.apply_running = True
        yield

        try:
            with rx.session() as session:
                bookings = session.exec(select(Booking)).all()
                total = len(bookings)

                for idx, booking in enumerate(bookings):
                    self.current_apply_progress = (
                        f"扫描中 ({idx + 1}/{total}): {booking.booking_no}"
                    )
                    yield

                    # Step 1: operate.do
                    op_result = await asyncio.to_thread(
                        self.solver.call_operate, booking.booking_no
                    )
                    if not op_result.get("success"):
                        booking.operate_status = "fail"
                        booking.error_msg = op_result.get("error", "operate.do 失败")
                        booking.touch_updated()
                        session.add(booking)
                        session.commit()
                        continue

                    booking.operate_status = "success"
                    bill_id = op_result.get("billId", "")
                    booking.bill_id = bill_id
                    booking.bill_id_internal = bill_id
                    ctn_items = op_result.get("ctnItems", [])

                    if not bill_id:
                        booking.error_msg = "未获取到 billId"
                        booking.touch_updated()
                        session.add(booking)
                        session.commit()
                        continue

                    # Step 2: findBillInfo.do
                    bill_info = await asyncio.to_thread(
                        self.solver.call_find_bill_info,
                        bill_id,
                        booking.booking_no,
                    )
                    booking.find_bill_info_status = (
                        "success" if bill_info else "fail"
                    )

                    # Step 3: findSuccessfulAppliedCtnrs.do
                    ctnrs_result = await asyncio.to_thread(
                        self.solver.call_find_successful_applied_ctnrs,
                        bill_id,
                        booking.booking_no,
                    )
                    rows_count = -1
                    if isinstance(ctnrs_result, dict):
                        rows_data = ctnrs_result.get("rows", ctnrs_result.get("data", []))
                        if isinstance(rows_data, list):
                            rows_count = len(rows_data)
                        booking.find_ctnrs_rows_count = rows_count

                    # Step 4: findApplies.do
                    applies_result = await asyncio.to_thread(
                        self.solver.call_find_applies,
                        bill_id,
                        booking.booking_no,
                    )
                    applies_count = -1
                    if isinstance(applies_result, dict):
                        rows_data = applies_result.get("rows", applies_result.get("data", []))
                        if isinstance(rows_data, list):
                            applies_count = len(rows_data)
                        booking.find_applies_rows_count = applies_count

                    # Decide if apply is needed
                    # Need apply if: ctnrs rows is empty (no successfully applied containers)
                    # AND we have container items from operate.do
                    if rows_count == 0 and ctn_items:
                        booking.need_apply = True
                        booking.apply_status = APPLY_STATUS_PENDING
                        booking.set_apply_items(ctn_items)
                    else:
                        booking.need_apply = False
                        booking.apply_status = APPLY_STATUS_NOT_NEEDED

                    booking.touch_updated()
                    session.add(booking)
                    session.commit()

        except Exception as exc:
            self.current_apply_progress = f"扫描出错: {exc}"
            print(f"[scan_apply_candidates] error: {exc}")
            traceback.print_exc()
        finally:
            self.apply_running = False

        # Reload candidates list
        self._reload_apply_candidates()
        self.current_apply_progress = "扫描完成"
        yield

    def _reload_apply_candidates(self):
        """Load bookings where *need_apply == True* into *apply_candidates*."""
        try:
            with rx.session() as session:
                rows = session.exec(
                    select(Booking)
                    .where(Booking.need_apply == True)
                    .order_by(Booking.created_at.desc())
                ).all()
                self.apply_candidates = [_booking_to_dict(r) for r in rows]
        except Exception as exc:
            print(f"[_reload_apply_candidates] error: {exc}")

    def toggle_candidate(self, booking_id: int):
        """Add or remove a booking ID from *selected_candidates*."""
        if booking_id in self.selected_candidates:
            self.selected_candidates = [
                bid for bid in self.selected_candidates if bid != booking_id
            ]
        else:
            self.selected_candidates = [*self.selected_candidates, booking_id]

    def select_all_candidates(self):
        """Select every visible candidate."""
        self.selected_candidates = [c["id"] for c in self.apply_candidates]

    def deselect_all_candidates(self):
        """Clear all candidate selections."""
        self.selected_candidates = []

    async def run_apply_single(self, booking_id: int):
        """Execute apply for a single booking (add to selection and run)."""
        self.selected_candidates = [booking_id]
        await self.run_apply()

    async def run_apply(self):
        """Execute the apply workflow for all selected candidates.

        Uses a ``ThreadPoolExecutor`` with 3 workers.  Each worker:
        1. Creates an independent requests session from the solver's cookies.
        2. Calls *apply.do* with exponential-backoff retry.
        3. On success: sets apply_status="success", need_apply=False.
        4. On failure: sets apply_status="fail", keeps need_apply=True.
        After all workers finish, successful bookings are removed from the
        candidates list.
        """
        if not self.selected_candidates:
            self.current_apply_progress = "请先选择要申报的订舱"
            return

        if self.solver is None or self.etp_login_status != ETP_STATUS_LOGGED_IN:
            self.current_apply_progress = "请先登录 EPtrade"
            return

        self.apply_running = True
        self.apply_results = []
        self.current_apply_progress = "正在执行申报..."
        yield

        try:
            with rx.session() as session:
                bookings_to_apply = session.exec(
                    select(Booking).where(Booking.id.in_(self.selected_candidates))
                ).all()

            if not bookings_to_apply:
                self.current_apply_progress = "未找到选中的订舱记录"
                self.apply_running = False
                return

            # Build shared cookie snapshot for workers
            cookie_snapshot = dict(self.solver.cookies) if self.solver else {}
            access_token = self.solver.access_token if self.solver else ""
            refresh_token = self.solver.refresh_token if self.solver else ""

            total = len(bookings_to_apply)
            completed = 0
            results_lock = asyncio.Lock()

            def _apply_one_task(booking: Booking) -> dict:
                """Worker function — runs in a thread."""
                # Build independent session from cookie snapshot
                worker_solver = Solver(
                    self.current_etp_username,
                    self.current_etp_password,
                )
                worker_solver.cookies = dict(cookie_snapshot)
                worker_solver.access_token = access_token
                worker_solver.refresh_token = refresh_token
                if access_token:
                    worker_solver.session.headers.update(
                        {"Authorization": f"Bearer {access_token}"}
                    )
                # Restore cookies into the session
                for k, v in cookie_snapshot.items():
                    if v:
                        worker_solver.session.cookies.set(k, v)

                bill_id = booking.bill_id_internal or booking.bill_id
                items = booking.get_apply_items()
                booking_no = booking.booking_no

                last_error = ""
                for attempt, delay in enumerate(APPLY_RETRY_DELAYS):
                    try:
                        result = worker_solver.call_apply(
                            bill_id, items, booking_no
                        )
                        # Determine success from response
                        if isinstance(result, dict):
                            # Check various success indicators
                            if result.get("success") is True:
                                return {
                                    "booking_id": booking.id,
                                    "booking_no": booking_no,
                                    "status": "success",
                                    "message": result.get("message", "申报成功"),
                                    "response": result,
                                }
                            # Some APIs return code 0 for success
                            if result.get("code") == 0:
                                return {
                                    "booking_id": booking.id,
                                    "booking_no": booking_no,
                                    "status": "success",
                                    "message": result.get("message", "申报成功"),
                                    "response": result,
                                }
                            last_error = result.get("error", result.get("message", "未知错误"))
                        else:
                            last_error = str(result)

                    except Exception as exc:
                        last_error = str(exc)

                    if attempt < len(APPLY_RETRY_DELAYS) - 1:
                        time.sleep(delay)

                return {
                    "booking_id": booking.id,
                    "booking_no": booking_no,
                    "status": "fail",
                    "message": f"申报失败 (重试{len(APPLY_RETRY_DELAYS)}次): {last_error}",
                    "response": None,
                }

            async def _track_progress():
                nonlocal completed
                loop = asyncio.get_event_loop()
                with ThreadPoolExecutor(max_workers=APPLY_WORKER_COUNT) as executor:
                    futures = [
                        loop.run_in_executor(executor, _apply_one_task, b)
                        for b in bookings_to_apply
                    ]
                    for coro in asyncio.as_completed(futures):
                        result = await coro
                        async with results_lock:
                            completed += 1
                            self.apply_results.append(result)
                            self.current_apply_progress = (
                                f"申报进度: {completed}/{total} — "
                                f"{result['booking_no']} => {result['status']}"
                            )

            await _track_progress()

            # Persist results to DB
            with rx.session() as session:
                for res in self.apply_results:
                    booking = session.get(Booking, res["booking_id"])
                    if booking is None:
                        continue

                    if res["status"] == "success":
                        booking.apply_status = APPLY_STATUS_SUCCESS
                        booking.need_apply = False
                        booking.apply_response = res.get("message", "")
                        booking.error_msg = ""
                    else:
                        booking.apply_status = APPLY_STATUS_FAIL
                        booking.apply_status = APPLY_STATUS_FAIL
                        booking.error_msg = res.get("message", "")

                    booking.touch_updated()
                    session.add(booking)

                    # Log the apply attempt
                    log = ApplyLog(
                        booking_id=res["booking_id"],
                        booking_no=res["booking_no"],
                        result=res["status"],
                        message=res.get("message", ""),
                    )
                    session.add(log)

                session.commit()

            # Clear selections and reload candidates (successful ones removed)
            self.selected_candidates = []
            self._reload_apply_candidates()

            success_count = sum(1 for r in self.apply_results if r["status"] == "success")
            fail_count = len(self.apply_results) - success_count
            self.current_apply_progress = (
                f"申报完成: 成功 {success_count} 条, 失败 {fail_count} 条"
            )

        except Exception as exc:
            self.current_apply_progress = f"申报执行出错: {exc}"
            print(f"[run_apply] error: {exc}")
            traceback.print_exc()
        finally:
            self.apply_running = False

        yield

    # =====================================================================
    # Navigation / UI
    # =====================================================================

    def navigate_to(self, page: str):
        """Switch the current page."""
        self.current_page = page

    def toggle_sidebar(self):
        """Toggle the left sidebar visibility."""
        self.show_sidebar = not self.show_sidebar

    # =====================================================================
    # Lifecycle
    # =====================================================================

    async def on_load(self):
        """Called when the app loads.  Check auth and load initial data."""
        if not self.is_logged_in:
            return [rx.redirect("/login")]

        # Load data in background
        self.load_bookings()
        self.load_users()
        self.load_etp_configs()
        self._reload_apply_candidates()

        return []
