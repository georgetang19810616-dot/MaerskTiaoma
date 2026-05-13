import reflex as rx
from msk_app.state import AppState
from msk_app.components.layout import page_layout


def status_badge() -> rx.Component:
    return rx.match(
        AppState.etp_login_status,
        ("已登录", rx.badge("已登录", color_scheme="green", size="3")),
        ("登录中", rx.badge("登录中", color_scheme="yellow", size="3")),
        ("未登录", rx.badge("未登录", color_scheme="gray", size="3")),
        ("登录失败", rx.badge("登录失败", color_scheme="red", size="3")),
        rx.badge(AppState.etp_login_status, color_scheme="gray", size="3"),
    )


def login_status_card() -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.hstack(
                rx.heading("登录状态", size="4"),
                status_badge(),
                spacing="4",
                align="center",
            ),
            rx.divider(),
            rx.hstack(
                rx.text("上次登录:", size="3", color="gray.500"),
                rx.text(
                    rx.cond(
                        AppState.last_login_time != "",
                        AppState.last_login_time,
                        "从未登录",
                    ),
                    size="3",
                ),
                spacing="2",
            ),
            rx.hstack(
                rx.text("自动重连:", size="3", color="gray.500"),
                rx.switch(
                    checked=AppState.auto_reconnect,
                    on_change=lambda _: AppState.toggle_auto_reconnect(),
                ),
                spacing="2",
                align="center",
            ),
            spacing="3",
            align="start",
            width="100%",
        ),
        width="100%",
    )


def login_form() -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.heading("亿通登录", size="4"),
            rx.divider(),
            rx.hstack(
                rx.text("用户名:", width="80px", size="3"),
                rx.input(
                    placeholder="请输入亿通用户名",
                    value=AppState.current_etp_username,
                    on_change=lambda v: AppState.set_etp_credentials(v, AppState.current_etp_password),
                    width="100%",
                ),
                spacing="2",
                width="100%",
            ),
            rx.hstack(
                rx.text("密码:", width="80px", size="3"),
                rx.input(
                    placeholder="请输入亿通密码",
                    type_="password",
                    value=AppState.current_etp_password,
                    on_change=lambda v: AppState.set_etp_credentials(AppState.current_etp_username, v),
                    width="100%",
                ),
                spacing="2",
                width="100%",
            ),
            rx.hstack(
                rx.button(
                    rx.icon("log-in"),
                    " 登录",
                    on_click=AppState.login_etp,
                    color_scheme="blue",
                    loading=AppState.etp_login_status == "登录中",
                ),
                rx.button(
                    rx.icon("log-out"),
                    " 退出",
                    on_click=AppState.logout_etp,
                    variant="outline",
                    color_scheme="red",
                ),
                spacing="4",
            ),
            spacing="3",
            align="start",
            width="100%",
        ),
        width="100%",
    )


def account_table() -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.hstack(
                rx.heading("账号管理", size="4"),
                rx.spacer(),
                rx.button(
                    rx.icon("plus"),
                    " 添加账号",
                    on_click=lambda: AppState.set_show_etp_modal(True),
                    color_scheme="blue",
                ),
                width="100%",
            ),
            rx.divider(),
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("用户名"),
                        rx.table.column_header_cell("状态"),
                        rx.table.column_header_cell("上次登录"),
                        rx.table.column_header_cell("操作"),
                    ),
                ),
                rx.table.body(
                    rx.foreach(
                        AppState.etp_configs,
                        lambda config: rx.table.row(
                            rx.table.cell(config["username"]),
                            rx.table.cell(
                                rx.cond(
                                    config["is_active"],
                                    rx.badge("活跃", color_scheme="green"),
                                    rx.badge("未激活", color_scheme="gray"),
                                ),
                            ),
                            rx.table.cell(
                                rx.cond(
                                    config["last_login_at"] != "",
                                    config["last_login_at"],
                                    "-",
                                ),
                            ),
                            rx.table.cell(
                                rx.hstack(
                                    rx.button(
                                        rx.icon("check-circle"),
                                        size="1",
                                        variant="ghost",
                                        color_scheme="green",
                                        on_click=lambda: AppState.switch_active_account(config["id"]),
                                        disabled=config["is_active"],
                                    ),
                                    rx.button(
                                        rx.icon("trash-2"),
                                        size="1",
                                        variant="ghost",
                                        color_scheme="red",
                                        on_click=lambda: AppState.delete_etp_config(config["id"]),
                                    ),
                                    spacing="1",
                                ),
                            ),
                        ),
                    ),
                ),
                width="100%",
            ),
            rx.cond(
                AppState.etp_configs.length() == 0,
                rx.center(
                    rx.text("暂无账号配置", color="gray.500", size="3"),
                    padding="8",
                ),
            ),
            spacing="3",
            align="start",
            width="100%",
        ),
        width="100%",
    )


def add_account_modal() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.trigger(rx.box()),
        open=AppState.show_etp_modal,
        on_open_change=lambda open: AppState.set_show_etp_modal(open),
    )


def etp_config_page() -> rx.Component:
    return rx.cond(
        AppState.is_logged_in,
        page_layout(
            rx.vstack(
                rx.heading("亿通配置", size="6"),
                rx.divider(),
                login_status_card(),
                login_form(),
                account_table(),
                rx.dialog.root(
                    rx.dialog.trigger(rx.box()),
                    open=AppState.show_etp_modal,
                    on_open_change=lambda open: AppState.set_show_etp_modal(open),
                ),
                spacing="4",
                width="100%",
                max_width="800px",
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
