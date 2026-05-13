"""Booking management page."""

import reflex as rx
from msk_app.state import AppState
from msk_app.components.layout import page_layout


def booking_form_modal() -> rx.Component:
    """Add/Edit booking modal dialog."""
    return rx.dialog.root(
        rx.dialog.trigger(rx.box()),
        rx.dialog.content(
            rx.dialog.title(
                rx.cond(
                    AppState.booking_form.get("id") != "",
                    "编辑提单",
                    "添加提单",
                )
            ),
            rx.dialog.description(
                "填写提单信息",
                size="2",
                margin_bottom="4",
            ),
            rx.vstack(
                rx.input(
                    placeholder="提单号 (Booking No.)",
                    value=AppState.booking_form.get("booking_no", ""),
                    on_change=lambda val: AppState.set_booking_form(
                        "booking_no", val
                    ),
                    width="100%",
                ),
                rx.select.root(
                    rx.select.trigger(
                        placeholder="箱型",
                        width="100%",
                    ),
                    rx.select.content(
                        rx.select.item("20GP", value="20GP"),
                        rx.select.item("40GP", value="40GP"),
                        rx.select.item("40HIGH", value="40HIGH"),
                        rx.select.item("45HQ", value="45HQ"),
                    ),
                    value=AppState.booking_form.get("ctn_type", ""),
                    on_change=lambda val: AppState.set_booking_form(
                        "ctn_type", val
                    ),
                    width="100%",
                ),
                rx.input(
                    placeholder="箱量",
                    type="number",
                    value=AppState.booking_form.get("ctn_qty", ""),
                    on_change=lambda val: AppState.set_booking_form(
                        "ctn_qty", val
                    ),
                    width="100%",
                ),
                rx.input(
                    placeholder="Bill ID",
                    value=AppState.booking_form.get("bill_id", ""),
                    on_change=lambda val: AppState.set_booking_form(
                        "bill_id", val
                    ),
                    width="100%",
                ),
                rx.hstack(
                    rx.text("需要Apply"),
                    rx.switch(
                        checked=AppState.booking_form.get("need_apply", False),
                        on_change=lambda val: AppState.set_booking_form(
                            "need_apply", val
                        ),
                    ),
                    width="100%",
                    justify="between",
                ),
                rx.cond(
                    AppState.booking_error != "",
                    rx.text(
                        AppState.booking_error,
                        color="red.500",
                        size="2",
                    ),
                    rx.box(),
                ),
                rx.hstack(
                    rx.dialog.close(
                        rx.button(
                            "取消",
                            variant="soft",
                            color_scheme="gray",
                            on_click=AppState.close_booking_modal,
                        ),
                    ),
                    rx.cond(
                        AppState.booking_form.get("id") != "",
                        rx.button(
                            "保存",
                            color_scheme="blue",
                            on_click=AppState.update_booking,
                        ),
                        rx.button(
                            "保存",
                            color_scheme="blue",
                            on_click=AppState.add_booking,
                        ),
                    ),
                    spacing="3",
                    justify="end",
                    width="100%",
                ),
                spacing="3",
                width="100%",
            ),
            max_width="450px",
        ),
        open=AppState.show_booking_modal,
        on_open_change=lambda open_val: (
            AppState.close_booking_modal() if not open_val else rx.noop
        ),
    )


def delete_booking_dialog(booking: dict) -> rx.Component:
    """Delete confirmation dialog for a booking."""
    return rx.alert_dialog.root(
        rx.alert_dialog.trigger(
            rx.button(
                rx.icon("trash-2", size=16),
                color_scheme="red",
                variant="ghost",
                size="1",
            ),
        ),
        rx.alert_dialog.content(
            rx.alert_dialog.title("确认删除"),
            rx.alert_dialog.description(
                f"确定要删除提单 \"{booking.get('booking_no', '')}\" 吗？此操作不可恢复。",
                size="2",
            ),
            rx.flex(
                rx.alert_dialog.cancel(
                    rx.button("取消", variant="soft", color_scheme="gray"),
                ),
                rx.alert_dialog.action(
                    rx.button(
                        "删除",
                        color_scheme="red",
                        on_click=lambda: AppState.delete_booking(
                            booking.get("id")
                        ),
                    ),
                ),
                spacing="3",
                justify="end",
                margin_top="4",
            ),
        ),
    )


