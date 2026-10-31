"""The analytics script, and the pages it is never on.

The tag goes into the shells' ``layout.scripts`` slot (hooks.py), with the
request's Content-Security-Policy nonce, so a policy that names the nonce
allows it and an inline script is never needed:

- **plausible**: the provider's script itself, with the site's domain in
  ``data-domain``. Plausible counts without cookies and keeps no query
  string but the campaign tags.
- **matomo**: this feature's ``assets/js/matomo.js``, which tells Matomo to
  set no cookie and to record the page and the referrer without their
  query strings, then loads ``matomo.js`` from the Matomo server.

The tag is left out of:

- **the excluded paths** (ANALYTICS_EXCLUDED_PATHS) and everything under
  them, segment by segment: ``/api`` excludes ``/api/v1/datasets`` and not
  ``/apidocs``;
- **the pages of a signed-in account**, unless ANALYTICS_SIGNED_IN;
- **every page that holds a token** (ID-14): the reset and confirmation
  links, the page that shows a new API token, the return from a provider.
  Those go through auth's ``keep_token_private``, which sends
  ``Referrer-Policy: no-referrer`` and is called once the page is drawn, so
  the tag is taken out of the response then: a page that sends no
  Referer to anybody is not reported to the analytics either.

Nothing is loaded while ANALYTICS_SCRIPT_URL or ANALYTICS_SITE_ID is
empty, which is the default, so development and the tests count nothing.
"""

import logging
from urllib.parse import urlsplit

from flask import current_app, g, has_request_context, request, url_for
from markupsafe import Markup, escape
from splent_framework.optional import optional_module

logger = logging.getLogger(__name__)

#: Where the tag of this response is kept, to take it out of a token page.
TAG_ATTR = "_splent_analytics_tag"


class AnalyticsSettingsError(Exception):
    """ANALYTICS_* settings no product means."""


def _production(app) -> bool:
    return not app.config.get("DEBUG") and not app.config.get("TESTING")


def configured(app=None) -> bool:
    """Whether the deployment gave the script and the site."""
    config = (app or current_app).config
    return bool(config.get("ANALYTICS_SCRIPT_URL") and config.get("ANALYTICS_SITE_ID"))


def script_host(app=None) -> str:
    """The host the browser fetches the provider's script from, or "" when
    it is the site's own (a path, a proxy in front of the provider)."""
    url = str((app or current_app).config.get("ANALYTICS_SCRIPT_URL") or "")
    return urlsplit(url).hostname or ""


def csp_sources(app) -> dict:
    """What the provider's script loads and sends to, for the page's composed
    Content-Security-Policy (csp.ask in init_feature): its own origin, for
    the scripts it adds, the counts it sends and Matomo's image beacon.
    Nothing when the script is the site's own or nothing is counted."""
    if not configured(app):
        return {}
    parts = urlsplit(str(app.config.get("ANALYTICS_SCRIPT_URL") or ""))
    if not parts.hostname:
        return {}
    origin = f"{parts.scheme or 'https'}://{parts.netloc}"
    return {"script-src": [origin], "connect-src": [origin], "img-src": [origin]}


def check_settings(app) -> None:
    """Refuse what no product means, and say what will not work.

    - A Matomo site that is not a number.
    - A script over plain http in production, which any network on the way
      could replace.
    - A script without a site, or a site without a script: in production
      it stops the start; elsewhere it is a warning and nothing is loaded.

    A Content-Security-Policy (SPLENT_CONTENT_SECURITY_POLICY) that does
    not name the provider's host blocks the script, which is said here
    rather than left to the browser's console.
    """
    config = app.config
    url = str(config.get("ANALYTICS_SCRIPT_URL") or "").strip()
    site = str(config.get("ANALYTICS_SITE_ID") or "").strip()
    provider = config.get("ANALYTICS_PROVIDER") or "plausible"
    if provider == "matomo" and site and not site.isdigit():
        raise AnalyticsSettingsError(
            f"ANALYTICS_SITE_ID is {site!r}, and Matomo numbers its sites: "
            "give the id the site has in Matomo (Administration, Websites)."
        )
    if url.startswith("http://") and _production(app):
        raise AnalyticsSettingsError(
            "ANALYTICS_SCRIPT_URL is a plain http address. Give the https one."
        )
    if bool(url) != bool(site):
        missing = "ANALYTICS_SITE_ID" if url else "ANALYTICS_SCRIPT_URL"
        if _production(app):
            raise AnalyticsSettingsError(
                f"analytics needs {missing} as well. Set it in the deployment's "
                ".env, or leave both empty to count nothing."
            )
        logger.warning("analytics: %s is empty, so nothing is counted.", missing)
        return
    if not url:
        logger.info("analytics: no ANALYTICS_SCRIPT_URL, so nothing is counted.")
        return
    host = script_host(app)
    policy = str(config.get("SPLENT_CONTENT_SECURITY_POLICY") or "")
    if (
        host
        and policy.strip()
        and host not in policy
        and "strict-dynamic" not in policy
    ):
        logger.warning(
            "analytics: SPLENT_CONTENT_SECURITY_POLICY does not name %s, so the "
            "browser blocks the %s script. Add https://%s to script-src and "
            "connect-src.",
            host,
            provider,
            host,
        )


