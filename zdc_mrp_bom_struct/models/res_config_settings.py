from odoo import fields, models

from .mrp_bom import CONFIRM_RESET_PARAM


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    group_bom_structure_editor = fields.Boolean(
        string='Managers Edit the Structure Catalog',
        implied_group='zdc_mrp_bom_struct.group_bom_structure_editor',
        group='mrp.group_mrp_manager',
        help="When disabled, only Settings administrators can create and edit "
             "product groups and structure elements.")
    group_bom_structure_by_product = fields.Boolean(
        string='Structure for Selected Products Only',
        implied_group='zdc_mrp_bom_struct.group_bom_structure_by_product',
        help='Only the bills of materials of products with "Use Structure in BoM" '
             'can use the structure.')
    bom_structure_confirm_reset = fields.Boolean(
        string='Confirm Before Clearing the Structure',
        config_parameter=CONFIRM_RESET_PARAM,
        help='Ask for a confirmation in a dialog instead of a notification when a change '
             'of the BoM clears the "Structure" column of its lines.')
