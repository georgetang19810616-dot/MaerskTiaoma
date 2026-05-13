import reflex as rx
from msk_app.state import AppState
from msk_app.components.layout import page_layout


# ---------------------------------------------------------------------------
# Dashboard-local computed stats (extend AppState via inheritance)
# ---------------------------------------------------------------------------
class DashboardState(AppState):
    """Dashboard page state with computed statistics."""

    @rx.var
    def apply_success_count(self) -> int:
        return len(
            [b for b in self.bookings_list if b.get("apply_status") == "success"]
        )

    @rx.var
    def apply_fail_count(self) -> int:
        return len(
            [b for b in self.bookings_list if b.get("apply_status") == "fail"]
        )

    @rx.var
    def etp_status_color(self) -> str:
        """Return a badge color based on ETP login status."""
        status = self.etp_login_status
        if status == "已登录":
            return "green"
        elif status == "登录中":
            return "yellow"
        elif status == "登录失败":
            return "red"
        else:
            return "gray"

    @rx.var
    def recent_bookings(self) -> list[dict]:
        """Return the last 5 bookings sorted by creation time (newest first)."""
        sorted_bk = sorted(
            self.bookings_list,
            key=lambda b: b.get("created_at", ""),
            reverse=True,
        )
        return sorted_bk[:5]


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
def stat_card(label: str, value: rx.Var | str, color: str, icon_name: str) -> rx.Component:
    return rx.card(
        rx.hstack(
            rx.icon(icon_name, size=32, color=color),
            rx.vstack(
                rx.heading(value, size="8", color=color),
                rx.text(label, size="2", color="gray.500"),
                align="end",
            ),
            justify="between",
            width="100%",
        ),
        width="100%",
    )


