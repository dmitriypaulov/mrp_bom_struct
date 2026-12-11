from unittest import SkipTest

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.zdc_mrp_bom_struct_tour.models.mrp_bom import TOUR_ORIGIN

try:
    import websocket
except ImportError:
    websocket = None


class StructureTourCommon:
    """The tour and its demo chair are demo data: without them the tests are skipped."""

    @classmethod
    def _setup_tour(cls):
        cls.bom = cls.env.ref('zdc_mrp_bom_struct_tour.bom_tour_chair', raise_if_not_found=False)
        if not cls.bom:
            raise SkipTest("The tour is installed with the demo data only")
        cls.tour = cls.env.ref('zdc_mrp_bom_struct_tour.tour_bom_structure')
        cls.Bom = cls.env['mrp.bom']
        cls.metal = cls.env.ref('zdc_mrp_bom_struct.structure_element_metal')
        cls.screw = cls.env.ref('zdc_mrp_bom_struct.product_chair_screw')

    def _get_productions(self):
        return self.env['mrp.production'].search([
            ('bom_id', '=', self.bom.id), ('origin', '=', TOUR_ORIGIN)])


@tagged('post_install', '-at_install')
class TestStructureTour(StructureTourCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_tour()
        cls.Bom._structure_tour_reset()

    def test_reset_restores_the_demo_chair(self):
        """Whatever was done during a tour, the next one starts from the same state."""
        self.bom.write({'bom_line_ids': [Command.create({'product_id': self.screw.id, 'product_qty': 8})]})
        self.bom.bom_line_ids.structure_id = self.metal
        production = self._get_productions()
        production.action_update_bom()
        production.action_confirm()
        self.assertEqual(production.state, 'confirmed')

        new_production = self.Bom._structure_tour_reset()

        self.assertEqual(len(self.bom.bom_line_ids), 4)
        self.assertEqual(self.bom.structure_missing_count, 3)
        self.assertEqual(self.bom.structure_progress, 25.0)
        self.assertFalse(production.exists(), "the order of the previous tour is removed")
        self.assertEqual(self._get_productions(), new_production)
        self.assertEqual(new_production.state, 'draft')

    def test_demo_chair_shows_every_feature(self):
        """Three lines to complete (the banner folds), each with a suggestion,
        and an order blocked until the structure is complete."""
        issues = self.bom.structure_issues
        self.assertEqual(len(issues), 3)
        self.assertTrue(all(issue['suggestion'] for issue in issues))
        production = self._get_productions()
        with self.assertRaises(UserError):
            production.action_confirm()

    def test_suggestions_do_not_depend_on_the_other_boms(self):
        """The suggestions of the tour come from an archived reference BoM, kept
        by the reset: the tour works whatever happens to the other BoMs."""
        reference = self.env.ref('zdc_mrp_bom_struct_tour.bom_tour_reference')
        self.assertFalse(reference.active)
        components = self.bom.bom_line_ids.product_id | self.screw
        self.env['mrp.bom.line'].search([
            ('bom_id', 'not in', (self.bom | reference).ids),
            ('product_id', 'in', components.ids),
        ]).structure_id = False
        reference.unlink()

        self.Bom._structure_tour_reset()
        issues = self.bom.structure_issues
        self.assertEqual(len(issues), 3)
        self.assertTrue(all(issue['suggestion'] for issue in issues))
        self.assertIn(self.screw.id, self.bom._get_structure_suggestions(self.screw))

    def test_actions_open_the_demo_records(self):
        bom_list = self.env.ref('mrp.mrp_bom_form_action')
        self.assertEqual(self.Bom.action_structure_tour_start()['id'], bom_list.id)

        action = self.Bom.action_structure_tour_open_bom()
        self.assertEqual((action['res_model'], action['res_id']), ('mrp.bom', self.bom.id))

        production = self._get_productions()
        action = self.Bom.action_structure_tour_open_production()
        self.assertEqual((action['res_model'], action['res_id']), ('mrp.production', production.id))

        # an order cancelled outside of the tour is replaced
        production.action_cancel()
        action = self.Bom.action_structure_tour_open_production()
        new_production = self.env['mrp.production'].browse(action['res_id'])
        self.assertNotEqual(new_production, production)
        self.assertEqual(new_production.state, 'draft')

    def test_tour_is_suggested_to_the_managers(self):
        self.env['dp.presenter.tour'].search([('id', '!=', self.tour.id)]).active = False
        manager = new_test_user(self.env, 'tour_manager', groups='base.group_user,mrp.group_mrp_manager')
        user = new_test_user(self.env, 'tour_user', groups='base.group_user,mrp.group_mrp_user')
        Tour = self.env['dp.presenter.tour']

        suggested = Tour.with_user(manager)._get_suggested_tours()
        self.assertEqual([tour['id'] for tour in suggested], [self.tour.id])
        self.assertEqual(suggested[0]['action_id'], self.env.ref('mrp.mrp_bom_form_action').id)
        self.assertEqual((suggested[0]['model'], suggested[0]['view_type']), ('mrp.bom', 'list'))
        self.assertFalse(Tour.with_user(user)._get_suggested_tours())

    def test_steps(self):
        data = self.tour.get_tour_data()
        self.assertEqual(data['start_action_id'], self.env.ref(
            'zdc_mrp_bom_struct_tour.action_structure_tour_start').id)
        steps = data['steps']
        self.assertEqual(len(steps), 28)
        self.assertEqual(steps[0]['type'], 'info')
        for step in steps:
            if step['type'] == 'action':
                self.assertTrue(step['action_id'])
            elif step['type'] != 'info':
                self.assertTrue(step['selector'], step['title'])
            if step['type'] != 'action':
                self.assertTrue(step['content'], step['title'])
        # without autoplay, the user makes the clicks and types the text
        self.assertEqual({step['type'] for step in steps}, {'info', 'click', 'fill', 'action'})
        # the text to type offers the screw selected by the next step, and nothing else
        fill_index = next(index for index, step in enumerate(steps) if step['type'] == 'fill')
        fill, select = steps[fill_index], steps[fill_index + 1]
        found = self.env['product.product'].name_search(fill['value'])
        self.assertEqual([product_id for product_id, _name in found], [self.screw.id])
        self.assertIn(select['text'], self.screw.display_name)
        # both steps are done with this very screw saved in the line (the tooltip
        # of its cell, not a text being typed), and no line left without structure;
        # the tooltip is the display name: it ends with the name of the product
        self.assertTrue(self.screw.display_name.endswith(self.screw.name))
        saved_screw = f'td[name="product_id"][data-tooltip$="{self.screw.name}"]'
        for step in (fill, select):
            self.assertIn(saved_screw, step['done'], step['title'])
            self.assertIn(':not(:has(.o_zdc_structure_missing))', step['done'], step['title'])
        # the tour points at a line left without structure (another product chosen)
        self.assertTrue(fill['selector'].endswith('.o_data_row:has(.o_zdc_structure_missing)'))
        # the end of the tour shows the order confirmed only once it is
        self.assertIn('[data-value="confirmed"][aria-checked="true"]', steps[-1]['selector'])


@tagged('post_install', '-at_install')
class TestStructureTourBrowser(StructureTourCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_tour()

    def test_tour_plays_to_the_end(self):
        """The whole tour in autoplay, from the BoM list to the confirmed order."""
        if websocket is None:
            self.skipTest("websocket-client is not installed: play the tour from the "
                          "Guided Tours menu instead")
        self.browser_js(
            '/odoo/action-mrp.mrp_bom_form_action',
            """(async () => {
                const presenter = odoo.__WOWL_DEBUG__.root.env.services.dp_presenter;
                await presenter.startTour(%d, { autoplay: true });
                const timer = setInterval(() => {
                    if (!presenter.isPlaying) {
                        clearInterval(timer);
                        console.log("test successful");
                    }
                }, 500);
            })()""" % self.tour.id,
            ready='odoo.__WOWL_DEBUG__.root',
            login='admin',
            timeout=400,
        )
        state = self.env['dp.presenter.tour.user'].search([
            ('tour_id', '=', self.tour.id), ('user_id', '=', self.env.ref('base.user_admin').id)])
        self.assertTrue(state.done_date, "the tour was played to the end, not stopped")
        production = self._get_productions()
        self.assertEqual(production.state, 'confirmed')
        self.assertEqual(len(self.bom.bom_line_ids), 5)
        self.assertFalse(production.move_raw_ids.filtered(lambda move: not move.structure_id))
