import logging


def configure_logging(app_env: str) -> None:
    """Configure minimal application logging based on runtime environment."""
    level = logging.DEBUG if app_env.lower() == "development" else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
