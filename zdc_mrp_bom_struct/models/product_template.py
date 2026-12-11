from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    use_bom_structure = fields.Boolean(
        string='Use Structure in BoM',
        help='When the BoM structure is restricted to selected products (Manufacturing settings), '
             'only the bills of materials of the products with this option can use '
             'the "Structure" and "Product Group" fields.')
