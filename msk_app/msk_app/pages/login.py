import reflex as rx
from msk_app.state import AppState


def login_page() -> rx.Component:
    """Login page with centered card layout."""
    return rx.center(
        rx.cond(
            AppState.is_logged_in,
            rx.redirect("/dashboard"),
            rx.card(
                rx.vstack(
                    rx.heading("MSK 提单管理系统", size="7"),
                    rx.text("请登录", color="gray.500"),
                    rx.input(
                        placeholder="用户名",
                        value=AppState.login_username,
                        on_change=AppState.set_login_username,
                        size="3",
                    ),
                    rx.input(
                        placeholder="密码",
                        type="password",
                        value=AppState.login_password,
                        on_change=AppState.set_login_password,
                        size="3",
                    ),
                    rx.cond(
                        AppState.login_error != "",
                        rx.text(AppState.login_error, color="red.500"),
                    ),
                    rx.button(
                        "登录",
                        on_click=AppState.login,
                        width="100%",
                        size="3",
                    ),
                    spacing="4",
                    width="100%",
                ),
                width="400px",
                padding="6",
            ),
        ),
        height="100vh",
    )
