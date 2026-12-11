/**
 * DOM helpers of the presenter: finding the element of a step, waiting for
 * it, and simulating the clicks and the typing of the user.
 */

/** Elements of the presenter itself, never targeted by a step. */
export const PRESENTER_SELECTOR = ".o_dp_presenter, .o_dp_presenter_prompt, .o_dp_presenter_picker";

export function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

export function isVisible(el) {
    if (!el?.isConnected) {
        return false;
    }
    const rect = el.getBoundingClientRect();
    if (!rect.width && !rect.height) {
        return false;
    }
    const style = getComputedStyle(el);
    return style.visibility !== "hidden" && style.display !== "none";
}

/** Text to compare: lower case, spaces collapsed. */
export function normalize(text) {
    return (text || "").toLowerCase().replace(/\s+/g, " ").trim();
}

/** Text of the element and values of its inputs: a chosen value is in its input. */
export function getText(el) {
    const inputs = el.matches("input, textarea") ? [el] : el.querySelectorAll("input, textarea");
    return [el.textContent, ...[...inputs].map((input) => input.value)].join(" ");
}

/**
 * @param {string} selector CSS selector
 * @param {string} [text] the element must contain this text (case
 *      insensitive), in its content or in the value of its inputs
 * @returns {HTMLElement[]} matching elements, invalid selectors match nothing
 */
export function queryElements(selector, text) {
    let elements;
    try {
        elements = [...document.querySelectorAll(selector)];
    } catch {
        return [];
    }
    elements = elements.filter((el) => !el.closest(PRESENTER_SELECTOR));
    if (text) {
        const needle = normalize(text);
        elements = elements.filter((el) => normalize(getText(el)).includes(needle));
    }
    return elements;
}

/** First visible element matching the selector (and the text). */
export function findElement(selector, text) {
    return queryElements(selector, text).find(isVisible) || null;
}

/**
 * Whether the element found for a step still is the one: displayed, matching
 * the selector and containing the text (a value changed in it, a class lost...).
 */
export function isStillMatching(el, selector, text) {
    if (!isVisible(el)) {
        return false;
    }
    try {
        if (!el.matches(selector)) {
            return false;
        }
    } catch {
        return false;
    }
    return !text || normalize(getText(el)).includes(normalize(text));
}

export function isValidSelector(selector) {
    try {
        document.createDocumentFragment().querySelector(selector);
        return true;
    } catch {
        return false;
    }
}

/**
 * Wait until the function returns a truthy value.
 *
 * @param {() => any} getValue
 * @param {() => boolean} [isCancelled] stops waiting when it returns true
 * @returns {Promise<any>} the value, null after the timeout or when cancelled
 */
export async function waitFor(getValue, { timeout = 10000, isCancelled = () => false } = {}) {
    const end = Date.now() + timeout;
    while (!isCancelled()) {
        const value = getValue();
        if (value) {
            return value;
        }
        if (Date.now() > end) {
            return null;
        }
        await delay(100);
    }
    return null;
}

/** Wait until a visible element matches, see waitFor. */
export function waitForElement(selector, text, options) {
    return waitFor(() => findElement(selector, text), options);
}

export function getScrollParent(el) {
    for (let node = el?.parentElement; node; node = node.parentElement) {
        const { overflowY } = getComputedStyle(node);
        if (/(auto|scroll)/.test(overflowY) && node.scrollHeight > node.clientHeight) {
            return node;
        }
    }
    return document.scrollingElement;
}

/** Scroll the element to the middle of its container when it is not fully visible. */
export function scrollIntoViewIfNeeded(el) {
    const rect = el.getBoundingClientRect();
    const fits = rect.top >= 56 && rect.bottom <= window.innerHeight - 16;
    if (!fits) {
        el.scrollIntoView({ block: rect.height > window.innerHeight * 0.6 ? "start" : "center", behavior: "smooth" });
    }
}

function getCenter(el) {
    const rect = el.getBoundingClientRect();
    return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
}

const FOCUSABLE = "a[href], button, input, select, textarea, [tabindex]:not([tabindex='-1'])";

/**
 * Full sequence of events of a mouse click, so the components react as usual.
 *
 * @param {HTMLElement} el
 * @param {{x: number, y: number}} [point] where the click happens, the center
 *      of the element by default: as for a real click, the events go to the
 *      innermost element there (e.g. the cell of a clicked list line)
 */
export function simulateClick(el, point = getCenter(el)) {
    const { x, y } = point;
    const target = document.elementsFromPoint(x, y).find((node) => el.contains(node)) || el;
    const init = {
        bubbles: true,
        cancelable: true,
        composed: true,
        view: window,
        button: 0,
        clientX: x,
        clientY: y,
    };
    const pointer = { ...init, pointerId: 1, pointerType: "mouse", isPrimary: true };
    target.dispatchEvent(new PointerEvent("pointerdown", pointer));
    target.dispatchEvent(new MouseEvent("mousedown", init));
    target.closest(FOCUSABLE)?.focus();
    target.dispatchEvent(new PointerEvent("pointerup", pointer));
    target.dispatchEvent(new MouseEvent("mouseup", init));
    target.dispatchEvent(new MouseEvent("click", init));
}

