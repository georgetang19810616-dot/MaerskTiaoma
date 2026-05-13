import reflex as rx

config = rx.Config(
    app_name="msk_app",
    frontend_path="/msk",
    backend_host="0.0.0.0",
    backend_port=8000,
    frontend_port=3000,
    telemetry_enabled=False,
)
