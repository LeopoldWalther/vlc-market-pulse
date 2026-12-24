import { describe, it, expect } from 'vitest';
import { populationBadgeKey, closeOtherDropdowns, closeDropdownsOutside } from '../src/dropdowns.js';
import { t } from '../src/i18n.js';

/** Minimal stand-in for a <details> element holding a set of child nodes. */
function fakeDropdown(open, children = []) {
  const nodes = new Set(children);
  return { open, contains: (node) => nodes.has(node) };
}

describe('populationBadgeKey', () => {
  it('uses the "all listings" key for the general population', () => {
    expect(populationBadgeKey('general')).toBe('population.all');
  });

  it('uses the short filtered prefix for the relevant population', () => {
    expect(populationBadgeKey('relevant')).toBe('population.filteredPrefix');
    expect(t('en', populationBadgeKey('relevant'))).toBe('Flats');
  });

  it('falls back to the general key for unknown values', () => {
    expect(populationBadgeKey(undefined)).toBe('population.all');
  });
});

describe('closeOtherDropdowns', () => {
  it('closes every open dropdown except the one just opened', () => {
    const population = fakeDropdown(true);
    const districts = fakeDropdown(true);
    const language = fakeDropdown(false);

    closeOtherDropdowns([population, districts, language], districts);

    expect(population.open).toBe(false);
    expect(districts.open).toBe(true);
    expect(language.open).toBe(false);
  });

  it('closes all dropdowns when nothing is kept', () => {
    const a = fakeDropdown(true);
    const b = fakeDropdown(true);
    closeOtherDropdowns([a, b], null);
    expect([a.open, b.open]).toEqual([false, false]);
  });
});

describe('closeDropdownsOutside', () => {
  it('closes an open dropdown when the click lands outside it', () => {
    const dropdown = fakeDropdown(true, ['checkbox']);
    closeDropdownsOutside([dropdown], 'chart');
    expect(dropdown.open).toBe(false);
  });

  it('keeps a dropdown open when the click lands inside it', () => {
    const dropdown = fakeDropdown(true, ['checkbox']);
    closeDropdownsOutside([dropdown], 'checkbox');
    expect(dropdown.open).toBe(true);
  });

  it('leaves closed dropdowns untouched', () => {
    const dropdown = fakeDropdown(false);
    closeDropdownsOutside([dropdown], 'chart');
    expect(dropdown.open).toBe(false);
  });
});
