/**
 * dropdowns.js — helpers for the dashboard's <details class="scope-dropdown">
 * menus (language, population, districts, neighborhoods).
 *
 * Design intent: like tab_state.js/filters.js this module touches no browser
 * globals. Callers pass in the dropdown elements (anything with an `open`
 * boolean and a `contains(node)` method), so the rules are testable with
 * plain objects; app.js owns the event wiring.
 *
 * Native <details> elements never close on their own when the user clicks
 * elsewhere or opens a sibling, which left several menus stacked on top of
 * the charts. These helpers give them the behaviour users expect from a menu:
 * one open at a time, closed by a click outside.
 */

/**
 * i18n key for the population dropdown's summary badge.
 *
 * The badge uses the short prefix ("Flats") rather than the full filter
 * description from the option label, which would not fit in the summary.
 *
 * @param {string} population - 'general' or 'relevant'.
 * @returns {string} i18n key.
 */
export function populationBadgeKey(population) {
  return population === 'relevant' ? 'population.filteredPrefix' : 'population.all';
}

/**
 * Close every open dropdown except `keep`.
 *
 * @param {Iterable<{open: boolean}>} dropdowns
 * @param {object|null} keep - The dropdown that was just opened, or null.
 */
export function closeOtherDropdowns(dropdowns, keep) {
  for (const dropdown of dropdowns) {
    if (dropdown !== keep && dropdown.open) dropdown.open = false;
  }
}

/**
 * Close every open dropdown that does not contain the clicked node.
 *
 * A click inside an open menu (e.g. ticking a district checkbox) keeps it
 * open so several options can be chosen in a row.
 *
 * @param {Iterable<{open: boolean, contains: function(*): boolean}>} dropdowns
 * @param {*} target - The event target of the click.
 */
export function closeDropdownsOutside(dropdowns, target) {
  for (const dropdown of dropdowns) {
    if (dropdown.open && !dropdown.contains(target)) dropdown.open = false;
  }
}
