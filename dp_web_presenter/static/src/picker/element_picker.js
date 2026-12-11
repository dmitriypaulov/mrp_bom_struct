import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import {
    PRESENTER_SELECTOR,
    buildSelector,
    getPickTarget,
    isValidSelector,
    isVisible,
    queryElements,
} from "../core/dom_utils";

const MAX_OUTLINES = 30;
const BLOCKED_EVENTS = ["pointerdown", "mousedown", "pointerup", "mouseup", "click", "dblclick"];

function toBox(rect) {
    return `top: ${rect.top}px; left: ${rect.left}px; width: ${rect.width}px; height: ${rect.height}px;`;
}

/**
 * Picks the element of a step on the live interface. In "Navigate" mode the
 * application works as usual, so the user can reach the right page; in
 * "Select" mode the element under the pointer is highlighted and a click
 * picks it instead of activating it. Every element matching the selector is
 * outlined, and the number of matches is displayed.
 */
export class ElementPicker extends Component {
    static template = "dp_web_presenter.ElementPicker";
    static props = {
        selector: { type: String, optional: true },
        onSave: Function,
        onCancel: Function,
    };

    setup() {
        this.state = useState({
            selecting: false,
            selector: this.props.selector || "",
            hover: null,
            outlines: [],
        });
        this.hovered = null;
        this.onMove = this.onMove.bind(this);
        this.onPointer = this.onPointer.bind(this);
        this.onKeydown = this.onKeydown.bind(this);
        onMounted(() => {
            window.addEventListener("mousemove", this.onMove, true);
            for (const type of BLOCKED_EVENTS) {
                window.addEventListener(type, this.onPointer, true);
            }
            window.addEventListener("keydown", this.onKeydown, true);
            this.interval = setInterval(() => this.refreshOutlines(), 300);
        });
        onWillUnmount(() => {
            window.removeEventListener("mousemove", this.onMove, true);
            for (const type of BLOCKED_EVENTS) {
                window.removeEventListener(type, this.onPointer, true);
            }
            window.removeEventListener("keydown", this.onKeydown, true);
            clearInterval(this.interval);
        });
    }

    get matchCount() {
        const selector = this.state.selector.trim();
        if (!selector || !isValidSelector(selector)) {
            return null;
        }
        return queryElements(selector).filter(isVisible).length;
    }

    get matchLabel() {
        const count = this.matchCount;
        if (count === null) {
            return this.state.selector.trim() ? _t("Invalid") : "";
        }
        return count === 1 ? _t("1 element") : _t("%(count)s elements", { count });
    }

    get matchClass() {
        const count = this.matchCount;
        if (count === 1) {
            return "text-bg-success";
        }
        return count ? "text-bg-warning" : "text-bg-danger";
    }

    get hint() {
        return this.state.selecting
            ? _t("Click the element of the step. Esc stops selecting.")
            : _t("Use the application as usual to reach the page, then click Select.");
    }

    get hoverStyle() {
        return toBox(this.state.hover.rect);
    }

    setSelecting(selecting) {
        this.state.selecting = selecting;
        if (!selecting) {
            this.state.hover = null;
            this.hovered = null;
        }
    }

    refreshOutlines() {
        const selector = this.state.selector.trim();
        const elements = selector && isValidSelector(selector) ? queryElements(selector).filter(isVisible) : [];
        this.state.outlines = elements.slice(0, MAX_OUTLINES).map((el) => toBox(el.getBoundingClientRect()));
    }

    isPicker(target) {
        return target instanceof Element && Boolean(target.closest(PRESENTER_SELECTOR));
    }

    onMove(ev) {
        if (!this.state.selecting) {
            return;
        }
        if (this.isPicker(ev.target)) {
            this.state.hover = null;
            this.hovered = null;
            return;
        }
        const el = getPickTarget(ev.target);
        if (el !== this.hovered) {
            this.hovered = el;
            this.state.hover = { rect: el.getBoundingClientRect(), selector: buildSelector(el) };
        }
    }

    onPointer(ev) {
        if (this.isPicker(ev.target)) {
            // the dropdowns of the page stay open while the picker is used
            if (ev.type === "pointerdown" || ev.type === "mousedown") {
                ev.stopImmediatePropagation();
            }
            return;
        }
        if (!this.state.selecting) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        ev.stopImmediatePropagation();
        if (ev.type === "click") {
            const el = getPickTarget(ev.target);
            this.state.selector = buildSelector(el);
            this.setSelecting(false);
            this.refreshOutlines();
        }
    }

    /** Clicks in the picker are not "outside clicks" for the page. */
    onRootClick(ev) {
        ev.stopPropagation();
    }

    onKeydown(ev) {
        if (ev.key === "Escape" && this.state.selecting) {
            ev.preventDefault();
            ev.stopPropagation();
            this.setSelecting(false);
        }
    }

    save() {
        this.props.onSave(this.state.selector.trim());
    }
}
