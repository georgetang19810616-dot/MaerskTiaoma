"""User management page (admin only)."""

import reflex as rx
from msk_app.state import AppState
from msk_app.components.layout import page_layout


def user_form_modal() -> rx.Component:
    """Add/Edit user modal dialog."""
    return rx.dialog.root(
        rx.dialog.trigger(rx.box()),
        rx.dialog.content(
            rx.dialog.title(
                rx.cond(
                    AppState.user_form.get("id") != "",
                    "编辑用户",
                    "添加用户",
                )
            ),
            rx.dialog.description(
                "填写以下信息",
                size="2",
                margin_bottom="4",
            ),
            rx.vstack(
                rx.form.root(
                    rx.vstack(
                        rx.input(
                            placeholder="用户名",
                            value=AppState.user_form.get("username", ""),
                            on_change=lambda val: AppState.set_user_form(
                                "username", val
                            ),
                            width="100%",
                        ),
                        rx.input(
                            placeholder="密码",
                            type="password",
                            value=AppState.user_form.get("password", ""),
                            on_change=lambda val: AppState.set_user_form(
                                "password", val
                            ),
                            width="100%",
                        ),
                        rx.select.root(
                            rx.select.trigger(
                                placeholder="选择角色",
                                width="100%",
                            ),
                            rx.select.content(
                                rx.select.item("admin", value="admin"),
                                rx.select.item("user", value="user"),
                            ),
                            value=AppState.user_form.get("role", "user"),
                            on_change=lambda val: AppState.set_user_form(
                                "role", val
                            ),
                            width="100%",
                        ),
                        rx.hstack(
                            rx.text("启用"),
                            rx.switch(
                                checked=AppState.user_form.get(
                                    "is_active", True
                                ),
                                on_change=lambda val: AppState.set_user_form(
                                    "is_active", val
                                ),
                            ),
                            width="100%",
                            justify="between",
                        ),
                        rx.cond(
                            AppState.user_error != "",
                            rx.text(
                                AppState.user_error,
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
                                    on_click=AppState.close_user_modal,
                                ),
                            ),
                            rx.cond(
                                AppState.user_form.get("id") != "",
                                rx.button(
                                    "保存",
                                    color_scheme="blue",
                                    on_click=AppState.update_user,
                                ),
                                rx.button(
                                    "保存",
                                    color_scheme="blue",
                                    on_click=AppState.add_user,
                                ),
                            ),
                            spacing="3",
                            justify="end",
                            width="100%",
                        ),
                        spacing="3",
                        width="100%",
                    ),
                    width="100%",
                ),
                width="100%",
                spacing="3",
            ),
            max_width="450px",
        ),
        open=AppState.show_user_modal,
        on_open_change=lambda open_val: (
            AppState.close_user_modal() if not open_val else rx.noop
        ),
    )


def delete_user_dialog(user: dict) -> rx.Component:
    """Delete confirmation dialog for a user."""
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
                f"确定要删除用户 \"{user.get('username', '')}\" 吗？此操作不可恢复。",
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
                        on_click=lambda: AppState.delete_user(user.get("id")),
                    ),
                ),
                spacing="3",
                justify="end",
                margin_top="4",
            ),
        ),
    )


def users_table() -> rx.Component:
    """Users data table."""
    return rx.table.root(
        rx.table.header(
            rx.table.row(
                rx.table.column_header_cell("用户名"),
                rx.table.column_header_cell("角色"),
                rx.table.column_header_cell("状态"),
                rx.table.column_header_cell("操作"),
            ),
        ),
        rx.table.body(
            rx.foreach(
                AppState.users_list,
                lambda user: rx.table.row(
                    rx.table.cell(user.get("username", "")),
                    rx.table.cell(
                        rx.badge(
                            user.get("role", "user"),
                            color_scheme=rx.cond(
                                user.get("role") == "admin",
                                "purple",
                                "blue",
                            ),
                            size="1",
                        ),
                    ),
                    rx.table.cell(
                        rx.badge(
                            rx.cond(
                                user.get("is_active", True),
                                "启用",
                                "禁用",
                            ),
                            color_scheme=rx.cond(
                                user.get("is_active", True),
                                "green",
                                "red",
                            ),
                            size="1",
                        ),
                    ),
                    rx.table.cell(
                        rx.hstack(
                            rx.button(
                                rx.icon("pencil", size=16),
                                variant="ghost",
                                size="1",
                                on_click=lambda: AppState.open_user_modal(user),
                            ),
                            delete_user_dialog(user),
                        ),
                    ),
                ),
            ),
        ),
        variant="surface",
        size="3",
        width="100%",
    )


def users_page() -> rx.Component:
    """User management page (admin only)."""
    return rx.cond(
        AppState.is_logged_in,
        rx.cond(
            AppState.is_admin,
            page_layout(
                rx.vstack(
                    # Header
                    rx.hstack(
                        rx.heading("用户管理", size="6"),
                        rx.spacer(),
                        rx.button(
                            rx.icon("plus"),
                            " 添加用户",
                            color_scheme="blue",
                            on_click=lambda: AppState.open_user_modal({}),
                        ),
                        width="100%",
                        align="center",
                    ),
                    rx.divider(),
                    # Error message
                    rx.cond(
                        AppState.user_error != "",
                        rx.callout(
                            AppState.user_error,
                            icon=True,
                            color_scheme="red",
                            width="100%",
                        ),
                        rx.box(),
                    ),
                    # Users table
                    users_table(),
                    # Modal
                    user_form_modal(),
                    spacing="4",
                    width="100%",
                    on_mount=AppState.load_users,
                ),
            ),
            page_layout(
                rx.center(
                    rx.vstack(
                        rx.icon("shield-alert", size=48, color="red.500"),
                        rx.heading("无权访问", size="6", color="red.500"),
                        rx.text("您需要管理员权限才能访问此页面。"),
                        spacing="4",
                    ),
                    height="50vh",
                ),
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
