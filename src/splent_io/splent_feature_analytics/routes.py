from flask import render_template
from splent_io.splent_feature_analytics import analytics_bp


@analytics_bp.route("/analytics", methods=["GET"])
def index():
    return render_template("analytics/index.html")
