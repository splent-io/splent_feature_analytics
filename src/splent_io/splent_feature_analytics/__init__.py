from splent_framework.blueprints.base_blueprint import create_blueprint

analytics_bp = create_blueprint(__name__)


@analytics_bp.after_app_request
def _keep_token_pages_private(response):
    from splent_io.splent_feature_analytics.tracking import keep_token_pages_private

    return keep_token_pages_private(response)


def init_feature(app):
    from splent_io.splent_feature_analytics.tracking import (
        check_settings,
        declare_to_legal,
    )

    # The framework has typed every ANALYTICS_* key from the schema by now.
    # What no product means stops the start; a script the product's
    # Content-Security-Policy would block is said in the log.
    check_settings(app)
    declare_to_legal(app)


def inject_context_vars(app):
    return {}
