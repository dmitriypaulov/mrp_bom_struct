import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

/** Preview of a tour, from its form ("Preview" button). */
registry.category("actions").add("dp_presenter.play", (env, action) => {
    const { tour_id, preview, autoplay } = action.params || {};
    env.services.dp_presenter.startTour(tour_id, { entry: "preview", preview, autoplay });
});

/** Element of a step, picked on the live interface (crosshair button of the steps). */
registry.category("actions").add("dp_presenter.pick", (env, action) => {
    env.services.dp_presenter.startPicker(action.params || {});
});

registry.category("user_menuitems").add("dp_presenter_tours", (env) => ({
    type: "item",
    id: "dp_presenter_tours",
    description: _t("Guided Tours"),
    hide: !env.services.dp_presenter.hasTours,
    callback: () => env.services.dp_presenter.openToursDialog(),
    sequence: 25,
}));
