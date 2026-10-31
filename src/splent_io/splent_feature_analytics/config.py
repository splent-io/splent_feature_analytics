"""analytics feature configuration.

[tool.splent.config_schema] in pyproject.toml declares every ANALYTICS_*
key and its type, and the framework resolves each one into app.config,
typed, right after inject_config: the default, the product's
[tool.splent.config], then the environment. tracking.check_settings then
refuses what no product means.
"""


def inject_config(app):
    """Nothing to derive: the framework resolves every declared key."""
