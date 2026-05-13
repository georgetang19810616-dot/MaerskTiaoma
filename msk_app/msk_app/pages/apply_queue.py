import reflex as rx
from msk_app.state import AppState
from msk_app.components.layout import page_layout


def status_badge(status: str) -> rx.Component:
    return rx.match(
        status,
        ("pending", rx.badge("待处理", color_scheme="yellow", size="2")),
        ("success", rx.badge("成功", color_scheme="green", size="2")),
        ("fail", rx.badge("失败", color_scheme="red", size="2")),
        ("processing", rx.badge("处理中", color_scheme="blue", size="2")),
        rx.badge(status, color_scheme="gray", size="2"),
    )


def header_section() -> rx.Component:
    return rx.hstack(
        rx.heading("Apply队列", size="6"),
        rx.spacer(),
        rx.hstack(
            rx.button(
                rx.icon("scan-search"),
                " 扫描",
                on_click=AppState.scan_apply_candidates,
                color_scheme="blue",
                loading=AppState.apply_running,
            ),
            rx.button(
                rx.icon("play"),
                " 运行Apply",
                on_click=AppState.run_apply,
                color_scheme="green",
                loading=AppState.apply_running,
                disabled=AppState.selected_candidates.length() == 0,
            ),
            spacing="3",
        ),
        width="100%",
        align="center",
    )


def progress_section() -> rx.Component:
    return rx.cond(
        AppState.apply_running | (AppState.current_apply_progress != ""),
        rx.card(
            rx.vstack(
                rx.hstack(
                    rx.cond(
                        AppState.apply_running,
                        rx.spinner(size="3"),
                        rx.box(),
                    ),
                    rx.text(AppState.current_apply_progress, size="3"),
                    spacing="3",
                    align="center",
                ),
                rx.cond(
                    AppState.apply_running,
                    rx.progress(value=0, width="100%"),
                    rx.box(),
                ),
                width="100%",
                spacing="2",
            ),
            width="100%",
            bg="gray.50",
        ),
    )


def selection_controls() -> rx.Component:
    return rx.hstack(
        rx.button(
            rx.icon("check-square"),
            " 全选",
            size="2",
            variant="outline",
            on_click=AppState.select_all_candidates,
        ),
        rx.button(
            rx.icon("square"),
            " 取消全选",
            size="2",
            variant="outline",
            on_click=AppState.deselect_all_candidates,
        ),
        rx.text(
            f"已选: {AppState.selected_candidates.length()} / {AppState.apply_candidates.length()}",
            size="2",
            color="gray.500",
        ),
        rx.spacer(),
        rx.cond(
            AppState.apply_running,
            rx.badge("运行中", color_scheme="blue", size="2"),
            rx.badge("就绪", color_scheme="green", size="2"),
        ),
        width="100%",
        align="center",
    )


def candidates_table() -> rx.Component:
    return rx.card(
        rx.vstack(
            selection_controls(),
            rx.divider(),
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell(""),
                        rx.table.column_header_cell("Booking No"),
                        rx.table.column_header_cell("箱型"),
                        rx.table.column_header_cell("箱量"),
                        rx.table.column_header_cell("Bill ID"),
                        rx.table.column_header_cell("状态"),
                        rx.table.column_header_cell("操作"),
                    ),
                ),
                rx.table.body(
                    rx.foreach(
                        AppState.apply_candidates,
                        lambda candidate: rx.table.row(
                            rx.table.cell(
                                rx.checkbox(
                                    checked=AppState.selected_candidates.contains(candidate["id"]),
                                    on_change=lambda: AppState.toggle_candidate(candidate["id"]),
                                ),
                            ),
                            rx.table.cell(candidate["booking_no"]),
                            rx.table.cell(candidate["ctn_type"]),
                            rx.table.cell(candidate["ctn_qty"]),
                            rx.table.cell(candidate["bill_id"]),
                            rx.table.cell(status_badge(candidate["apply_status"])),
                            rx.table.cell(
                                rx.cond(
                                    candidate["need_apply"],
                                    rx.button(
                                        rx.icon("play-circle"),
                                        size="1",
                                        variant="ghost",
                                        color_scheme="green",
                                        on_click=lambda: AppState.run_apply_single(candidate["id"]),
                                        disabled=AppState.apply_running,
                                    ),
                                    rx.badge("无需Apply", color_scheme="gray", size="2"),
                                ),
                            ),
                        ),
                    ),
                ),
                width="100%",
            ),
            rx.cond(
                AppState.apply_candidates.length() == 0,
                rx.center(
                    rx.vstack(
                        rx.icon("inbox", size=32, color="gray.400"),
                        rx.text("暂无候选记录", color="gray.500", size="3"),
                        rx.text('点击"扫描"按钮获取待Apply列表', color="gray.400", size="2"),
                    ),
                    padding="12",
                ),
            ),
            spacing="3",
            width="100%",
        ),
        width="100%",
    )


def results_section() -> rx.Component:
    return rx.cond(
        AppState.apply_results.length() > 0,
        rx.card(
            rx.vstack(
                rx.heading("执行结果", size="4"),
                rx.divider(),
                rx.table.root(
                    rx.table.header(
                        rx.table.row(
                            rx.table.column_header_cell("Booking No"),
                            rx.table.column_header_cell("结果"),
                            rx.table.column_header_cell("详情"),
                            rx.table.column_header_cell("时间"),
                        ),
                    ),
                    rx.table.body(
                        rx.foreach(
                            AppState.apply_results,
                            lambda result: rx.table.row(
                                rx.table.cell(result["booking_no"]),
                                rx.table.cell(
                                    rx.cond(
                                        result["success"],
                                        rx.badge("成功", color_scheme="green", size="2"),
                                        rx.badge("失败", color_scheme="red", size="2"),
                                    ),
                                ),
                                rx.table.cell(
                                    rx.text(result["message"], size="2", color="gray.600"),
                                ),
                                rx.table.cell(
                                    rx.text(result["timestamp"], size="2", color="gray.400"),
                                ),
                            ),
                        ),
                    ),
                    width="100%",
                ),
                spacing="3",
                width="100%",
            ),
            width="100%",
        ),
    )


def apply_queue_page() -> rx.Component:
    return rx.cond(
        AppState.is_logged_in,
        page_layout(
            rx.vstack(
                header_section(),
                rx.divider(),
                progress_section(),
                candidates_table(),
                results_section(),
                spacing="4",
                width="100%",
                align="start",
            ),
        ),
        rx.center(
            rx.vstack(
                rx.icon("lock", size=48, color="gray.400"),
                rx.text("请先登录...", size="4", color="gray.500"),
                spacing="4",
            ),
            height="100vh",
        ),
    )