# ---------------------------------------------------------------------------
# Dashboard page
# ---------------------------------------------------------------------------
def dashboard_page() -> rx.Component:
    return rx.cond(
        DashboardState.is_logged_in,
        page_layout(
            rx.vstack(
                # ---------- Header ----------
                rx.heading(
                    f"欢迎, {DashboardState.current_user.get('username', '用户')}",
                    size="7",
                ),
                rx.text("MSK 提单管理系统 - 仪表盘", color="gray.500"),
                rx.divider(),

                # ---------- Statistics cards ----------
                rx.grid(
                    stat_card(
                        "总提单数",
                        str(len(DashboardState.bookings_list)),
                        "blue",
                        "clipboard-list",
                    ),
                    stat_card(
                        "待Apply",
                        str(len(DashboardState.apply_candidates)),
                        "orange",
                        "clock",
                    ),
                    stat_card(
                        "Apply成功",
                        DashboardState.apply_success_count,
                        "green",
                        "check-circle",
                    ),
                    stat_card(
                        "Apply失败",
                        DashboardState.apply_fail_count,
                        "red",
                        "x-circle",
                    ),
                    template_columns="repeat(4, 1fr)",
                    gap="4",
                    width="100%",
                ),

                # ---------- ETP status + Quick actions ----------
                rx.hstack(
                    # ETP status card
                    rx.card(
                        rx.vstack(
                            rx.hstack(
                                rx.icon("settings", size=24, color="purple"),
                                rx.heading("亿通平台状态", size="5"),
                                spacing="2",
                            ),
                            rx.hstack(
                                rx.text("登录状态:", size="3"),
                                rx.badge(
                                    DashboardState.etp_login_status,
                                    color_scheme=DashboardState.etp_status_color,
                                    size="2",
                                ),
                                spacing="2",
                            ),
                            rx.cond(
                                DashboardState.apply_running,
                                rx.hstack(
                                    rx.spinner(size="2"),
                                    rx.text("Apply 运行中...", size="2", color="orange"),
                                    spacing="2",
                                ),
                                rx.text("Apply 未运行", size="2", color="gray.500"),
                            ),
                            rx.button(
                                rx.icon("play-circle"),
                                " 前往Apply队列",
                                color_scheme="purple",
                                on_click=lambda: DashboardState.navigate_to(
                                    "apply_queue"
                                ),
                                width="100%",
                            ),
                            spacing="3",
                            align="start",
                            width="100%",
                        ),
                        width="100%",
                    ),
                    # Quick actions card
                    rx.card(
                        rx.vstack(
                            rx.hstack(
                                rx.icon("zap", size=24, color="amber"),
                                rx.heading("快捷操作", size="5"),
                                spacing="2",
                            ),
                            rx.button(
                                rx.icon("clipboard-list"),
                                " 提单管理",
                                color_scheme="blue",
                                variant="soft",
                                on_click=lambda: DashboardState.navigate_to(
                                    "bookings"
                                ),
                                width="100%",
                            ),
                            rx.button(
                                rx.icon("play-circle"),
                                " Apply队列",
                                color_scheme="green",
                                variant="soft",
                                on_click=lambda: DashboardState.navigate_to(
                                    "apply_queue"
                                ),
                                width="100%",
                            ),
                            rx.button(
                                rx.icon("settings"),
                                " 亿通配置",
                                color_scheme="gray",
                                variant="soft",
                                on_click=lambda: DashboardState.navigate_to(
                                    "etp_config"
                                ),
                                width="100%",
                            ),
                            spacing="2",
                            align="start",
                            width="100%",
                        ),
                        width="100%",
                    ),
                    width="100%",
                    gap="4",
                ),

                # ---------- Recent bookings table ----------
                rx.card(
                    rx.vstack(
                        rx.hstack(
                            rx.icon("history", size=24, color="teal"),
                            rx.heading("最近提单", size="5"),
                            rx.spacer(),
                            rx.button(
                                rx.icon("clipboard-list"),
                                "查看全部",
                                size="2",
                                variant="ghost",
                                on_click=lambda: DashboardState.navigate_to(
                                    "bookings"
                                ),
                            ),
                            width="100%",
                        ),
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("提单号"),
                                    rx.table.column_header_cell("船名"),
                                    rx.table.column_header_cell("航线"),
                                    rx.table.column_header_cell("Apply状态"),
                                    rx.table.column_header_cell("创建时间"),
                                )
                            ),
                            rx.table.body(
                                rx.foreach(
                                    DashboardState.recent_bookings,
                                    lambda booking: rx.table.row(
                                        rx.table.cell(
                                            booking.get("booking_no", "N/A")
                                        ),
                                        rx.table.cell(
                                            booking.get("vessel_name", "N/A")
                                        ),
                                        rx.table.cell(
                                            booking.get("service_route", "N/A")
                                        ),
                                        rx.table.cell(
                                            rx.badge(
                                                booking.get(
                                                    "apply_status", "未申请"
                                                ),
                                                color_scheme=rx.cond(
                                                    booking.get("apply_status", "")
                                                    == "success",
                                                    "green",
                                                    rx.cond(
                                                        booking.get(
                                                            "apply_status", ""
                                                        )
                                                        == "fail",
                                                        "red",
                                                        rx.cond(
                                                            booking.get(
                                                                "apply_status", ""
                                                            )
                                                            == "pending",
                                                            "orange",
                                                            "gray",
                                                        ),
                                                    ),
                                                ),
                                                size="1",
                                            )
                                        ),
                                        rx.table.cell(
                                            booking.get("created_at", "N/A")
                                        ),
                                    ),
                                )
                            ),
                            width="100%",
                        ),
                        spacing="3",
                        width="100%",
                    ),
                    width="100%",
                ),

                spacing="4",
                width="100%",
            )
        ),
        # Not logged in fallback
        rx.center(
            rx.vstack(
                rx.icon("lock", size=48, color="gray.400"),
                rx.heading("请先登录", size="6", color="gray.500"),
                rx.text("您需要登录后才能访问仪表盘", color="gray.400"),
                spacing="3",
                padding="10",
            ),
            height="100vh",
        ),
    )
