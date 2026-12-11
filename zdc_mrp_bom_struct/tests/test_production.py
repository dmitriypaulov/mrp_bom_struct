from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import BomStructureCommon


@tagged('post_install', '-at_install')
class TestProductionStructure(BomStructureCommon):

    def _create_production(self, bom):
        production_form = Form(self.env['mrp.production'])
        production_form.product_id = self.finished
        production_form.bom_id = bom
        production_form.product_qty = 1
        return production_form.save()

    def test_confirmation_blocked_by_incomplete_structure(self):
        """The message names the BoM and the number of incomplete lines."""
        bom = self._create_bom(self.chair, structures=[self.metal, False, False], code='CHAIR-MO')
        production = self._create_production(bom)
        with self.assertRaisesRegex(UserError, r'CHAIR-MO.*2 line\(s\)'):
            production.action_confirm()
        self.assertEqual(production.state, 'draft')

        bom.bom_line_ids.structure_id = self.metal
        production.action_confirm()
        self.assertEqual(production.state, 'confirmed')

    def test_confirmation_without_structure_is_not_blocked(self):
        production = self._create_production(self._create_bom(structures=[False, False]))
        production.action_confirm()
        self.assertEqual(production.state, 'confirmed')

    def test_structure_copied_to_the_components(self):
        """The components of the MO keep the structure of the BoM lines."""
        bom = self._create_bom(self.chair, structures=[self.metal, self.plastic])
        production = self._create_production(bom)
        self.assertTrue(production.structure_enabled)
        structure_by_product = {move.product_id: move.structure_id for move in production.move_raw_ids}
        self.assertEqual(structure_by_product[self.components[0]], self.metal)
        self.assertEqual(structure_by_product[self.components[1]], self.plastic)

        # history: a later change of the BoM does not rewrite existing orders
        bom.bom_line_ids[0].structure_id = self.consumables
        self.assertEqual(production.move_raw_ids.filtered(
            lambda move: move.product_id == self.components[0]).structure_id, self.metal)

        # an element used by a manufacturing order cannot be deleted
        bom.bom_line_ids.structure_id = False
        with self.assertRaises(UserError):
            self.plastic.unlink()

    def test_bom_overview_structure_column(self):
        """The BoM Overview report receives the structure of every line."""
        sub_bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.components[1].product_tmpl_id.id,
            'bom_line_ids': [(0, 0, {'product_id': self.components[4].id, 'product_qty': 1})],
        })
        bom = self._create_bom(self.chair, structures=[self.metal, self.plastic, False])
        report = self.env['report.mrp.report_bom_structure']
        data = report._get_report_data(bom.id)['lines']
        self.assertTrue(data['show_structure'])
        components = {line['product_id']: line for line in data['components']}
        self.assertEqual(components[self.components[0].id]['structure_name'], 'Metal parts')
        # a sub-assembly is a line of its parent BoM
        sub_assembly = components[self.components[1].id]
        self.assertEqual(sub_assembly['bom_id'], sub_bom.id)
        self.assertEqual(sub_assembly['structure_name'], 'Plastic parts')
        self.assertTrue(all(line['show_structure'] for line in sub_assembly['components']))
        self.assertTrue(components[self.components[2].id]['structure_missing'])
        # the PDF version of the report still renders
        self.assertTrue(report._get_pdf_line(bom.id))

        data = report._get_report_data(self._create_bom(structures=[False]).id)['lines']
        self.assertFalse(data['show_structure'])
        self.assertNotIn('structure_costs', data)

    def test_bom_overview_cost_by_structure(self):
        """The cost of the product is split by element, then operations and missing values."""
        for component, price in zip(self.components, (100, 50, 30, 20)):
            component.standard_price = price
        bom = self._create_bom(self.chair, structures=[self.metal, self.plastic, self.metal, False])
        workcenter = self.env['mrp.workcenter'].create({'name': 'Assembly', 'costs_hour': 60})
        bom.operation_ids = [Command.create({
            'name': 'Assemble', 'workcenter_id': workcenter.id,
            'time_mode': 'manual', 'time_cycle_manual': 30,
        })]
        report = self.env['report.mrp.report_bom_structure']
        data = report._get_report_data(bom.id, searchQty=2)['lines']
        costs = data['structure_costs']

        operations_cost = data['operations_cost']
        self.assertGreater(operations_cost, 0)
        self.assertEqual(
            [(row['kind'], row['name'], row['cost']) for row in costs['rows']],
            [
                ('element', 'Metal parts', 260.0),
                ('element', 'Plastic parts', 100.0),
                ('operations', 'Operations', operations_cost),
                ('missing', 'Not set', 40.0),
            ])
        # the rows add up to the cost displayed by the report
        self.assertAlmostEqual(costs['total'], data['bom_cost'])
        self.assertAlmostEqual(sum(row['share'] for row in costs['rows']), 1.0)
        self.assertEqual(costs['rows'][0]['percent'], round(26000 / (400 + operations_cost)))
