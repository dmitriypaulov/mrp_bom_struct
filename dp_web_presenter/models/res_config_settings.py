from odoo import fields, models

from .presenter_tour import HIDE_SUGGESTIONS_PARAM


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dp_presenter_hide_suggestions = fields.Boolean(
        string='Hide Recommended Tours', config_parameter=HIDE_SUGGESTIONS_PARAM,
        help="Do not suggest guided tours. Users can still start them from the user menu.")
