from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        """Send the tours to suggest with the page, so the web client needs no
        extra request to know where to suggest them."""
        result = super().session_info()
        if self.env.user._is_internal():
            Tour = self.env['dp.presenter.tour']
            result['dp_presenter'] = {
                'suggested': Tour._get_suggested_tours(),
                'has_tours': bool(Tour.search_count(Tour._get_available_domain(), limit=1)),
            }
        return result
