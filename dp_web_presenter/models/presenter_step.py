from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.translate import html_translate

STEP_TYPES = [
    ('info', 'Explain'),
    ('click', 'Click the Element'),
    ('fill', 'Type a Text'),
    ('action', 'Open an Action'),
]

POSITIONS = [
    ('auto', 'Automatic'),
    ('bottom', 'Below'),
    ('top', 'Above'),
    ('right', 'Right'),
    ('left', 'Left'),
]


class PresenterStep(models.Model):
    """One step of a guided tour.

    * ``info``: explains the highlighted element (or the page), "Next" continues;
    * ``click``: the user clicks the element to continue;
    * ``fill``: the user types ``value`` in the element to continue;
    * ``action``: opens ``action_id`` (window, client or server action).

    The presenter clicks and types by itself only in autoplay, with an
    animated cursor: otherwise only the user acts on the page. A step whose
    result is displayed (``done_selector`` containing ``done_text``) is done,
    however the user got there.
    """
    _name = 'dp.presenter.step'
    _description = 'Guided Tour Step'
    _order = 'sequence, id'

    tour_id = fields.Many2one('dp.presenter.tour', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    step_type = fields.Selection(
        STEP_TYPES, string='Type', required=True, default='info',
        help="Explain: the text is shown next to the element, the user continues with Next.\n"
             "Click the Element, Type a Text: the user does it to continue. In autoplay, "
             "the presenter does it with an animated cursor.\n"
             "Open an Action: opens a window, client or server action.")
    name = fields.Char(string='Title', translate=True)
    content = fields.Html(string='Text', translate=html_translate, sanitize=True)
    selector = fields.Char(
        string='Element',
        help="CSS selector of the element. When several elements match, the first visible one is used.")
    text_filter = fields.Char(
        string='Containing Text',
        help="Only use an element containing this text (case insensitive).")
    done_selector = fields.Char(
        string='Done When Displayed',
        help="CSS selector of an element showing the result of the step, for example the field "
             "with the chosen value. When it is displayed, the step is done: completed when the "
             "user did it another way (with the keyboard...), skipped when it was done before.")
    done_text = fields.Char(
        string='Done When Containing',
        help="The element showing the result must contain this text (case insensitive), in its "
             "content or in the value of its inputs: the exact value expected, so that another "
             "value chosen by the user is not taken for the result.")
    position = fields.Selection(POSITIONS, string='Card Position', required=True, default='auto')
    value = fields.Char(string='Text to Type')
    action_id = fields.Many2one('ir.actions.actions', string='Action', ondelete='set null')
    optional = fields.Boolean(
        string='Optional', help="Skip the step silently when its element is not displayed.")

    @api.depends('name', 'step_type', 'sequence')
    def _compute_display_name(self):
        types = dict(self._fields['step_type']._description_selection(self.env))
        for step in self:
            step.display_name = step.name or types.get(step.step_type, '')

    @api.constrains('step_type', 'selector', 'value', 'action_id')
    def _check_step(self):
        for step in self:
            if step.step_type in ('click', 'fill') and not step.selector:
                raise ValidationError(_(
                    'The step "%(step)s" of the tour "%(tour)s" needs an element.',
                    step=step.display_name, tour=step.tour_id.name))
            if step.step_type == 'fill' and not step.value:
                raise ValidationError(_(
                    'The step "%(step)s" of the tour "%(tour)s" needs a text to type.',
                    step=step.display_name, tour=step.tour_id.name))
            if step.step_type == 'action' and not step.action_id:
                raise ValidationError(_(
                    'The step "%(step)s" of the tour "%(tour)s" needs an action.',
                    step=step.display_name, tour=step.tour_id.name))

    def _get_player_values(self):
        self.ensure_one()
        # only the steps waiting for the user can be done before they are shown
        interactive = self.step_type in ('click', 'fill')
        return {
            'id': self.id,
            'type': self.step_type,
            'title': self.name or '',
            'content': self.content or '',
            'selector': self.selector or False,
            'text': self.text_filter or False,
            'done': interactive and self.done_selector or False,
            'done_text': interactive and self.done_text or False,
            'position': self.position,
            'value': self.value or '',
            'action_id': self.action_id.id or False,
            'optional': self.optional,
        }

    def action_pick_element(self):
        """Pick the element of the step on the live interface."""
        self.ensure_one()
        tour = self.tour_id
        return {
            'type': 'ir.actions.client',
            'tag': 'dp_presenter.pick',
            'params': {
                'step_id': self.id,
                'tour_id': tour.id,
                'selector': self.selector or '',
                'action_id': (tour.start_action_id or tour.trigger_action_id).id or False,
            },
        }