function setNativeValue(input, value) {
    const proto = input instanceof HTMLTextAreaElement ? HTMLTextAreaElement : HTMLInputElement;
    Object.getOwnPropertyDescriptor(proto.prototype, "value").set.call(input, value);
}

/**
 * Type a text in the input, one character after the other, like a user.
 * Autocomplete inputs only receive "input" events, so their dropdown opens;
 * other inputs are committed with a "change" event.
 *
 * @param {HTMLElement} el the input, or an element containing it: its input
 *      having the focus (the field a click opened), else its first one
 */
export async function typeText(el, text, { charDelay = 70 } = {}) {
    const focused = document.activeElement;
    const input = el.matches("input, textarea")
        ? el
        : el.contains(focused) && focused.matches("input, textarea")
          ? focused
          : el.querySelector("input, textarea");
    if (!input) {
        return;
    }
    input.focus();
    setNativeValue(input, "");
    input.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "deleteContentBackward" }));
    for (const char of text) {
        await delay(charDelay);
        input.dispatchEvent(new KeyboardEvent("keydown", { key: char, bubbles: true }));
        setNativeValue(input, input.value + char);
        input.dispatchEvent(new InputEvent("input", { bubbles: true, data: char, inputType: "insertText" }));
        input.dispatchEvent(new KeyboardEvent("keyup", { key: char, bubbles: true }));
    }
    if (!input.closest(".o-autocomplete")) {
        input.dispatchEvent(new Event("change", { bubbles: true }));
    }
}

// ---------------------------------------------------------------------------
// Selector of a picked element
// ---------------------------------------------------------------------------

/** Classes describing a state, not an element: never used in a selector. */
const STATE_CLASS = /^(o_(focused|selected_row|hover|dirty|field_highlight|field_invalid|field_empty|is_open|\w+_modifier|zdc_structure_flash\w*|dp_\w*)|active|show|showing|focus|disabled|hover|collapsed|fade|o-dropdown--open)$/;
/** Tags kept in the selector even when the element has classes. */
const SEMANTIC_TAGS = ["a", "button", "input", "select", "textarea", "label", "td", "th", "tr", "li"];
const STABLE_ATTRIBUTES = ["name", "data-name", "data-menu-xmlid", "data-section", "data-hotkey"];
const INTERESTING = "button, a, input, select, textarea, label, th, td, [name], [data-name], [data-menu-xmlid], .o_field_widget, .o_stat_button, [role='button'], [role='tab']";

function quote(value) {
    return JSON.stringify(value);
}

function describe(el) {
    const tag = el.tagName.toLowerCase();
    const classes = [...el.classList].filter((name) => /^o[_-]/.test(name) && !STATE_CLASS.test(name));
    let token = classes.slice(0, 2).map((name) => `.${CSS.escape(name)}`).join("");
    for (const attribute of STABLE_ATTRIBUTES) {
        const value = el.getAttribute(attribute);
        if (value) {
            token += `[${attribute}=${quote(value)}]`;
            break;
        }
    }
    const meaningful = Boolean(token);
    if (!meaningful || SEMANTIC_TAGS.includes(tag)) {
        token = tag + token;
    }
    return { token, meaningful };
}

function countMatches(selector) {
    return queryElements(selector).length;
}

/** The element the user most likely means: a button rather than its icon. */
export function getPickTarget(el) {
    const candidate = el.closest(INTERESTING);
    return candidate && isNear(el, candidate) ? candidate : el;
}

function isNear(el, ancestor) {
    let depth = 0;
    for (let node = el; node && node !== ancestor; node = node.parentElement) {
        depth++;
    }
    return depth <= 3;
}

/**
 * Short and stable CSS selector of the element: classes of Odoo (``o_*``)
 * and attributes such as ``name``, never generated ids or translated texts,
 * so the selector works in every language. Ancestors are added until the
 * selector matches a single element (at most four levels).
 */
export function buildSelector(el) {
    const own = describe(el);
    let selector = own.token;
    if (countMatches(selector) === 1) {
        return selector;
    }
    let levels = 0;
    for (let node = el.parentElement; node && node !== document.body && levels < 4; node = node.parentElement) {
        const { token, meaningful } = describe(node);
        if (!meaningful) {
            continue;
        }
        levels++;
        const candidate = `${token} ${selector}`;
        if (countMatches(candidate) < countMatches(selector)) {
            selector = candidate;
        }
        if (countMatches(selector) === 1) {
            break;
        }
    }
    return selector;
}
