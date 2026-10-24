"""Template hooks for splent_feature_analytics.

The analytics tag goes at the end of every page of both shells
(``layout.scripts``), or nothing on the pages that are not counted; see
tracking.py.
"""

from splent_framework.hooks.template_hooks import register_template_hook

from splent_io.splent_feature_analytics.tracking import tag

register_template_hook("layout.scripts", tag, order=900)
