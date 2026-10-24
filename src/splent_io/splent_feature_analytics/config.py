"""analytics feature configuration.

Reads the ANALYTICS_* variables into app.config, with the defaults of
[tool.splent.config] in pyproject.toml. [tool.splent.config_schema] there
declares each one's type, and the framework resolves them right after
inject_config. tracking.check_settings then refuses what no product means.

To regenerate from source code: splent feature:inject-config splent_feature_analytics
"""

import os

#: The paths never counted, when the product says nothing.
EXCLUDED_PATHS = [
    "/admin",
    "/account",
    "/login",
    "/logout",
    "/signup",
    "/reset",
    "/confirmemail",
    "/confirm_email_change",
    "/confirm_user",
    "/developer",
    "/api",
    "/orcid",
    "/github",
    "/legal/accept",
]


def _list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if raw is None:
        return list(default)
    return [part.strip() for part in raw.split(",") if part.strip()]


def inject_config(app):
    # setdefault: respect anything the product/.env already set; only fill gaps.
    app.config.setdefault(
        "ANALYTICS_PROVIDER", os.getenv("ANALYTICS_PROVIDER", "plausible")
    )
    app.config.setdefault("ANALYTICS_SCRIPT_URL", os.getenv("ANALYTICS_SCRIPT_URL", ""))
    app.config.setdefault("ANALYTICS_SITE_ID", os.getenv("ANALYTICS_SITE_ID", ""))
    app.config.setdefault(
        "ANALYTICS_EXCLUDED_PATHS", _list("ANALYTICS_EXCLUDED_PATHS", EXCLUDED_PATHS)
    )
    app.config.setdefault(
        "ANALYTICS_SIGNED_IN",
        (os.getenv("ANALYTICS_SIGNED_IN") or "false").strip().lower()
        in ("1", "true", "yes", "on"),
    )
