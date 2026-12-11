from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from odoo.addons.zdc_mrp_bom_struct.models.mrp_bom import CONFIRM_RESET_PARAM

from .common import BomStructureCommon

ONCHANGE_LOGGER = 'odoo.tests.form.onchange'


@tagged('post_install', '-at_install')
class TestBomStructure(BomStructureCommon):

    # ------------------------------------------------------------------
    # Consistency of the lines with the product group
    # ------------------------------------------------------------------

    def test_line_element_must_belong_to_the_product_group(self):
        with self.assertRaisesRegex(ValidationError, 'does not belong to the product group'):
            self._create_bom(self.chair, structures=[self.metal, self.wood])
        bom = self._create_bom(self.chair, structures=[self.metal, False])
        with self.assertRaises(ValidationError):
            bom.bom_line_ids[1].structure_id = self.wood
        # an empty structure is not blocked, only wrong values are
        bom.bom_line_ids[1].structure_id = self.upholstery
        bom.bom_line_ids[1].structure_id = False

    def test_line_structure_requires_a_product_group(self):
        with self.assertRaisesRegex(ValidationError, 'has no product group'):
            self._create_bom(structures=[self.metal])

    def test_backend_does_not_silently_clear_wrong_lines(self):
        """Changing the product group outside the form keeps the lines: the
        constraint refuses the inconsistent result instead."""
        bom = self._create_bom(self.chair, structures=[self.plastic])
        with self.assertRaises(ValidationError):
            bom.structure_product_id = self.desk
        bom.bom_line_ids.structure_id = False
        bom.structure_product_id = self.desk

    # ------------------------------------------------------------------
    # Header fields
    # ------------------------------------------------------------------

    def test_product_group_is_required_when_structure_is_enabled(self):
        with self.assertRaisesRegex(ValidationError, 'required'):
            self._create_bom(use_structure=True)

    def test_product_group_enables_the_structure(self):
        bom = self._create_bom(self.chair)
        self.assertTrue(bom.use_structure)
        other = self._create_bom()
        self.assertFalse(other.use_structure)
        other.structure_product_id = self.desk
        self.assertTrue(other.use_structure)

    def test_structure_only_for_manufacturing_boms(self):
        with self.assertRaisesRegex(ValidationError, 'Manufacture this product'):
            self._create_bom(self.chair, type='phantom')

    def test_copy_keeps_the_structure(self):
        bom = self._create_bom(self.chair, structures=[self.metal, self.plastic])
        copy = bom.copy()
        self.assertEqual(copy.structure_product_id, self.chair)
        self.assertEqual(copy.bom_line_ids.structure_id, self.metal | self.plastic)

    def test_allowed_elements_depend_on_the_product_group(self):
        """Only the elements of the selected product group are offered."""
        bom = self._create_bom(self.chair)
        self.assertEqual(
            bom.structure_allowed_element_ids,
            self.metal | self.plastic | self.upholstery | self.consumables,
        )
        self.assertNotIn(self.wood, bom.structure_allowed_element_ids)
        self.assertFalse(self._create_bom().structure_allowed_element_ids)

    # ------------------------------------------------------------------
    # Form behaviour (onchanges)
    # ------------------------------------------------------------------

    def _bom_form(self, product_group=None, structures=()):
        bom_form = Form(self.env['mrp.bom'])
        bom_form.product_tmpl_id = self.finished.product_tmpl_id
        if product_group:
            bom_form.structure_product_id = product_group
        for component, element in zip(self.components, structures):
            with bom_form.bom_line_ids.new() as line:
                line.product_id = component
                if element:
                    line.structure_id = element
        return bom_form

    def test_form_product_group_enables_the_checkbox(self):
        """Picking a product group in the form enables "Structure"."""
        bom_form = self._bom_form()
        self.assertFalse(bom_form.use_structure)
        bom_form.structure_product_id = self.chair
        self.assertTrue(bom_form.use_structure)

    def test_form_change_product_group_clears_the_lines(self):
        """The lines are cleared and a notification is shown."""
        bom_form = self._bom_form(self.chair, [self.metal, self.plastic, False])
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING') as logs:
            bom_form.structure_product_id = self.desk
        self.assertIn('Discard', logs.output[0])
        self.assertTrue(bom_form.use_structure)
        for index in range(3):
            with bom_form.bom_line_ids.edit(index) as line:
                self.assertFalse(line.structure_id)
        bom = bom_form.save()
        self.assertEqual(bom.structure_product_id, self.desk)

    def test_form_uncheck_clears_product_group_and_lines(self):
        """Unchecking "Structure" clears the product group and the lines."""
        bom_form = self._bom_form(self.chair, [self.metal])
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.use_structure = False
        self.assertFalse(bom_form.structure_product_id)
        with bom_form.bom_line_ids.edit(0) as line:
            self.assertFalse(line.structure_id)
        bom = bom_form.save()
        self.assertFalse(bom.bom_line_ids.structure_id)

    def test_form_kit_type_clears_the_structure(self):
        """Switching to "Kit" behaves like unchecking "Structure"."""
        bom_form = self._bom_form(self.chair, [self.metal])
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.type = 'phantom'
        self.assertFalse(bom_form.use_structure)
        self.assertFalse(bom_form.structure_product_id)
        bom = bom_form.save()
        self.assertEqual(bom.type, 'phantom')
        self.assertFalse(bom.bom_line_ids.structure_id)

    def test_form_no_notification_when_nothing_is_cleared(self):
        bom_form = self._bom_form(self.chair, [False, False])
        with self.assertNoLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.structure_product_id = self.desk
            bom_form.use_structure = False

    def test_form_no_notification_in_dialog_mode(self):
        """Dialog mode: the web client confirms, the server stays silent."""
        self.env['ir.config_parameter'].sudo().set_param(CONFIRM_RESET_PARAM, True)
        bom_form = self._bom_form(self.chair, [self.metal])
        self.assertTrue(bom_form.structure_confirm_reset)
        with self.assertNoLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.structure_product_id = self.desk
        with bom_form.bom_line_ids.edit(0) as line:
            self.assertFalse(line.structure_id)

    def test_form_structure_restricted_to_selected_products(self):
        """With the feature enabled, only flagged products use the structure."""
        group = self.env.ref('zdc_mrp_bom_struct.group_bom_structure_by_product')
        self.env.ref('base.group_user')._apply_group(group)
        bom_form = self._bom_form()
        self.assertFalse(bom_form.structure_available)
        self.finished.use_bom_structure = True
        bom_form = self._bom_form(self.chair, [self.metal])
        self.assertTrue(bom_form.structure_available)
        # switching to a product without the option drops the structure
        other = self.env['product.product'].create({'name': 'Stool', 'type': 'consu'})
        with self.assertLogs(ONCHANGE_LOGGER, level='WARNING'):
            bom_form.product_tmpl_id = other.product_tmpl_id
        self.assertFalse(bom_form.structure_available)
        self.assertFalse(bom_form.use_structure)

    # ------------------------------------------------------------------
    # Incomplete lines
    # ------------------------------------------------------------------

    def test_missing_structure_statistics(self):
        """An incomplete BoM is saved and its empty line is reported."""
        bom = self._create_bom(self.chair, structures=[
            self.metal, self.plastic, self.upholstery, self.consumables, False,
        ])
        self.assertEqual(bom.structure_missing_count, 1)
        self.assertEqual(bom.structure_filled_count, 4)
        self.assertAlmostEqual(bom.structure_progress, 80.0)
        self.assertEqual(len(bom.structure_issues), 1)
        issue = bom.structure_issues[0]
        self.assertEqual(issue['line'], 5)
        self.assertIn('Component 5', issue['message'])

        bom.bom_line_ids[4].structure_id = self.metal
        self.assertEqual(bom.structure_missing_count, 0)
        self.assertFalse(bom.structure_issues)
        self.assertAlmostEqual(bom.structure_progress, 100.0)

    def test_incomplete_structure_filter(self):
        complete = self._create_bom(self.chair, structures=[self.metal])
        incomplete = self._create_bom(self.chair, structures=[self.metal, False])
        without_structure = self._create_bom(structures=[False])
        search_view = self.env.ref('zdc_mrp_bom_struct.view_mrp_bom_filter_inherit_structure')
        self.assertIn('incomplete_structure', search_view.arch)
        boms = self.env['mrp.bom'].search([
            ('id', 'in', (complete | incomplete | without_structure).ids),
            ('use_structure', '=', True),
            ('bom_line_ids', 'any', [('structure_id', '=', False)]),
        ])
        self.assertEqual(boms, incomplete)

    # ------------------------------------------------------------------
    # Standard export / import
    # ------------------------------------------------------------------

    def test_standard_export_contains_the_structure(self):
        bom = self._create_bom(self.chair, structures=[self.metal, False], code='CHAIR-01')
        self.assertTrue(self.env['mrp.bom.line']._fields['structure_id'].exportable)
        # technical helper fields are kept out of the export dialog
        bom_fields = self.env['mrp.bom']._fields
        for name in ('structure_available', 'structure_confirm_reset',
                     'structure_allowed_element_ids', 'structure_issues'):
            self.assertFalse(bom_fields[name].exportable, name)
        rows = bom.export_data([
            'code', 'product_qty', 'bom_line_ids/product_id', 'bom_line_ids/product_qty',
            'bom_line_ids/product_uom_id', 'bom_line_ids/structure_id',
        ])['datas']
        self.assertEqual(rows[0][0], 'CHAIR-01')
        self.assertEqual(rows[0][5], 'Metal parts')
        self.assertEqual(rows[1][2], 'Component 2')
        self.assertFalse(rows[1][5])

    def test_import_checks_the_product_group(self):
        """The standard import resolves the element by name and checks it."""
        fields = [
            'product_tmpl_id', 'product_qty', 'structure_product_id',
            'bom_line_ids/product_id', 'bom_line_ids/product_qty', 'bom_line_ids/structure_id',
        ]
        result = self.env['mrp.bom'].load(fields, [
            ['Chair Comfort', '1', 'Office chair', 'Component 1', '2', 'Metal parts'],
            ['', '', '', 'Component 2', '1', 'Upholstery'],
            ['', '', '', 'Component 3', '1', ''],
        ])
        self.assertFalse(result['messages'], result['messages'])
        bom = self.env['mrp.bom'].browse(result['ids'])
        self.assertTrue(bom.use_structure)
        self.assertEqual(bom.bom_line_ids.mapped('structure_id'), self.metal | self.upholstery)
        self.assertEqual(bom.structure_missing_count, 1)

        result = self.env['mrp.bom'].load(fields, [
            ['Chair Comfort', '1', 'Office chair', 'Component 1', '2', 'Wooden parts'],
        ])
        self.assertFalse(result['ids'])
        self.assertIn('does not belong to the product group', result['messages'][0]['message'])

    def test_line_order_follows_the_form(self):
        """The banner numbers the lines in the order of the components tab."""
        bom = self._create_bom(self.chair, structures=[self.metal, False])
        bom.bom_line_ids[0].sequence = 10
        bom.invalidate_recordset(['bom_line_ids'])
        self.assertEqual(bom.structure_issues[0]['line'], 1)
        self.assertEqual(bom.bom_line_ids[0].product_id, self.components[1])
