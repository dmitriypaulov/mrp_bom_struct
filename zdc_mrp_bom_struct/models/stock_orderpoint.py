from odoo import models

from .mrp_production import DEFER_INCOMPLETE_CONTEXT_KEY


class StockWarehouseOrderpoint(models.Model):
    _inherit = 'stock.warehouse.orderpoint'

    def _post_process_scheduler(self):
        """The replenishment confirms the draft orders of the reordering rules:
        the ones with an incomplete BoM structure stay in draft instead of
        stopping the scheduler."""
        return super(
            StockWarehouseOrderpoint, self.with_context(**{DEFER_INCOMPLETE_CONTEXT_KEY: True})
        )._post_process_scheduler()
