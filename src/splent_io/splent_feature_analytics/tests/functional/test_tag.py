"""The tag on the pages that are counted, with the request's nonce, and
never on the excluded paths, the pages of a signed-in account or a page
that holds a token."""

import pytest
from flask import render_template_string
from flask_login import login_user

from splent_framework.db import db
from splent_framework.managers.security_headers_manager import csp_nonce
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.tokens import keep_token_private

PAGE = "<main>page</main>{{ render_template_hooks('layout.scripts') }}<i nonce='{{ csp_nonce() }}'></i>"
PLAUSIBLE = "https://plausible.io/js/script.js"


@pytest.fixture(scope="module")
def pages(test_app):
    """Routes that draw the scripts slot as the shells do: a public page, an
    excluded one, a page that holds a token, and one that signs in."""
    if "analytics_test_page" in test_app.view_functions:
        return test_app

    @test_app.get("/analytics-test/page")
    def analytics_test_page():
        return render_template_string(PAGE)

    @test_app.get("/analytics-test/api/thing")
    def analytics_test_excluded():
        return render_template_string(PAGE)

    @test_app.get("/analytics-test/token/<token>")
    def analytics_test_token(token):
        return keep_token_private(test_app.make_response(render_template_string(PAGE)))

    @test_app.get("/analytics-test/signed-in")
    def analytics_test_signed_in():
        login_user(User.query.filter_by(email="ada@example.org").one())
        return render_template_string(PAGE)

    return test_app


@pytest.fixture
def counting(pages, test_client, monkeypatch):
    for key, value in {
        "ANALYTICS_PROVIDER": "plausible",
        "ANALYTICS_SCRIPT_URL": PLAUSIBLE,
        "ANALYTICS_SITE_ID": "hub.example.org",
        "ANALYTICS_EXCLUDED_PATHS": ["/analytics-test/api"],
        "ANALYTICS_SIGNED_IN": False,
    }.items():
        monkeypatch.setitem(pages.config, key, value)
    return test_client


def _nonce_of(body):
    return body.split("<i nonce='")[1].split("'")[0]


def test_a_public_page_carries_the_plausible_script_with_its_nonce(counting):
    body = counting.get("/analytics-test/page").get_data(as_text=True)

    nonce = _nonce_of(body)
    assert (
        f'<script defer data-domain="hub.example.org" src="{PLAUSIBLE}" '
        f'nonce="{nonce}"></script>'
    ) in body


def test_each_request_has_its_own_nonce(counting):
    first = _nonce_of(counting.get("/analytics-test/page").get_data(as_text=True))
    second = _nonce_of(counting.get("/analytics-test/page").get_data(as_text=True))
    assert first != second


def test_matomo_is_loaded_through_the_features_own_script(counting, pages, monkeypatch):
    monkeypatch.setitem(pages.config, "ANALYTICS_PROVIDER", "matomo")
    monkeypatch.setitem(
        pages.config, "ANALYTICS_SCRIPT_URL", "https://stats.example.org/matomo.js"
    )
    monkeypatch.setitem(pages.config, "ANALYTICS_SITE_ID", "3")

    body = counting.get("/analytics-test/page").get_data(as_text=True)

    assert 'src="/analytics/js/matomo.js' in body
    assert 'data-matomo-script="https://stats.example.org/matomo.js"' in body
    assert 'data-matomo-site="3"' in body
    assert f'nonce="{_nonce_of(body)}"' in body
    loader = counting.get("/analytics/js/matomo.js")
    assert loader.status_code == 200
    assert b"disableCookies" in loader.data


def test_an_excluded_path_carries_nothing(counting):
    body = counting.get("/analytics-test/api/thing").get_data(as_text=True)
    assert "<main>page</main>" in body
    assert "plausible" not in body


def test_a_page_that_holds_a_token_carries_nothing(counting):
    response = counting.get("/analytics-test/token/Zq3vK8xLmN9pQrS7tUvW")

    assert response.headers["Referrer-Policy"] == "no-referrer"
    body = response.get_data(as_text=True)
    assert "<main>page</main>" in body
    assert "plausible" not in body


@pytest.fixture
def ada(pages):
    with pages.app_context():
        db.session.add(User(email="ada@example.org", password="ada12345"))
        db.session.commit()


def test_the_pages_of_a_signed_in_account_are_not_counted(counting, ada):
    assert "plausible" not in counting.get("/analytics-test/signed-in").get_data(
        as_text=True
    )


def test_unless_the_product_says_so(counting, pages, ada, monkeypatch):
    monkeypatch.setitem(pages.config, "ANALYTICS_SIGNED_IN", True)
    assert "plausible" in counting.get("/analytics-test/signed-in").get_data(
        as_text=True
    )


def test_without_a_script_nothing_is_loaded(counting, pages, monkeypatch):
    monkeypatch.setitem(pages.config, "ANALYTICS_SCRIPT_URL", "")
    assert "plausible" not in counting.get("/analytics-test/page").get_data(
        as_text=True
    )


def test_by_default_nothing_is_counted(test_app):
    # The defaults of the feature: no script, no site.
    with test_app.test_request_context("/"):
        assert csp_nonce()
        assert (
            render_template_string(
                "{{ render_template_hooks('layout.scripts') }}"
            ).count("plausible")
            == 0
        )
