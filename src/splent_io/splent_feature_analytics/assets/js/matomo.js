/*
 * splent_feature_analytics: Matomo without cookies.
 *
 * Loaded from this feature's own assets, with the request's CSP nonce, by
 * the tag the feature puts in layout.scripts. It reads the server and the
 * site from its own data attributes, so no inline script is needed, and
 * tells Matomo:
 *   - disableCookies: no cookie, so no consent banner (decision D11);
 *   - setCustomUrl: the page without its query string or fragment, which
 *     may carry a search, an id or a token;
 *   - setReferrerUrl: where the visitor came from, without its query
 *     string either.
 * matomo.js comes from the Matomo server, with the same nonce.
 */
(function () {
  var me = document.currentScript;
  if (!me) {
    return;
  }
  var script = me.getAttribute("data-matomo-script");
  var site = me.getAttribute("data-matomo-site");
  if (!script || !site) {
    return;
  }
  var base = script.slice(0, script.lastIndexOf("/") + 1);
  var strip = function (url) {
    return url ? url.split(/[?#]/)[0] : "";
  };
  var _paq = (window._paq = window._paq || []);
  _paq.push(["disableCookies"]);
  _paq.push(["setCustomUrl", strip(window.location.href)]);
  _paq.push(["setReferrerUrl", strip(document.referrer)]);
  _paq.push(["trackPageView"]);
  _paq.push(["enableLinkTracking"]);
  _paq.push(["setTrackerUrl", base + "matomo.php"]);
  _paq.push(["setSiteId", site]);
  var tracker = document.createElement("script");
  tracker.async = true;
  tracker.src = script;
  if (me.nonce) {
    tracker.nonce = me.nonce;
  }
  document.head.appendChild(tracker);
})();
