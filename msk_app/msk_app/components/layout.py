"""Shared layout components for all pages."""

import reflex as rx
from msk_app.state import AppState


def sidebar() -> rx.Component:
    """Collapsible navigation sidebar."""
    return rx.cond(
        AppState.show_sidebar,
        rx.box(
            rx.vstack(
                rx.heading("MSK系统", size="5", color="white"),
                rx.divider(),
                rx.button(
                    rx.icon("layout-dashboard", size=18),
                    " 仪表盘",
                    variant="ghost",
                    on_click=lambda: AppState.navigate_to("dashboard"),
                    width="100%",
                    justify="start",
                    color="white",
                    opacity=rx.cond(AppState.current_page == "dashboard", "1", "0.7"),
                    bg=rx.cond(AppState.current_page == "dashboard", "whiteAlpha.200", "transparent"),
                ),
                rx.button(
                    rx.icon("clipboard-list", size=18),
                    " 提单管理",
                    variant="ghost",
                    on_click=lambda: AppState.navigate_to("bookings"),
                    width="100%",
                    justify="start",
                    color="white",
                    opacity=rx.cond(AppState.current_page == "bookings", "1", "0.7"),
                    bg=rx.cond(AppState.current_page == "bookings", "whiteAlpha.200", "transparent"),
                ),
                rx.button(
                    rx.icon("users", size=18),
                    " 用户管理",
                    variant="ghost",
                    on_click=lambda: AppState.navigate_to("users"),
                    width="100%",
                    justify="start",
                    color="white",
                    opacity=rx.cond(AppState.current_page == "users", "1", "0.7"),
                    bg=rx.cond(AppState.current_page == "users", "whiteAlpha.200", "transparent"),
                ),
                rx.button(
                    rx.icon("settings", size=18),
                    " 亿通配置",
                    variant="ghost",
                    on_click=lambda: AppState.navigate_to("etp_config"),
                    width="100%",
                    justify="start",
                    color="white",
                    opacity=rx.cond(AppState.current_page == "etp_config", "1", "0.7"),
                    bg=rx.cond(AppState.current_page == "etp_config", "whiteAlpha.200", "transparent"),
                ),
                rx.button(
                    rx.icon("play-circle", size=18),
                    " Apply队列",
                    variant="ghost",
                    on_click=lambda: AppState.navigate_to("apply_queue"),
                    width="100%",
                    justify="start",
                    color="white",
                    opacity=rx.cond(AppState.current_page == "apply_queue", "1", "0.7"),
                    bg=rx.cond(AppState.current_page == "apply_queue", "whiteAlpha.200", "transparent"),
                ),
                rx.spacer(),
                rx.divider(),
                rx.hstack(
                    rx.icon("user", size=14, color="gray.400"),
                    rx.text(
                        AppState.current_user.get("username", ""),
                        size="2",
                        color="gray.400",
                    ),
                    spacing="2",
                ),
                rx.button(
                    rx.icon("log-out", size=18),
                    " 退出",
                    variant="ghost",
                    on_click=AppState.logout,
                    width="100%",
                    justify="start",
                    color_scheme="red",
                ),
                width="250px",
                height="100vh",
                bg="gray.900",
                padding="4",
                spacing="2",
                align="start",
            ),
        ),
    )


def page_layout(content: rx.Component) -> rx.Component:
    """Standard page layout with sidebar + content area."""
    return rx.hstack(
        sidebar(),
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.button(
                        rx.icon("panel-left", size=18),
                        variant="ghost",
                        on_click=AppState.toggle_sidebar,
                    ),
                    rx.spacer(),
                ),
                content,
                width="100%",
                spacing="4",
            ),
            flex="1",
            padding="6",
            max_height="100vh",
            overflow_y="auto",
        ),
        width="100%",
        height="100vh",
        spacing="0",
    )
