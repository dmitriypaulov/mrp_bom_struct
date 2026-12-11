from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import BomStructureCommon


@tagged('post_install', '-at_install')
class TestStructureSecurity(BomStructureCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.mrp_user = new_test_user(cls.env, 'zdc_mrp_user', groups='mrp.group_mrp_user')
        cls.mrp_manager = new_test_user(cls.env, 'zdc_mrp_manager', groups='mrp.group_mrp_manager')
        cls.admin = new_test_user(cls.env, 'zdc_admin', groups='base.group_system,mrp.group_mrp_user')

    def _create_element_as(self, user, name):
        return self.env['mrp.structure.element'].with_user(user).create({'name': name})

    def test_manufacturing_users_only_read_the_catalog(self):
        elements = self.env['mrp.structure.element'].with_user(self.mrp_user).search([])
        self.assertIn(self.metal, elements)
        self.assertTrue(self.chair.with_user(self.mrp_user).element_ids)
        with self.assertRaises(AccessError):
            self._create_element_as(self.mrp_user, 'User element')
        with self.assertRaises(AccessError):
            self.metal.with_user(self.mrp_user).name = 'Renamed'

    def test_managers_edit_the_catalog_by_default(self):
        self._create_element_as(self.mrp_manager, 'Manager element')
        self.chair.with_user(self.mrp_manager).name = 'Office chair v2'

    def test_catalog_restricted_to_administrators(self):
        """When the setting is disabled, only Settings administrators edit."""
        settings = self.env['res.config.settings'].create({})
        self.assertTrue(settings.group_bom_structure_editor)
        settings.group_bom_structure_editor = False
        settings.execute()

        with self.assertRaises(AccessError):
            self._create_element_as(self.mrp_manager, 'Manager element')
        # managers still use the values in their BoMs
        bom = self._create_bom(self.chair).with_user(self.mrp_manager)
        bom.bom_line_ids = [(0, 0, {'product_id': self.components[0].id, 'structure_id': self.metal.id})]
        self.assertEqual(bom.bom_line_ids.structure_id, self.metal)
        # administrators keep the editing rights
        self._create_element_as(self.admin, 'Admin element')

    def test_catalog_company(self):
        """Values of another company are neither visible nor usable."""
        other_company = self.env['res.company'].create({'name': 'Other Company'})
        foreign = self.env['mrp.structure.element'].create({
            'name': 'Foreign element', 'company_id': other_company.id,
        })
        shared = self.env['mrp.structure.element'].create({'name': 'Shared element', 'company_id': False})
        self.assertEqual(self.metal.company_id, self.env.company)

        visible = self.env['mrp.structure.element'].with_user(self.mrp_user).search([])
        self.assertNotIn(foreign, visible)
        self.assertIn(shared, visible)
        with self.assertRaises(UserError):
            self.chair.element_ids = [(4, foreign.id)]
        self.chair.element_ids = [(4, shared.id)]

        foreign_group = self.env['mrp.structure.product'].create({
            'name': 'Foreign group', 'company_id': other_company.id,
        })
        with self.assertRaises(UserError):
            self._create_bom(foreign_group)
