from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import BomStructureCommon


@tagged('post_install', '-at_install')
class TestProductionStructure(BomStructureCommon):

    def _create_production(self, bom, product=None):
        production_form = Form(self.env['mrp.production'])
        production_form.product_id = product or self.finished
        production_form.bom_id = bom
        production_form.product_qty = 1
        return production_form.save()

    def _get_warehouse(self):
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        self.finished.route_ids = warehouse.manufacture_pull_id.route_id
        return warehouse

    def _get_productions(self):
        return self.env['mrp.production'].search([('product_id', '=', self.finished.id)])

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

    def test_lines_of_other_variants_are_ignored(self):
        """Only the lines used by the produced variant need a structure."""
        attribute = self.env['product.attribute'].create({
            'name': 'Frame',
            'value_ids': [Command.create({'name': 'Steel'}), Command.create({'name': 'Wood'})],
        })
        template = self.env['product.template'].create({
            'name': 'Chair with variants',
            'is_storable': True,
            'attribute_line_ids': [Command.create({
                'attribute_id': attribute.id,
                'value_ids': [Command.set(attribute.value_ids.ids)],
            })],
        })
        steel, wood = (template.product_variant_ids.filtered(
            lambda variant: variant.product_template_attribute_value_ids.name == name)
            for name in ('Steel', 'Wood'))
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': template.id,
            'structure_product_id': self.chair.id,
            'code': 'CHAIR-VARIANTS',
            'bom_line_ids': [
                Command.create({
                    'product_id': self.components[0].id, 'product_qty': 1,
                    'structure_id': self.metal.id,
                }),
                # only for the wooden chairs, without structure
                Command.create({
                    'product_id': self.components[1].id, 'product_qty': 1,
                    'bom_product_template_attribute_value_ids': [
                        Command.set(wood.product_template_attribute_value_ids.ids)],
                }),
            ],
        })
        production = self._create_production(bom, steel)
        production.action_confirm()
        self.assertEqual(production.state, 'confirmed')

        production = self._create_production(bom, wood)
        with self.assertRaisesRegex(UserError, r'CHAIR-VARIANTS.*1 line\(s\)'):
            production.action_confirm()

    def test_procurement_keeps_incomplete_orders_in_draft(self):
        """An order created by a procurement is not confirmed while its structure
        is incomplete: the procurement goes on and an activity is scheduled."""
        warehouse = self._get_warehouse()
        bom = self._create_bom(self.chair, structures=[self.metal, False])
        Rule = self.env['stock.rule']

        def run_procurement():
            Rule.run([Rule.Procurement(
                self.finished, 1, self.finished.uom_id, warehouse.lot_stock_id, 'Chair', 'TEST',
                self.env.company, {'warehouse_id': warehouse})])

        run_procurement()
        production = self._get_productions()
        self.assertEqual(production.state, 'draft')
        activity_type = self.env.ref('zdc_mrp_bom_struct.mail_activity_type_structure_incomplete')
        self.assertEqual(production.activity_ids.activity_type_id, activity_type)
        self.assertIn('1 line(s)', str(production.activity_ids.note))

        # with a complete structure, the orders are confirmed as usual
        bom.bom_line_ids.structure_id = self.metal
        run_procurement()
        new_production = self._get_productions() - production
        self.assertEqual(new_production.state, 'confirmed')
        # the confirmation of the first order closes its activity
        production.action_confirm()
        self.assertEqual(production.state, 'confirmed')
        self.assertFalse(production.activity_ids)

    def test_replenishment_keeps_incomplete_orders_in_draft(self):
        """The orders of the reordering rules stay in draft, with a single activity."""
        warehouse = self._get_warehouse()
        self._create_bom(self.chair, structures=[self.metal, False])
        orderpoint = self.env['stock.warehouse.orderpoint'].create({
            'location_id': warehouse.lot_stock_id.id,
            'product_id': self.finished.id,
            'product_min_qty': 1,
            'product_max_qty': 2,
        })
        orderpoint.action_replenish()
        production = self._get_productions()
        self.assertEqual(production.state, 'draft')
        self.assertEqual(len(production.activity_ids), 1)
        # the next run of the scheduler does not add another activity
        orderpoint._post_process_scheduler()
        self.assertEqual(production.state, 'draft')
        self.assertEqual(len(production.activity_ids), 1)

    def test_confirmation_without_structure_is_not_blocked(self):
        production = self._create_production(self._create_bom(structures=[False, False]))
        production.action_confirm()
        self.assertEqual(production.state, 'confirmed')

    def test_structure_copied_to_the_components(self):
        """The components of the MO get the structure of the BoM lines."""
        bom = self._create_bom(self.chair, structures=[self.metal, False])
        production = self._create_production(bom)
        self.assertTrue(production.structure_enabled)
        first_move, second_move = (production.move_raw_ids.filtered(
            lambda move: move.product_id == component) for component in self.components[:2])
        self.assertEqual(first_move.structure_id, self.metal)
        self.assertFalse(second_move.structure_id)

        # a draft order follows the BoM: the missing value is filled in before confirmation
        bom.bom_line_ids[1].structure_id = self.plastic
        self.assertEqual(second_move.structure_id, self.plastic)
        production.action_confirm()

        # history: a later change of the BoM does not rewrite the confirmed orders
        bom.bom_line_ids[0].structure_id = self.consumables
        self.assertEqual(first_move.structure_id, self.metal)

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
        self.assertEqual(
            [part['name'] for part in components[self.components[0].id]['structure_parts']],
            ['Metal parts'])
        # a sub-assembly is a line of its parent BoM
        sub_assembly = components[self.components[1].id]
        self.assertEqual(sub_assembly['bom_id'], sub_bom.id)
        self.assertEqual([part['name'] for part in sub_assembly['structure_parts']], ['Plastic parts'])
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

    def test_bom_overview_merged_component_keeps_each_structure(self):
        """The overview merges the lines of the same component into one row: the
        row keeps the cost of each of their elements."""
        frame, screw = self.components[:2]
        frame.standard_price = 10
        screw.standard_price = 5
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.finished.product_tmpl_id.id,
            'structure_product_id': self.chair.id,
            'bom_line_ids': [
                Command.create({'product_id': frame.id, 'product_qty': 1, 'structure_id': self.metal.id}),
                Command.create({'product_id': screw.id, 'product_qty': 1}),
                Command.create({'product_id': frame.id, 'product_qty': 2, 'structure_id': self.plastic.id}),
            ],
        })
        report = self.env['report.mrp.report_bom_structure']
        data = report._get_report_data(bom.id)['lines']
        frame_rows = [line for line in data['components'] if line['product_id'] == frame.id]
        self.assertEqual(len(frame_rows), 1)
        self.assertEqual(
            [(part['name'], part['cost']) for part in frame_rows[0]['structure_parts']],
            [('Metal parts', 10.0), ('Plastic parts', 20.0)])
        self.assertEqual(
            [(row['name'], row['cost']) for row in data['structure_costs']['rows']],
            [('Plastic parts', 20.0), ('Metal parts', 10.0), ('Not set', 5.0)])

    def test_cost_by_structure_uses_the_currency_of_the_report(self):
        """The amounts are rounded with the currency of the BoM company, like the report."""
        currency = self.env.ref('base.JPY')
        self.assertEqual(currency.rounding, 1.0)
        report = self.env['report.mrp.report_bom_structure']
        costs = report._get_structure_costs({
            'currency': currency,
            'components': [{'structure_parts': [{
                'key': f'element_{self.metal.id}', 'name': 'Metal parts', 'color': 0,
                'missing': False, 'cost': 10.4,
            }]}],
        })
        self.assertEqual(costs['total'], 10.0)
        self.assertEqual(costs['rows'][0]['cost'], 10.0)