def excluded(path: str, prefixes) -> bool:
    """Whether ``path`` is one of ``prefixes`` or under one."""
    for prefix in prefixes or ():
        prefix = "/" + str(prefix).strip().strip("/")
        if prefix == "/":
            continue
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


def _signed_in() -> bool:
    try:
        from flask_login import current_user

        return bool(current_user and current_user.is_authenticated)
    except Exception:
        return False


def counted() -> bool:
    """Whether the page being drawn is counted (see the module)."""
    if not has_request_context() or not configured():
        return False
    config = current_app.config
    if excluded(request.path, config.get("ANALYTICS_EXCLUDED_PATHS")):
        return False
    if not config.get("ANALYTICS_SIGNED_IN") and _signed_in():
        return False
    return True


def tag() -> Markup:
    """The analytics tag of the page being drawn, or nothing."""
    if not counted():
        return Markup("")
    from splent_framework.managers.security_headers_manager import csp_nonce

    config = current_app.config
    script = escape(config["ANALYTICS_SCRIPT_URL"])
    site = escape(config["ANALYTICS_SITE_ID"])
    nonce = escape(csp_nonce())
    if config.get("ANALYTICS_PROVIDER") == "matomo":
        loader = escape(
            url_for("analytics.assets", subfolder="js", filename="matomo.js")
        )
        markup = Markup(
            f'<script defer src="{loader}" data-matomo-script="{script}" '
            f'data-matomo-site="{site}" nonce="{nonce}"></script>'
        )
    else:
        markup = Markup(
            f'<script defer data-domain="{site}" src="{script}" nonce="{nonce}"></script>'
        )
    setattr(g, TAG_ATTR, str(markup))
    return markup


def keep_token_pages_private(response):
    """Take the tag out of a page that sends no Referer, the mark auth's
    keep_token_private leaves on a page that holds a token."""
    drawn = g.pop(TAG_ATTR, None)
    if not drawn:
        return response
    if response.headers.get("Referrer-Policy", "").strip().lower() != "no-referrer":
        return response
    if response.direct_passthrough or response.is_streamed:
        return response
    if response.mimetype != "text/html":
        return response
    body = response.get_data(as_text=True)
    if drawn in body:
        response.set_data(body.replace(drawn, ""))
    return response


def declare_to_legal(app) -> None:
    """List the provider in the privacy notice, when the product has legal.

    legal is optional, so it is looked up by name and never imported with
    an import statement (that would make it a requirement of the contract).
    No cookie is declared: neither provider sets one here.
    """
    if not configured(app):
        return
    registry = optional_module("splent_io.splent_feature_legal.registry")
    if registry is None:
        return
    from flask_babel import lazy_gettext as _l

    provider = app.config.get("ANALYTICS_PROVIDER") or "plausible"
    host = script_host(app)
    registry.register_third_party(
        "analytics",
        "Matomo" if provider == "matomo" else "Plausible Analytics",
        purpose=_l(
            "Counts the visits to each page, without cookies and without "
            "identifying you, so the site knows what is read."
        ),
        data=[
            _l("The page visited, without its query string"),
            _l("The site you came from"),
            _l("Your browser, operating system, screen size and country"),
        ],
        legal_basis=_l("Legitimate interest in knowing how the site is used"),
        privacy_url=(
            "https://plausible.io/data-policy" if host == "plausible.io" else ""
        ),
        hosts=[host] if host else [],
    )
