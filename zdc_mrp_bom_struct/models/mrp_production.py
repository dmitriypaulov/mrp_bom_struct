from collections import defaultdict

from markupsafe import Markup

from odoo import _, fields, models
from odoo.exceptions import UserError

STRUCTURE_ACTIVITY = 'zdc_mrp_bom_struct.mail_activity_type_structure_incomplete'
# set by the automatic confirmations (see stock_rule.py / stock_orderpoint.py)
DEFER_INCOMPLETE_CONTEXT_KEY = 'zdc_structure_defer_incomplete'


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    structure_enabled = fields.Boolean(
        string='BoM Uses Structure', related='bom_id.use_structure', exportable=False,
        help="Technical field: show the structure of the components.")

    def action_confirm(self):
        productions = self
        if self.env.context.get(DEFER_INCOMPLETE_CONTEXT_KEY):
            productions = self._defer_incomplete_structure()
            if not productions:
                return True
        productions._check_bom_structure_complete()
        result = super(MrpProduction, productions).action_confirm()
        productions.activity_unlink([STRUCTURE_ACTIVITY])
        return result

    def _get_structure_missing_lines(self):
        """Lines of the BoM used by this order that have no structure.

        The lines skipped for the produced variant are ignored: they do not
        become components of the order.
        """
        self.ensure_one()
        bom = self.bom_id
        if not bom.use_structure:
            return self.env['mrp.bom.line']
        return bom.bom_line_ids.filtered(lambda line: not line.structure_id and not line._skip_bom_line(
            self.product_id, self.never_product_template_attribute_value_ids))

    def _get_structure_errors(self):
        """One message per BoM with the number of its lines left without structure."""
        missing_by_bom = defaultdict(lambda: self.env['mrp.bom.line'])
        for production in self:
            missing_by_bom[production.bom_id] |= production._get_structure_missing_lines()
        return [
            _('"%(bom)s": %(count)s line(s) without a value in the "Structure" column',
              bom=bom.display_name, count=len(missing))
            for bom, missing in missing_by_bom.items() if missing
        ]

    def _check_bom_structure_complete(self):
        """Block the confirmation while the BoM structure is incomplete."""
        errors = self._get_structure_errors()
        if errors:
            raise UserError(_(
                "The manufacturing order cannot be confirmed because the structure of its "
                "bill of materials is incomplete:\n%s", "\n".join(errors)))

    def _defer_incomplete_structure(self):
        """Keep the orders with an incomplete structure in draft.

        Used by the automatic confirmations (procurements, replenishment):
        instead of blocking the whole operation, such orders stay in draft with
        an activity for their responsible.

        :return: the orders that can be confirmed
        """
        incomplete = self.filtered(lambda production: production._get_structure_missing_lines())
        to_notify = incomplete.filtered(lambda production: not production.activity_search([STRUCTURE_ACTIVITY]))
        for production in to_notify:
            production.activity_schedule(
                STRUCTURE_ACTIVITY,
                note=Markup('<p>%s</p><ul>%s</ul>') % (
                    _("This order was not confirmed automatically because the structure of "
                      "its bill of materials is incomplete. Fill in the \"Structure\" column "
                      "of the bill of materials, then confirm the order."),
                    Markup().join(Markup('<li>%s</li>') % error
                                  for error in production._get_structure_errors()),
                ),
                user_id=(production.user_id or production.product_id.responsible_id).id
                or self.env.uid,
            )
        return self - incomplete
