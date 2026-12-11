import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDate } from "@web/core/l10n/dates";
import { useService } from "@web/core/utils/hooks";

/** "Guided Tours" item of the user menu: every tour the user can take. */
export class ToursDialog extends Component {
    static template = "dp_web_presenter.ToursDialog";
    static components = { Dialog };
    static props = {
        close: Function,
        onStart: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ tours: [], suggestionsHidden: false });
        onWillStart(() => this.load());
    }

    async load() {
        const result = await this.orm.call("dp.presenter.tour", "get_user_tours", []);
        this.state.tours = result.tours;
        this.state.suggestionsHidden = result.suggestions_hidden;
    }

    formatDate(value) {
        return formatDate(deserializeDateTime(value));
    }

    stepsLabel(tour) {
        return _t("Steps: %(count)s", { count: tour.step_count });
    }

    start(tour) {
        this.props.close();
        this.props.onStart(tour.id);
    }

    async suggestAgain(tour) {
        await this.orm.call("dp.presenter.tour", "presenter_suggest_again", [[tour.id]]);
        tour.never_ask = false;
    }
}
