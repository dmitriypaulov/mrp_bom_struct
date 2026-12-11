import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const NAME_PLACEHOLDER = "\u0001";

/**
 * Suggestion of a tour, in the corner of the screen: it never blocks the page.
 * "Don't ask again" applies to this tour and this user only.
 */
export class TourPrompt extends Component {
    static template = "dp_web_presenter.TourPrompt";
    static props = {
        tour: Object,
        onAnswer: Function,
    };

    setup() {
        this.state = useState({ neverAsk: false });
        this.checkboxId = `o_dp_presenter_never_ask_${this.props.tour.id}`;
        // the name is displayed in bold inside the translated sentence
        const sentence = _t("Would you like to take the web tour %(name)s?", { name: NAME_PLACEHOLDER });
        [this.before, this.after = ""] = sentence.split(NAME_PLACEHOLDER);
    }

    answer(accepted) {
        this.props.onAnswer(accepted, this.state.neverAsk);
    }
}
