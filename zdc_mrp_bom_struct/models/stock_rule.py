from odoo import models


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _should_auto_confirm_procurement_mo(self, p):
        """An order created by a procurement (e.g. make to order) with an
        incomplete BoM structure stays in draft instead of blocking the
        procurement."""
        if not super()._should_auto_confirm_procurement_mo(p):
            return False
        return bool(p._defer_incomplete_structure())
