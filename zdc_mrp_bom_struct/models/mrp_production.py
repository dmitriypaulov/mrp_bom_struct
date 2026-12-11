from odoo import _, fields, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    structure_enabled = fields.Boolean(
        string='BoM Uses Structure', related='bom_id.use_structure', exportable=False,
        help="Technical field: show the structure of the components.")

    def action_confirm(self):
        self._check_bom_structure_complete()
        return super().action_confirm()

    def _check_bom_structure_complete(self):
        """Block the confirmation while the BoM structure is incomplete."""
        errors = []
        for bom in self.bom_id.filtered('use_structure'):
            missing = bom.bom_line_ids.filtered(lambda line: not line.structure_id)
            if missing:
                errors.append(_(
                    '"%(bom)s": %(count)s line(s) without a value in the "Structure" column',
                    bom=bom.display_name, count=len(missing),
                ))
        if errors:
            raise UserError(_(
                "The manufacturing order cannot be confirmed because the structure of its "
                "bill of materials is incomplete:\n%s", "\n".join(errors)))
