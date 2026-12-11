import { Component, markup, onMounted, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import {
    PRESENTER_SELECTOR,
    delay,
    findElement,
    getScrollParent,
    isStillMatching,
    isVisible,
    normalize,
    scrollIntoViewIfNeeded,
    simulateClick,
    typeText,
    waitFor,
} from "../core/dom_utils";

const CARD_WIDTH = 360;
const GAP = 14;
const HOLE_PADDING = 6;
const MORPH_DURATION = 450;
/** A step still searching its element after this delay closes the old spotlight. */
const SEARCH_SPOTLIGHT_DELAY = 500;
/** After a click of the user, time for the page to react before the next step. */
const CLICK_DELAY = 350;
/** Events of the presenter hidden from the page, see onPresenterPointer. */
const ISOLATED_EVENTS = ["pointerdown", "mousedown"];
/** Once the user typed the text of a step, time for an autocomplete to open. */
const FILL_DELAY = 600;
/** The sentence of a "fill" step shows the text to type in bold. */
const VALUE_PLACEHOLDER = "\u0001";
/** The element of a shown step gone for this long: the tour goes back, see checkLost. */
const LOST_BACK_DELAY = 1500;

function sameRect(a, b) {
    if (!a || !b) {
        return a === b;
    }
    return ["top", "left", "width", "height"].every((key) => Math.abs(a[key] - b[key]) < 0.5);
}

function clamp(value, min, max) {
    return Math.max(min, Math.min(value, max));
}

function textLength(html) {
    const div = document.createElement("div");
    div.innerHTML = html;
    return div.textContent.trim().length;
}

/**
 * Plays a tour over the web client.
 *
 * The page is dimmed except for a "hole" around the element of the step; a
 * card next to it explains the step. Clicks outside the hole are blocked, so
 * the user cannot get lost; the hole lets the clicks through only when the
 * step waits for the user to click or type. The element is tracked on every
 * animation frame, so the spotlight follows scrolling, resizing and
 * re-rendering, and closes as soon as the element is gone (a closed dialog,
 * another page): it never shows an empty place.
 *
 * The presenter itself acts on the page only in autoplay: it then clicks and
 * types with an animated cursor. Otherwise the user does it, and the tour
 * continues when the click or the text is noticed, or when the "done" element
 * of the step shows the expected result. When the user goes another way (a
 * list closed, another value chosen), the element of the step is gone without
 * the result: the tour goes back to the step bringing the element back.
 */
export class TourPlayer extends Component {
    static template = "dp_web_presenter.TourPlayer";
    static props = {
        tour: Object,
        autoplay: { type: Boolean, optional: true },
        doAction: Function,
        onFinish: Function,
        onStop: Function,
    };

    setup() {
        this.cardRef = useRef("card");
        this.primaryRef = useRef("primary");
        this.steps = this.props.tour.steps;
        this.visibleSteps = this.steps.filter((step) => step.type !== "action");
        this.state = useState({
            index: 0,
            // searching | showing | acting | missing
            phase: "searching",
            // last place of the spotlight, where the card stays when it closes
            rect: null,
            // the element of the spotlight is gone (or no longer relevant)
            lost: false,
            autoplay: Boolean(this.props.autoplay),
            autoplayDuration: 0,
            cursor: null,
            cardHeight: 220,
            morphing: false,
        });
        this.token = 0;
        this.target = null;
        this.onDocumentClick = this.onDocumentClick.bind(this);
        this.onDocumentInput = this.onDocumentInput.bind(this);
        this.onKeydown = this.onKeydown.bind(this);
        this.onPresenterPointer = this.onPresenterPointer.bind(this);

        onMounted(() => {
            document.addEventListener("click", this.onDocumentClick, true);
            document.addEventListener("input", this.onDocumentInput, true);
            window.addEventListener("keydown", this.onKeydown, true);
            for (const type of ISOLATED_EVENTS) {
                window.addEventListener(type, this.onPresenterPointer, true);
            }
            this.track();
            this.goTo(0);
        });
        onWillUnmount(() => {
            this.token++;
            cancelAnimationFrame(this.frame);
            clearTimeout(this.autoplayTimer);
            clearTimeout(this.morphTimer);
            clearTimeout(this.searchTimer);
            clearTimeout(this.fillTimer);
            document.removeEventListener("click", this.onDocumentClick, true);
            document.removeEventListener("input", this.onDocumentInput, true);
            window.removeEventListener("keydown", this.onKeydown, true);
            for (const type of ISOLATED_EVENTS) {
                window.removeEventListener(type, this.onPresenterPointer, true);
            }
        });
        useEffect(() => {
            const height = this.cardRef.el?.offsetHeight;
            if (height && Math.abs(height - this.state.cardHeight) > 4) {
                this.state.cardHeight = height;
            }
        });
    }

    // ------------------------------------------------------------------
    // Getters used by the template
    // ------------------------------------------------------------------

    get step() {
        return this.steps[this.state.index];
    }

    /** Number of the step for the user: "Open an Action" steps keep the one of the step before. */
    get stepNumber() {
        const shown = this.steps.slice(0, this.state.index + 1).filter((step) => step.type !== "action");
        return Math.max(shown.length, 1);
    }

    get counter() {
        return `${this.stepNumber} / ${this.visibleSteps.length}`;
    }

    get progress() {
        return Math.round((100 * this.stepNumber) / Math.max(this.visibleSteps.length, 1));
    }

    /** The card waits: for the element of the step, or for its action to open. */
    get isWaiting() {
        const phase = this.state.phase;
        return phase === "searching" || (phase === "acting" && this.step?.type === "action");
    }

    /** The user clicks or types to continue (the presenter does it in autoplay). */
    get userActs() {
        return ["click", "fill"].includes(this.step?.type) && !this.state.autoplay;
    }

    get fillHint() {
        const sentence = _t("Type %(value)s in the highlighted field to continue.", {
            value: VALUE_PLACEHOLDER,
        });
        const [before, after = ""] = sentence.split(VALUE_PLACEHOLDER);
        return { before, after };
    }

    get content() {
        return markup(this.step.content || "");
    }

    get isLast() {
        return !this.steps.slice(this.state.index + 1).some((step) => step.type !== "action");
    }

    get primaryLabel() {
        return this.isLast && this.step.type === "info" ? _t("Finish") : _t("Next");
    }

    /**
     * Without autoplay, only the click of the user on the element, or the
     * expected text, continues a "click" or "fill" step: no "Next" around it.
     */
    get showPrimary() {
        return !this.userActs;
    }

    get autoplayTitle() {
        return this.state.autoplay ? _t("Pause") : _t("Play the tour by itself");
    }

    /** Index of the previous step when going back is safe (it only explained). */
    get previousIndex() {
        const previous = this.steps[this.state.index - 1];
        return previous?.type === "info" ? this.state.index - 1 : null;
    }

    get holeClickable() {
        return this.userActs && this.state.phase === "showing" && !this.state.lost;
    }

    get holeStyle() {
        let { top, left, width, height } = this.state.rect;
        if (this.state.lost) {
            // closed on the center of the element that is gone
            [top, left, width, height] = [top + height / 2, left + width / 2, 0, 0];
        }
        return `top: ${top}px; left: ${left}px; width: ${width}px; height: ${height}px;`;
    }

    /** The blocker covers the screen but the hole (even-odd clip path). */
    get blockerStyle() {
        const rect = this.state.rect;
        if (!rect || this.state.lost) {
            return "";
        }
        const [l, t] = [rect.left, rect.top];
        const [r, b] = [rect.left + rect.width, rect.top + rect.height];
        return `clip-path: polygon(evenodd, 0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${l}px ${t}px, ${r}px ${t}px, ${r}px ${b}px, ${l}px ${b}px, ${l}px ${t}px);`;
    }

    get cursorStyle() {
        const { x, y } = this.state.cursor;
        return `transform: translate(${x}px, ${y}px);`;
    }

    /** Placement of the card: preferred side if it fits, else the first side that fits. */
    get layout() {
        const viewportWidth = window.innerWidth;
        const viewportHeight = window.innerHeight;
        const width = Math.min(CARD_WIDTH, viewportWidth - 24);
        const rect = this.state.rect;
        if (!rect || this.state.phase === "missing") {
            return { placement: "center", style: `width: ${width}px;`, arrow: "" };
        }
        const height = this.state.cardHeight;
        const right = rect.left + rect.width;
        const bottom = rect.top + rect.height;
        const fits = {
            bottom: viewportHeight - bottom >= height + GAP + 12,
            top: rect.top >= height + GAP + 56,
            right: viewportWidth - right >= width + GAP + 12,
            left: rect.left >= width + GAP + 12,
        };
        const preferred = this.step?.position || "auto";
        const placement =
            (preferred !== "auto" && fits[preferred] && preferred) ||
            ["bottom", "top", "right", "left"].find((side) => fits[side]) ||
            "inside";
        const centerX = rect.left + rect.width / 2;
        const centerY = rect.top + rect.height / 2;
        const clampX = (x) => clamp(x, 12, viewportWidth - width - 12);
        const clampY = (y) => clamp(y, 56, viewportHeight - height - 12);
        let left;
        let top;
        switch (placement) {
            case "bottom":
                [top, left] = [bottom + GAP, clampX(centerX - width / 2)];
                break;
            case "top":
                [top, left] = [rect.top - GAP - height, clampX(centerX - width / 2)];
                break;
            case "right":
                [top, left] = [clampY(centerY - height / 2), right + GAP];
                break;
            case "left":
                [top, left] = [clampY(centerY - height / 2), rect.left - GAP - width];
                break;
            default:
                [top, left] = [viewportHeight - height - 24, (viewportWidth - width) / 2];
        }
        let arrow = "";
        if (placement === "bottom" || placement === "top") {
            arrow = `left: ${clamp(centerX - left, 20, width - 20)}px;`;
        } else if (placement === "left" || placement === "right") {
            arrow = `top: ${clamp(centerY - top, 20, height - 20)}px;`;
        }
        return { placement, style: `width: ${width}px; top: ${top}px; left: ${left}px;`, arrow };
    }

    // ------------------------------------------------------------------
    // Tracking of the element
    // ------------------------------------------------------------------

    track() {
        this.frame = requestAnimationFrame(() => this.track());
        const step = this.step;
        const phase = this.state.phase;
        if (phase === "showing" && this.isDone(step)) {
            this.continueSoon(); // the user did it another way (keyboard, before the step...)
            return;
        }
        const ownElement = (phase === "showing" || phase === "acting") && step?.selector && step.type !== "action";
        if (ownElement && !isStillMatching(this.target, step.selector, step.text)) {
            // re-rendered by the web client, or changed (another value): find it again
            this.target = findElement(step.selector, step.text);
        }
        // while the next step waits, this.target is still the element of the previous one
        this.updateSpotlight(Boolean(ownElement));
        this.checkLost();
    }

    /**
     * The element of the shown step is gone and the step is not done: the
     * user went another way (closed a list, chose another value...). After a
     * moment, the tour goes back to the last step of the user whose element is
     * displayed and which is not done: the one bringing the element back
     * (typing the text again opens the list again).
     */
    checkLost() {
        if (this.state.phase !== "showing" || !this.state.lost) {
            this.lostSince = null;
            return;
        }
        this.lostSince ??= Date.now();
        if (Date.now() - this.lostSince < LOST_BACK_DELAY) {
            return;
        }
        this.lostSince = null;
        const index = this.getBackIndex();
        if (index !== null) {
            this.goTo(index);
        }
    }

    /** Index of the step to go back to, see checkLost: never before an action (another page). */
    getBackIndex() {
        for (let index = this.state.index - 1; index >= 0; index--) {
            const step = this.steps[index];
            if (step.type === "action") {
                return null;
            }
            const byUser = step.type === "click" || step.type === "fill";
            if (byUser && !this.isDone(step) && findElement(step.selector, step.text)) {
                return index;
            }
        }
        return null;
    }

    /**
     * Spotlight on this.target, closed when the element is gone.
     *
     * @param {boolean} own the element belongs to the current step: its
     *      spotlight opens again when the element comes back (re-rendered)
     */
    updateSpotlight(own) {
        if (!isVisible(this.target)) {
            if (this.state.rect && !this.state.lost) {
                this.state.lost = true;
            }
            return;
        }
        if (own && this.state.lost) {
            this.state.lost = false;
        }
        const rect = this.target.getBoundingClientRect();
        const hole = {
            top: rect.top - HOLE_PADDING,
            left: rect.left - HOLE_PADDING,
            width: rect.width + 2 * HOLE_PADDING,
            height: rect.height + 2 * HOLE_PADDING,
        };
        if (!sameRect(hole, this.state.rect)) {
            this.state.rect = hole;
        }
    }

    morph() {
        this.state.morphing = true;
        clearTimeout(this.morphTimer);
        this.morphTimer = setTimeout(() => (this.state.morphing = false), MORPH_DURATION);
    }

    // ------------------------------------------------------------------
    // Steps
    // ------------------------------------------------------------------

    async goTo(index) {
        const token = ++this.token;
        clearTimeout(this.autoplayTimer);
        clearTimeout(this.fillTimer);
        this.lostSince = null;
        this.state.autoplayDuration = 0;
        if (index >= this.steps.length) {
            this.props.onFinish();
            return;
        }
        this.state.index = index;
        const step = this.steps[index];
        this.morph();
        if (step.type === "action") {
            this.state.phase = "acting";
            this.dropSpotlightLater(token);
            try {
                await this.props.doAction(step.action_id);
            } catch (error) {
                // e.g. no access to the action: the tour cannot go on from here
                if (token === this.token) {
                    this.state.phase = "missing";
                    this.setTarget(null);
                }
                throw error;
            }
            await delay(400);
            if (token === this.token) {
                this.goTo(index + 1);
            }
            return;
        }
        if (!step.selector) {
            this.setTarget(null);
            this.show(token);
            return;
        }
        this.state.phase = "searching";
        this.dropSpotlightLater(token);
        const found = await waitFor(() => (this.isDone(step) ? "done" : findElement(step.selector, step.text)), {
            isCancelled: () => token !== this.token,
        });
        if (token !== this.token) {
            return;
        }
        if (found === "done") {
            this.goTo(index + 1); // already done by the user
            return;
        }
        if (!found) {
            if (step.optional) {
                this.goTo(index + 1);
            } else {
                this.state.phase = "missing";
                this.setTarget(null);
            }
            return;
        }
        this.setTarget(found);
        this.morph(); // the card and the spotlight glide to the element
        scrollIntoViewIfNeeded(found);
        this.show(token);
    }

    setTarget(el) {
        this.target = el;
        this.state.lost = false;
        if (el) {
            this.updateSpotlight(true);
        } else {
            this.state.rect = null;
        }
    }

    /**
     * Whether what the step asks is done: its "done" element is displayed,
     * with the expected text (a chosen value is checked exactly this way).
     */
    isDone(step) {
        return Boolean(step?.done && findElement(step.done, step.done_text));
    }

    /** The user did what the step asks: continue once the page reacted. */
    continueSoon() {
        const token = this.token;
        this.state.phase = "acting";
        setTimeout(() => token === this.token && this.goTo(this.state.index + 1), CLICK_DELAY);
    }

    /** The element of the previous step may be irrelevant now: close its spotlight if the wait lasts. */
    dropSpotlightLater(token) {
        clearTimeout(this.searchTimer);
        this.searchTimer = setTimeout(() => {
            if (token === this.token && this.isWaiting && this.state.rect) {
                this.state.lost = true;
            }
        }, SEARCH_SPOTLIGHT_DELAY);
    }

    show(token) {
        this.state.phase = "showing";
        if (this.step.type === "info" || !this.state.autoplay) {
            this.state.cursor = null;
        }
        if (this.state.autoplay) {
            this.scheduleAutoplay(token);
        } else if (this.step.type === "fill") {
            // ready to type, as after a click of the user in the field: a
            // text already there (another value chosen) is replaced
            const input = this.getInput(this.target);
            input?.focus();
            input?.select();
        }
    }

    scheduleAutoplay(token) {
        const step = this.step;
        const duration =
            step.type === "info"
                ? clamp(1800 + 45 * textLength(`${step.title} ${step.content}`), 3500, 10000)
                : 1400;
        this.state.autoplayDuration = duration;
        clearTimeout(this.autoplayTimer);
        this.autoplayTimer = setTimeout(() => {
            if (token === this.token && this.state.autoplay) {
                this.next();
            }
        }, duration);
    }

    toggleAutoplay() {
        this.state.autoplay = !this.state.autoplay;
        clearTimeout(this.autoplayTimer);
        this.state.autoplayDuration = 0;
        if (this.state.phase !== "showing") {
            return;
        }
        if (this.state.autoplay) {
            this.scheduleAutoplay(this.token);
        } else {
            this.state.cursor = null;
        }
    }

    /**
     * Next step. In autoplay, the presenter first does what the step asks;
     * otherwise "Next" only continues (a "fill" step after the user typed).
     */
    async next() {
        if (this.state.phase !== "showing") {
            return;
        }
        if (this.step.type === "info" || !this.state.autoplay) {
            await this.goTo(this.state.index + 1);
        } else {
            await this.perform();
        }
    }

    back() {
        if (this.state.phase === "showing" && this.previousIndex !== null) {
            this.goTo(this.previousIndex);
        }
    }

    retry() {
        this.goTo(this.state.index);
    }

    skip() {
        this.goTo(this.state.index + 1);
    }

    stop() {
        this.props.onStop(this.state.index);
    }

    /** Autoplay: the presenter clicks or types, with an animated cursor. */
    async perform() {
        const token = this.token;
        const step = this.step;
        this.state.phase = "acting";
        clearTimeout(this.autoplayTimer);
        this.state.autoplayDuration = 0;
        const el = this.target?.isConnected ? this.target : findElement(step.selector, step.text);
        if (!el) {
            this.state.phase = "missing";
            return;
        }
        await this.moveCursorTo(el);
        if (token !== this.token) {
            return;
        }
        if (step.type === "fill") {
            const field = this.getInput(el) ? el : await this.openField(el, token);
            if (token !== this.token) {
                return;
            }
            if (!field) {
                this.state.phase = "missing";
                return;
            }
            await typeText(field, step.value);
        } else {
            await this.clickWithCursor(el);
        }
        await delay(450);
        if (token === this.token) {
            this.goTo(this.state.index + 1);
        }
    }

    /** Click where the cursor points (not the center: on a list line, its first cell). */
    async clickWithCursor(el) {
        this.state.cursor.clicking = true;
        simulateClick(el, this.getCursorPoint(el));
        await delay(250);
        if (this.state.cursor) {
            this.state.cursor.clicking = false;
        }
    }

    /**
     * The element of a "fill" step has no input yet, e.g. a cell of a list
     * line, editable once clicked: click it, then wait for its input.
     *
     * @returns {Promise<HTMLElement|null>} the element of the step, with its input
     */
    async openField(el, token) {
        const step = this.step;
        await this.clickWithCursor(el);
        return waitFor(
            () => {
                const found = findElement(step.selector, step.text);
                return this.getInput(found) ? found : null;
            },
            { timeout: 2000, isCancelled: () => token !== this.token }
        );
    }

    /** Where the cursor points on an element: its center, or its beginning when it is large. */
    getCursorPoint(el) {
        const rect = el.getBoundingClientRect();
        return {
            x: rect.left + Math.min(rect.width / 2, 48),
            y: rect.top + Math.min(rect.height / 2, 24),
        };
    }

    async moveCursorTo(el) {
        const target = this.getCursorPoint(el);
        if (!this.state.cursor) {
            const start = this.primaryRef.el?.getBoundingClientRect();
            this.state.cursor = {
                x: start ? start.left + start.width / 2 : window.innerWidth / 2,
                y: start ? start.top + start.height / 2 : window.innerHeight / 2,
                clicking: false,
            };
            await delay(40);
        }
        Object.assign(this.state.cursor, target);
        await delay(750);
    }

    // ------------------------------------------------------------------
    // Listeners
    // ------------------------------------------------------------------

    /**
     * The page must not notice the presenter: a press on the card or on the
     * dimmed area would close the dropdowns and autocompletes of the page and
     * take the focus from its inputs (an edited line would be discarded).
     * These listeners are registered before the ones of the components
     * opened during the tour, so they can stop the event for them.
     */
    onPresenterPointer(ev) {
        if (ev.target instanceof Element && ev.target.closest(".o_dp_presenter")) {
            ev.stopImmediatePropagation();
            if (ev.type === "mousedown") {
                ev.preventDefault(); // keep the focus where it is
            }
        }
    }

    /** Clicks in the presenter are not "outside clicks" for the page (e.g. edited list rows). */
    onRootClick(ev) {
        ev.stopPropagation();
    }

    getInput(el) {
        return el?.matches("input, textarea") ? el : el?.querySelector("input, textarea");
    }

    /** Whether the event happened on the element of the step (maybe re-rendered). */
    isOnStepElement(target) {
        if (!(target instanceof Element) || target.closest(PRESENTER_SELECTOR)) {
            return false;
        }
        if (this.target?.isConnected && this.target.contains(target)) {
            return true;
        }
        try {
            return Boolean(target.closest(this.step.selector));
        } catch {
            return false;
        }
    }

    /**
     * A "click" step continues when the user clicks its element. The clicks
     * of the presenter (autoplay) happen in the "acting" phase: ignored.
     */
    onDocumentClick(ev) {
        if (this.step?.type !== "click" || this.state.phase !== "showing" || !this.isOnStepElement(ev.target)) {
            return;
        }
        this.continueSoon();
    }

    /** A "fill" step continues once the user typed its text in the element. */
    onDocumentInput(ev) {
        const step = this.step;
        if (step?.type !== "fill" || this.state.phase !== "showing" || !this.isOnStepElement(ev.target)) {
            return;
        }
        clearTimeout(this.fillTimer);
        if (!normalize(ev.target.value).includes(normalize(step.value))) {
            return;
        }
        const token = this.token;
        this.fillTimer = setTimeout(() => {
            if (token === this.token && this.state.phase === "showing") {
                this.goTo(this.state.index + 1);
            }
        }, FILL_DELAY);
    }

    onKeydown(ev) {
        const inCard = this.cardRef.el?.contains(ev.target);
        if (document.querySelector(".modal") && !inCard) {
            return; // dialogs handle their own keys
        }
        const inInput = ev.target.closest?.("input, textarea, [contenteditable='true']");
        if (ev.key === "Escape") {
            if (inInput && !inCard) {
                return; // the page uses it: closes a dropdown, discards the edited line...
            }
            ev.preventDefault();
            ev.stopPropagation();
            this.stop();
            return;
        }
        if (inInput || this.state.phase !== "showing") {
            return;
        }
        if ((ev.key === "ArrowRight" || ev.key === "Enter") && this.step.type === "info") {
            ev.preventDefault();
            ev.stopPropagation();
            this.next();
        } else if (ev.key === "ArrowLeft" && this.previousIndex !== null) {
            ev.preventDefault();
            ev.stopPropagation();
            this.back();
        }
    }

    /** The page still scrolls with the wheel over the dimmed area. */
    onWheel(ev) {
        const scrollable = this.target ? getScrollParent(this.target) : document.querySelector(".o_content");
        scrollable?.scrollBy({ top: ev.deltaY, left: ev.deltaX });
    }
}
