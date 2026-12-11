from datetime import timedelta

from odoo import _, api, fields, models
from odoo.tools.translate import html_translate

HIDE_SUGGESTIONS_PARAM = 'dp_web_presenter.hide_suggestions'

VIEW_TYPES = [
    ('list', 'List'),
    ('form', 'Form'),
    ('kanban', 'Kanban'),
    ('calendar', 'Calendar'),
    ('pivot', 'Pivot'),
    ('graph', 'Graph'),
    ('activity', 'Activity'),
]


class PresenterTour(models.Model):
    """A guided tour: a sequence of steps played over the web client.

    A tour with a trigger (action, model, view type) is suggested to the users
    when they reach that place, following the rules of ``_is_due()``. Every
    tour can also be started from the "Guided Tours" item of the user menu.
    """
    _name = 'dp.presenter.tour'
    _description = 'Guided Tour'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    description = fields.Text(translate=True, help="Shown in the list of guided tours.")
    step_ids = fields.One2many('dp.presenter.step', 'tour_id', string='Steps', copy=True)
    step_count = fields.Integer(compute='_compute_step_count')

    trigger_action_id = fields.Many2one(
        'ir.actions.actions', string='Action', ondelete='set null',
        help="Suggest the tour in this action.")
    trigger_model_id = fields.Many2one(
        'ir.model', string='Model', ondelete='cascade',
        help="Suggest the tour in the views of this model.")
    trigger_view_type = fields.Selection(
        VIEW_TYPES, string='View Type', help="Suggest the tour in this type of view only.")
    trigger_selector = fields.Char(
        string='Required Element',
        help="CSS selector of an element that must be displayed for the tour to be suggested.")
    start_action_id = fields.Many2one(
        'ir.actions.actions', string='Start Action', ondelete='set null',
        help="Executed when the tour starts, for example a server action that prepares "
             "training data and opens it.")
    suggest_interval = fields.Integer(
        string='Suggest Again After', default=30, required=True,
        help="Number of days after which a completed or declined tour is suggested again.")
    group_ids = fields.Many2many(
        'res.groups', string='Groups',
        help="Users who can take the tour. Leave empty for all internal users.")
    finish_message = fields.Html(
        string='Final Message', translate=html_translate, sanitize=True,
        default=lambda self: _("<p><b>Well done!</b> You completed the tour.</p>"))

    user_state_ids = fields.One2many('dp.presenter.tour.user', 'tour_id', string='Users')
    completed_count = fields.Integer(string='Completed By', compute='_compute_completed_count')

    _suggest_interval_positive = models.Constraint(
        'CHECK(suggest_interval > 0)',
        "The tour must be suggested again after at least one day.",
    )

    @api.depends('step_ids')
    def _compute_step_count(self):
        for tour in self:
            tour.step_count = len(tour.step_ids)

    def _compute_completed_count(self):
        counts = dict(self.env['dp.presenter.tour.user'].sudo()._read_group(
            [('tour_id', 'in', self.ids), ('done_date', '!=', False)],
            ['tour_id'], ['__count']))
        for tour in self:
            tour.completed_count = counts.get(tour, 0)

    # ------------------------------------------------------------------
    # Suggestion rules
    # ------------------------------------------------------------------

    @api.model
    def _get_available_domain(self):
        """Tours with steps the current user may take. The record rules give
        the administrators every tour, the groups are checked here as well so
        they are only suggested the tours meant for them."""
        return [
            ('step_ids', '!=', False),
            '|', ('group_ids', '=', False), ('group_ids', 'in', self.env.user.all_group_ids.ids),
        ]

    @api.model
    def _are_suggestions_hidden(self):
        return bool(self.env['ir.config_parameter'].sudo().get_param(HIDE_SUGGESTIONS_PARAM))

    def _get_user_states(self, user=None):
        """:return: dict ``{tour id: dp.presenter.tour.user}`` for the given user"""
        user = user or self.env.user
        states = self.env['dp.presenter.tour.user'].sudo().search([
            ('tour_id', 'in', self.ids), ('user_id', '=', user.id)])
        return {state.tour_id.id: state for state in states}

    def _is_due(self, state, now):
        """Whether the tour can be suggested, given the previous answers of the
        user: never taken, or completed/declined more than ``suggest_interval``
        days ago, and not "don't ask again"."""
        self.ensure_one()
        if not state:
            return True
        if state.never_ask:
            return False
        if state.postponed_until and state.postponed_until > now:
            return False
        interval = timedelta(days=self.suggest_interval)
        return not (state.done_date and state.done_date + interval > now)

    @api.model
    def _get_suggested_tours(self):
        """Tours to suggest to the current user, with the place where they
        apply. Computed once per page load (see ``ir.http.session_info``); the
        web client matches the places itself."""
        if not self.env.user._is_internal() or self._are_suggestions_hidden():
            return []
        tours = self.search(self._get_available_domain()).filtered(
            lambda tour: tour.trigger_action_id or tour.trigger_model_id)
        states = tours._get_user_states()
        now = fields.Datetime.now()
        return [tour._get_trigger_values() for tour in tours if tour._is_due(states.get(tour.id), now)]

    def _get_trigger_values(self):
        self.ensure_one()
        # users cannot read ir.model, the tour itself was already checked
        tour = self.sudo()
        return {
            'id': tour.id,
            'name': tour.name,
            'action_id': tour.trigger_action_id.id or False,
            'model': tour.trigger_model_id.model or False,
            'view_type': tour.trigger_view_type or False,
            'selector': tour.trigger_selector or False,
        }

    # ------------------------------------------------------------------
    # Web client API
    # ------------------------------------------------------------------

    def get_tour_data(self):
        """Everything the player needs, translated in the language of the user."""
        self.ensure_one()
        self.check_access('read')
        return {
            'id': self.id,
            'name': self.name,
            'finish_message': self.finish_message or '',
            'start_action_id': self.start_action_id.id or False,
            'trigger_action_id': self.trigger_action_id.id or False,
            'steps': [step._get_player_values() for step in self.step_ids],
        }

    @api.model
    def get_user_tours(self):
        """Tours listed in the "Guided Tours" dialog, with the state of the user."""
        tours = self.search(self._get_available_domain())
        states = tours._get_user_states()
        return {
            'suggestions_hidden': self._are_suggestions_hidden(),
            'tours': [{
                'id': tour.id,
                'name': tour.name,
                'description': tour.description or '',
                # steps the user sees: "Open an Action" steps only change the page
                'step_count': len(tour.step_ids.filtered(lambda step: step.step_type != 'action')),
                'done_date': fields.Datetime.to_string(states[tour.id].done_date)
                if tour.id in states else False,
                'never_ask': bool(states.get(tour.id) and states[tour.id].never_ask),
            } for tour in tours],
        }

    def _get_or_create_state(self):
        self.ensure_one()
        self.check_access('read')
        State = self.env['dp.presenter.tour.user'].sudo()
        return (State.search([('tour_id', '=', self.id), ('user_id', '=', self.env.uid)])
                or State.create({'tour_id': self.id, 'user_id': self.env.uid}))

    def _postpone_values(self):
        return {'postponed_until': fields.Datetime.now() + timedelta(days=self.suggest_interval)}

    def presenter_answer(self, accepted, never_ask=False):
        """Answer of the user to the suggestion of the tour."""
        state = self._get_or_create_state()
        values = {} if accepted else self._postpone_values()
        if never_ask:
            values['never_ask'] = True
        state.write(values)
        return True

    def presenter_done(self):
        """The user went through the last step."""
        state = self._get_or_create_state()
        state.write({
            'done_date': fields.Datetime.now(),
            'done_count': state.done_count + 1,
            'postponed_until': False,
        })
        return True

    def presenter_abandon(self):
        """The user stopped the tour before the end: same as declining it."""
        self._get_or_create_state().write(self._postpone_values())
        return True

    def presenter_suggest_again(self):
        """The user asks to be suggested the tour again ("Don't ask again" undone)."""
        self._get_or_create_state().write({'never_ask': False, 'postponed_until': False})
        return True

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def action_preview(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'dp_presenter.play',
            'params': {'tour_id': self.id, 'preview': True},
        }

    def action_reset_suggestions(self):
        """Forget the answers of every user: the tour is suggested again."""
        self.sudo().user_state_ids.unlink()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("The tour will be suggested again to every user."),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_view_user_states(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'dp_web_presenter.action_presenter_tour_user')
        action['domain'] = [('tour_id', '=', self.id)]
        action['context'] = {'search_default_filter_completed': 1}
        return action
