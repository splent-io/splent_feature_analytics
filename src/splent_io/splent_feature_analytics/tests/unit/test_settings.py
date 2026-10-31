"""check_settings and the excluded paths, with no app of the product."""

import logging
import tomllib
from pathlib import Path

import pytest
from flask import Flask

from splent_io.splent_feature_analytics import config
from splent_io.splent_feature_analytics.tracking import (
    AnalyticsSettingsError,
    check_settings,
    csp_sources,
    excluded,
    script_host,
)

schema = pytest.importorskip("splent_framework.params.schema")
runtime = pytest.importorskip("splent_framework.params.runtime")

PYPROJECT = Path(__file__).resolve().parents[5] / "pyproject.toml"


@pytest.fixture
def declared():
    if not PYPROJECT.is_file():
        pytest.skip("an installed package ships no pyproject.toml")
    with open(PYPROJECT, "rb") as handle:
        return schema.read_pyproject("splent_feature_analytics", tomllib.load(handle))


@pytest.fixture
def app(declared, monkeypatch):
    """An app with the ANALYTICS_* defaults, resolved as the boot does."""
    for key in declared.params:
        monkeypatch.delenv(key, raising=False)
    app = Flask(__name__)
    app.config.update(TESTING=True)
    registry = runtime.ParamRegistry()
    registry.add(declared)
    app.extensions[runtime.PARAMS_KEY] = registry
    config.inject_config(app)
    runtime.resolve_feature(app, "splent_io.splent_feature_analytics")
    return app


def _production(app):
    app.config.update(TESTING=False, DEBUG=False)
    return app


@pytest.mark.parametrize(
    "path, out",
    [
        ("/api", True),
        ("/api/v1/datasets", True),
        ("/apidocs", False),
        ("/reset/abc", True),
        ("/admin", True),
        ("/", False),
        ("/datasets/12", False),
        ("/legal/accept", True),
        ("/legal/privacy", False),
    ],
)
def test_a_path_is_excluded_with_everything_under_it(declared, path, out):
    assert excluded(path, declared.params["ANALYTICS_EXCLUDED_PATHS"].default) is out


def test_a_prefix_written_with_a_slash_or_without_is_the_same():
    assert excluded("/team/ada", ["team/"])
    assert not excluded("/anything", ["/"])


def test_nothing_set_counts_nothing_and_says_so(app, caplog):
    with caplog.at_level(logging.INFO):
        check_settings(app)
    assert "nothing is counted" in caplog.text


def test_a_matomo_site_is_a_number(app):
    app.config.update(
        ANALYTICS_PROVIDER="matomo",
        ANALYTICS_SCRIPT_URL="https://matomo.example.org/matomo.js",
        ANALYTICS_SITE_ID="uvlhub.io",
    )
    with pytest.raises(AnalyticsSettingsError, match="numbers its sites"):
        check_settings(app)


def test_in_production_a_script_over_http_is_refused(app):
    app.config.update(
        ANALYTICS_SCRIPT_URL="http://plausible.io/js/script.js",
        ANALYTICS_SITE_ID="hub.org",
    )
    check_settings(app)
    with pytest.raises(AnalyticsSettingsError, match="https"):
        check_settings(_production(app))


def test_half_set_up_stops_production_and_warns_elsewhere(app, caplog):
    app.config.update(ANALYTICS_SCRIPT_URL="https://plausible.io/js/script.js")
    with caplog.at_level(logging.WARNING):
        check_settings(app)
    assert "ANALYTICS_SITE_ID is empty" in caplog.text
    with pytest.raises(AnalyticsSettingsError, match="ANALYTICS_SITE_ID"):
        check_settings(_production(app))


def test_a_policy_that_would_block_the_script_is_said(app, caplog):
    app.config.update(
        ANALYTICS_SCRIPT_URL="https://plausible.io/js/script.js",
        ANALYTICS_SITE_ID="hub.org",
        SPLENT_CONTENT_SECURITY_POLICY="script-src 'self'",
    )
    with caplog.at_level(logging.WARNING):
        check_settings(app)
    assert "does not name plausible.io" in caplog.text

    caplog.clear()
    app.config["SPLENT_CONTENT_SECURITY_POLICY"] = (
        "script-src 'self' https://plausible.io"
    )
    with caplog.at_level(logging.WARNING):
        check_settings(app)
    assert caplog.text == ""


def test_a_script_of_the_site_itself_has_no_host(app):
    app.config["ANALYTICS_SCRIPT_URL"] = "/js/script.js"
    assert script_host(app) == ""


def test_the_provider_is_declared_to_legal_when_the_product_has_it(app, monkeypatch):
    import sys
    from types import ModuleType

    from splent_io.splent_feature_analytics.tracking import declare_to_legal

    declared = {}
    legal = ModuleType("splent_io.splent_feature_legal.registry")
    legal.register_third_party = lambda key, name, **kw: declared.update(
        key=key, name=name, **kw
    )
    monkeypatch.setitem(sys.modules, "splent_io.splent_feature_legal.registry", legal)
    app.config.update(
        ANALYTICS_SCRIPT_URL="https://plausible.io/js/script.js",
        ANALYTICS_SITE_ID="hub.org",
    )

    declare_to_legal(app)

    assert (declared["key"], declared["name"]) == ("analytics", "Plausible Analytics")
    assert declared["hosts"] == ["plausible.io"]
    assert declared["privacy_url"] == "https://plausible.io/data-policy"


def test_without_legal_nothing_is_declared(app):
    from splent_io.splent_feature_analytics.tracking import declare_to_legal

    app.config.update(
        ANALYTICS_SCRIPT_URL="https://plausible.io/js/script.js",
        ANALYTICS_SITE_ID="hub.org",
    )
    declare_to_legal(app)


def test_the_page_policy_is_asked_for_the_providers_origin(app):
    """An enforced Content-Security-Policy runs the script by its nonce, and
    lets what it adds and what it sends reach only the hosts it names."""
    assert csp_sources(app) == {}
    app.config.update(
        ANALYTICS_SCRIPT_URL="https://stats.example.org/js/script.js",
        ANALYTICS_SITE_ID="example.org",
    )
    origin = ["https://stats.example.org"]
    assert csp_sources(app) == {
        "script-src": origin,
        "connect-src": origin,
        "img-src": origin,
    }
    app.config["ANALYTICS_SCRIPT_URL"] = "/stats/script.js"
    assert csp_sources(app) == {}
