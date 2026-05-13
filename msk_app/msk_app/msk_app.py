import reflex as rx
from msk_app.models import init_db
from msk_app.state import AppState

# Import all page modules (they register themselves)
from msk_app.pages import login, dashboard, bookings, users, etp_config_page, apply_queue

init_db()

app = rx.App(
    theme=rx.theme(
        appearance="light",
        has_background=True,
        radius="medium",
        accent_color="blue",
    ),
)

# Add pages
app.add_page(login.login_page, route="/", on_load=AppState.on_load)
app.add_page(dashboard.dashboard_page, route="/dashboard", on_load=AppState.on_load)
app.add_page(bookings.bookings_page, route="/bookings", on_load=AppState.on_load)
app.add_page(users.users_page, route="/users", on_load=AppState.on_load)
app.add_page(etp_config_page.etp_config_page, route="/etp-config", on_load=AppState.on_load)
app.add_page(apply_queue.apply_queue_page, route="/apply-queue", on_load=AppState.on_load)