def apply_status_badge(status: str) -> rx.Component:
    """Render apply status badge with appropriate color."""
    return rx.badge(
        status,
        color_scheme=rx.match(
            status,
            ("success", "green"),
            ("pending", "yellow"),
            ("failed", "red"),
            ("processing", "blue"),
            "gray",
        ),
        size="1",
    )


def bookings_table() -> rx.Component:
    """Bookings data table."""
    return rx.table.root(
        rx.table.header(
            rx.table.row(
                rx.table.column_header_cell("提单号"),
                rx.table.column_header_cell("箱型"),
                rx.table.column_header_cell("箱量"),
                rx.table.column_header_cell("Bill ID"),
                rx.table.column_header_cell("需Apply"),
                rx.table.column_header_cell("Apply状态"),
                rx.table.column_header_cell("创建时间"),
                rx.table.column_header_cell("操作"),
            ),
        ),
        rx.table.body(
            rx.foreach(
                AppState.bookings_list,
                lambda booking: rx.table.row(
                    rx.table.cell(
                        rx.text(
                            booking.get("booking_no", ""),
                            weight="medium",
                        ),
                    ),
                    rx.table.cell(
                        rx.badge(
                            booking.get("ctn_type", ""),
                            color_scheme="blue",
                            size="1",
                        ),
                    ),
                    rx.table.cell(booking.get("ctn_qty", "")),
                    rx.table.cell(booking.get("bill_id", "")),
                    rx.table.cell(
                        rx.cond(
                            booking.get("need_apply", False),
                            rx.icon("check", size=16, color="green.500"),
                            rx.icon("x", size=16, color="gray.400"),
                        ),
                    ),
                    rx.table.cell(
                        apply_status_badge(
                            booking.get("apply_status", "unknown")
                        ),
                    ),
                    rx.table.cell(
                        booking.get("created_at", ""),
                    ),
                    rx.table.cell(
                        rx.hstack(
                            rx.button(
                                rx.icon("pencil", size=16),
                                variant="ghost",
                                size="1",
                                on_click=lambda: AppState.open_booking_modal(
                                    booking
                                ),
                            ),
                            delete_booking_dialog(booking),
                        ),
                    ),
                ),
            ),
        ),
        variant="surface",
        size="3",
        width="100%",
    )


def bookings_page() -> rx.Component:
    """Booking management page."""
    return rx.cond(
        AppState.is_logged_in,
        page_layout(
            rx.vstack(
                # Header row with title and action buttons
                rx.hstack(
                    rx.heading("提单管理", size="6"),
                    rx.spacer(),
                    # Excel export button
                    rx.button(
                        rx.icon("download"),
                        " 导出Excel",
                        color_scheme="green",
                        variant="soft",
                        on_click=AppState.export_bookings_to_excel(),
                    ),
                    # Excel import upload
                    rx.upload(
                        rx.vstack(
                            rx.button(
                                rx.icon("upload"),
                                " 导入Excel",
                                color_scheme="purple",
                                variant="soft",
                            ),
                        ),
                        id="booking_excel_upload",
                        accept={
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [
                                ".xlsx"
                            ],
                            "application/vnd.ms-excel": [".xls"],
                        },
                        max_files=1,
                        on_drop=AppState.import_bookings_from_excel(
                            rx.upload_files(upload_id="booking_excel_upload")
                        ),
                        border="none",
                        padding="0",
                    ),
                    # Add booking button
                    rx.button(
                        rx.icon("plus"),
                        " 添加提单",
                        color_scheme="blue",
                        on_click=lambda: AppState.open_booking_modal({}),
                    ),
                    width="100%",
                    align="center",
                    spacing="3",
                ),
                rx.divider(),
                # Search / Filter row
                rx.hstack(
                    rx.input(
                        rx.input.slot(rx.icon("search", size=16)),
                        placeholder="按提单号搜索...",
                        width="300px",
                    ),
                    rx.spacer(),
                    width="100%",
                ),
                # Error message
                rx.cond(
                    AppState.booking_error != "",
                    rx.callout(
                        AppState.booking_error,
                        icon=True,
                        color_scheme="red",
                        width="100%",
                    ),
                    rx.box(),
                ),
                # Bookings table
                bookings_table(),
                # Modal
                booking_form_modal(),
                spacing="4",
                width="100%",
                on_mount=AppState.load_bookings,
            ),
        ),
        rx.center(
            rx.vstack(
                rx.icon("lock", size=48, color="gray.400"),
                rx.text("请先登录...", size="4"),
                spacing="4",
            ),
            height="100vh",
        ),
    )
