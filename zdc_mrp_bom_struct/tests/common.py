from odoo import Command
from odoo.tests import TransactionCase

from odoo.addons.zdc_mrp_bom_struct.models.mrp_bom import CONFIRM_RESET_PARAM


class BomStructureCommon(TransactionCase):
    """Two product groups ("Office chair" / "Desk") sharing elements, plus a few products.

    The data is created here instead of using the demo data, so the tests also
    run on databases without demo data.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # default behaviour: a notification, not a confirmation dialog
        cls.env['ir.config_parameter'].sudo().set_param(CONFIRM_RESET_PARAM, False)

        Element = cls.env['mrp.structure.element']
        cls.metal = Element.create({'name': 'Metal parts'})
        cls.plastic = Element.create({'name': 'Plastic parts'})
        cls.upholstery = Element.create({'name': 'Upholstery'})
        cls.consumables = Element.create({'name': 'Consumables'})
        cls.wood = Element.create({'name': 'Wooden parts'})

        Product = cls.env['mrp.structure.product']
        cls.chair = Product.create({
            'name': 'Office chair',
            'element_ids': [Command.set((cls.metal | cls.plastic | cls.upholstery | cls.consumables).ids)],
        })
        cls.desk = Product.create({
            'name': 'Desk',
            'element_ids': [Command.set((cls.metal | cls.wood | cls.consumables).ids)],
        })

        ProductProduct = cls.env['product.product']
        cls.finished = ProductProduct.create({'name': 'Chair Comfort', 'type': 'consu', 'is_storable': True})
        cls.components = ProductProduct.create([
            {'name': f'Component {index}', 'type': 'consu', 'is_storable': True}
            for index in range(1, 6)
        ])

    @classmethod
    def _create_bom(cls, product_group=None, structures=(), **values):
        """Create a "manufacture" BoM of ``cls.finished``.

        :param product_group: product group enabling the structure, if any
        :param structures: one element (or False) per component line
        """
        line_values = [
            Command.create({
                'product_id': component.id,
                'product_qty': 1,
                'structure_id': element.id if element else False,
            })
            for component, element in zip(cls.components, structures)
        ]
        return cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.finished.product_tmpl_id.id,
            'product_qty': 1,
            'type': 'normal',
            'structure_product_id': product_group.id if product_group else False,
            'bom_line_ids': line_values,
            **values,
        })
