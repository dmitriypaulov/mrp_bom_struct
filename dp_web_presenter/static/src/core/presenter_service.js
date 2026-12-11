import { markup } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { clearUncommittedChanges } from "@web/webclient/actions/action_service";
import { ElementPicker } from "../picker/element_picker";
import { TourPlayer } from "../player/tour_player";
import { TourPrompt } from "../prompt/tour_prompt";
import { ToursDialog } from "../tours_dialog/tours_dialog";
import { findElement } from "./dom_utils";

/** Delay before suggesting a tour, so the user sees the page first. */
export const PROMPT_DELAY = 1200;
const DISMISSED_KEY = "dp_presenter_dismissed";

/**
 * Guided tours of the web client.
 *
 * The tours to suggest come with the page (``session.dp_presenter``). After
 * each navigation the service compares the current action, model and view
 * type with the place of every tour, and suggests the first matching one in
 * the corner of the screen. A suggestion left unanswered is not repeated
 * during the browser session.
 */
export const presenterService = {
    dependencies: ["action", "dialog", "effect", "notification", "orm", "overlay", "ui"],

    start(env, { action, dialog, effect, notification, orm, overlay, ui }) {
        const info = session.dp_presenter || { suggested: [], has_tours: false };
        let suggested = [...(info.suggested || [])];
        let prompt = null;
        let player = null;
        let picker = null;
        let checkTimer = null;

        function getDismissed() {
            try {
                return new Set(JSON.parse(browser.sessionStorage.getItem(DISMISSED_KEY) || "[]"));
            } catch {
                return new Set();
            }
        }

        function dismiss(tourId) {
            const dismissed = getDismissed();
            dismissed.add(tourId);
            browser.sessionStorage.setItem(DISMISSED_KEY, JSON.stringify([...dismissed]));
        }

        function forget(tourId) {
            suggested = suggested.filter((tour) => tour.id !== tourId);
        }

        /** Where the user is: current action, model and view type. */
        function getPlace() {
            const controller = action.currentController;
            if (!controller) {
                return null;
            }
            return {
                actionId: controller.action?.id || false,
                model: controller.props?.resModel || controller.action?.res_model || false,
                viewType: controller.view?.type || false,
            };
        }

        function isAtPlace(tour, place) {
            return Boolean(
                place &&
                    (!tour.action_id || tour.action_id === place.actionId) &&
                    (!tour.model || tour.model === place.model) &&
                    (!tour.view_type || tour.view_type === place.viewType) &&
                    (!tour.selector || findElement(tour.selector))
            );
        }

        function scheduleCheck() {
            browser.clearTimeout(checkTimer);
            checkTimer = browser.setTimeout(check, PROMPT_DELAY);
        }

        function check() {
            const place = getPlace();
            if (prompt && !isAtPlace(prompt.tour, place)) {
                closePrompt(); // the user left the place without answering
            }
            if (prompt || player || picker || ui.isSmall || document.querySelector(".modal")) {
                return;
            }
            const dismissed = getDismissed();
            const tour = suggested.find((tour) => !dismissed.has(tour.id) && isAtPlace(tour, place));
            if (tour) {
                showPrompt(tour);
            }
        }

        function showPrompt(tour) {
            const remove = overlay.add(
                TourPrompt,
                {
                    tour,
                    onAnswer: async (accepted, neverAsk) => {
                        closePrompt({ answered: true });
                        forget(tour.id);
                        await orm.call("dp.presenter.tour", "presenter_answer", [[tour.id], accepted, neverAsk]);
                        if (accepted) {
                            await startTour(tour.id, { entry: "prompt" });
                        }
                    },
                },
                { sequence: 1400 }
            );
            prompt = { tour, remove };
        }

        function closePrompt({ answered = false } = {}) {
            if (!prompt) {
                return;
            }
            prompt.remove();
            if (!answered) {
                dismiss(prompt.tour.id);
            }
            prompt = null;
        }

        /**
         * @param {number} tourId
         * @param {Object} [options]
         * @param {"prompt"|"menu"|"preview"} [options.entry] where the tour was
         *      started from: from a suggestion the user is already at the right place
         * @param {boolean} [options.preview] answers of the user are not recorded
         * @param {boolean} [options.autoplay]
         */
        async function startTour(tourId, { entry = "menu", preview = false, autoplay = false } = {}) {
            if (player) {
                return;
            }
            // taken at once: a second click during the loading starts nothing
            player = {};
            let tour;
            try {
                closePrompt({ answered: true });
                tour = await orm.call("dp.presenter.tour", "get_tour_data", [[tourId]]);
            } catch (error) {
                player = null;
                throw error;
            }
            if (!tour.steps.length) {
                player = null;
                return;
            }
            forget(tourId);
            player.tour = tour;
            const startAction = tour.start_action_id || (entry !== "prompt" && tour.trigger_action_id);
            try {
                if (startAction) {
                    // the start action may reset the records of the tour on the
                    // server: the changes pending on the page are saved first,
                    // as when the user leaves it, or the tour does not start
                    if (!(await clearUncommittedChanges(env))) {
                        player = null;
                        return;
                    }
                    await action.doAction(startAction, { clearBreadcrumbs: true });
                }
            } catch (error) {
                player = null;
                throw error;
            }
            const close = () => {
                player?.remove?.();
                player = null;
            };
            player.remove = overlay.add(
                TourPlayer,
                {
                    tour,
                    autoplay,
                    doAction: (actionId) => action.doAction(actionId),
                    onFinish: () => {
                        close();
                        effect.add({
                            type: "rainbow_man",
                            message: tour.finish_message ? markup(tour.finish_message) : undefined,
                        });
                        if (!preview) {
                            orm.call("dp.presenter.tour", "presenter_done", [[tourId]]);
                        }
                    },
                    onStop: () => {
                        close();
                        if (!preview) {
                            orm.call("dp.presenter.tour", "presenter_abandon", [[tourId]]);
                        }
                    },
                },
                { sequence: 1500 }
            );
        }

        /** Pick the element of a step, then come back to the tour. */
        function startPicker({ step_id, tour_id, selector, action_id }) {
            if (picker) {
                return;
            }
            closePrompt({ answered: true });
            const returnTo = action.currentController?.jsId;
            const goBack = async () => {
                try {
                    await action.restore(returnTo);
                } catch {
                    await action.doAction({
                        type: "ir.actions.act_window",
                        res_model: "dp.presenter.tour",
                        res_id: tour_id,
                        views: [[false, "form"]],
                    });
                }
            };
            const remove = overlay.add(
                ElementPicker,
                {
                    selector: selector || "",
                    onSave: async (value) => {
                        await orm.write("dp.presenter.step", [step_id], { selector: value });
                        remove();
                        picker = null;
                        await goBack();
                        notification.add(_t("The element of the step was saved."), { type: "success" });
                    },
                    onCancel: async () => {
                        remove();
                        picker = null;
                        await goBack();
                    },
                },
                { sequence: 1600 }
            );
            picker = { remove };
            if (action_id) {
                action.doAction(action_id);
            }
        }

        function openToursDialog() {
            dialog.add(ToursDialog, { onStart: (tourId) => startTour(tourId, { entry: "menu" }) });
        }

        env.bus.addEventListener("ACTION_MANAGER:UI-UPDATED", scheduleCheck);

        return {
            get hasTours() {
                return Boolean(info.has_tours);
            },
            get isPlaying() {
                return Boolean(player);
            },
            startTour,
            startPicker,
            openToursDialog,
        };
    },
};

registry.category("services").add("dp_presenter", presenterService);
