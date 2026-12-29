import { describe, expect, it } from 'vitest';
import {
  isSortValue,
  normaliseIndustries,
  parseParams,
  parsePage,
  toSearch,
  withFilterChange,
  withPage,
} from './urlState';
import { BrandListParams, DEFAULT_PAGE, DEFAULT_SORT, SORT_VALUES } from './types';

const DEFAULTS: BrandListParams = {
  industries: [],
  sort: '-average_rating',
  page: 1,
};

describe('DEFAULT_SORT and DEFAULT_PAGE', () => {
  it('match DEC-050 defaults', () => {
    expect(DEFAULT_SORT).toBe('-average_rating');
    expect(DEFAULT_PAGE).toBe(1);
  });
});

describe('parseParams', () => {
  it('returns defaults for an empty search', () => {
    expect(parseParams('')).toEqual(DEFAULTS);
  });

  it('returns defaults for a bare "?"', () => {
    expect(parseParams('?')).toEqual(DEFAULTS);
  });

  it('accepts the search string with a leading "?" and without it', () => {
    const withQ = parseParams('?industry=insurance&sort=name&page=2');
    const withoutQ = parseParams('industry=insurance&sort=name&page=2');
    expect(withQ).toEqual(withoutQ);
    expect(withQ).toEqual({ industries: ['insurance'], sort: 'name', page: 2 });
  });

  it('splits comma-separated industries and keeps their order', () => {
    expect(parseParams('?industry=insurance,finance').industries).toEqual([
      'insurance',
      'finance',
    ]);
  });

  it('merges repeated industry params, each of which may be comma-separated', () => {
    expect(parseParams('?industry=insurance&industry=finance,travel').industries).toEqual([
      'insurance',
      'finance',
      'travel',
    ]);
  });

  it('trims industries, drops blanks and removes duplicates', () => {
    expect(parseParams('?industry=%20insurance%20,,finance,insurance,%20').industries).toEqual([
      'insurance',
      'finance',
    ]);
  });

  it('accepts every allow-listed sort value', () => {
    for (const sort of SORT_VALUES) {
      expect(parseParams(`?sort=${sort}`).sort).toBe(sort);
    }
  });

  it('falls back to the default sort for an unknown sort value', () => {
    expect(parseParams('?sort=price').sort).toBe('-average_rating');
  });

  it('falls back to the default sort for near-miss sort values', () => {
    expect(parseParams('?sort=--name').sort).toBe('-average_rating');
    expect(parseParams('?sort=Name').sort).toBe('-average_rating');
    expect(parseParams('?sort=').sort).toBe('-average_rating');
  });

  it('falls back to the default sort when sort is repeated with an invalid first value', () => {
    expect(parseParams('?sort=bogus&sort=name').sort).toBe('-average_rating');
  });

  it('keeps a valid page', () => {
    expect(parseParams('?page=3').page).toBe(3);
  });

  it.each(['0', '-1', 'abc', '1.5', '2abc', '+2', ' 2', ''])(
    'falls back to page 1 for page=%j',
    (raw) => {
      expect(parseParams(`?page=${raw}`).page).toBe(1);
    },
  );

  it('falls back to page 1 for an unsafe integer', () => {
    expect(parseParams('?page=99999999999999999999').page).toBe(1);
  });

  it('ignores parameters it does not own', () => {
    expect(parseParams('?utm_source=mail&foo=bar')).toEqual(DEFAULTS);
  });
});

describe('parsePage', () => {
  it('returns 1 when the param is absent', () => {
    expect(parsePage(null)).toBe(1);
  });

  it('accepts leading zeros as the same number', () => {
    expect(parsePage('007')).toBe(7);
  });
});

describe('isSortValue', () => {
  it('is true only for allow-listed sort values', () => {
    expect(isSortValue('-review_count')).toBe(true);
    expect(isSortValue('review_count ')).toBe(false);
    expect(isSortValue('rating')).toBe(false);
  });
});

describe('normaliseIndustries', () => {
  it('trims, drops blanks and dedupes', () => {
    expect(normaliseIndustries([' a ', '', 'b', 'a', '   '])).toEqual(['a', 'b']);
  });
});

describe('toSearch', () => {
  it('returns an empty string when every value is a default', () => {
    expect(toSearch(DEFAULTS)).toBe('');
  });

  it('omits sort when it is the default', () => {
    expect(toSearch({ ...DEFAULTS, industries: ['insurance'] })).toBe('?industry=insurance');
  });

  it('omits page when it is 1', () => {
    expect(toSearch({ ...DEFAULTS, sort: 'name', page: 1 })).toBe('?sort=name');
  });

  it('writes a non-default sort in the API format', () => {
    expect(toSearch({ ...DEFAULTS, sort: '-review_count' })).toBe('?sort=-review_count');
  });

  it('writes page 2 and above', () => {
    expect(toSearch({ ...DEFAULTS, page: 2 })).toBe('?page=2');
  });

  it('joins several industries with a bare comma', () => {
    expect(toSearch({ ...DEFAULTS, industries: ['insurance', 'finance'] })).toBe(
      '?industry=insurance,finance',
    );
  });

  it('writes params in the order industry, sort, page', () => {
    expect(
      toSearch({ industries: ['insurance'], sort: 'name', page: 3 }),
    ).toBe('?industry=insurance&sort=name&page=3');
  });

  it('encodes each industry slug', () => {
    expect(toSearch({ ...DEFAULTS, industries: ['a b', 'c&d'] })).toBe(
      '?industry=a%20b,c%26d',
    );
  });

  it('drops blank industries and duplicates', () => {
    expect(toSearch({ ...DEFAULTS, industries: [' ', 'x', 'x'] })).toBe('?industry=x');
  });

  it('omits an invalid page rather than writing it', () => {
    expect(toSearch({ ...DEFAULTS, page: 0 })).toBe('');
    expect(toSearch({ ...DEFAULTS, page: 1.5 })).toBe('');
  });

  it('omits an invalid sort rather than writing it', () => {
    const invalid = 'bogus' as unknown as BrandListParams['sort'];
    expect(toSearch({ ...DEFAULTS, sort: invalid })).toBe('');
  });

  it('round-trips through parseParams', () => {
    const params: BrandListParams = {
      industries: ['insurance', 'finance'],
      sort: '-review_count',
      page: 4,
    };
    expect(parseParams(toSearch(params))).toEqual(params);
  });

  it('round-trips the defaults', () => {
    expect(parseParams(toSearch(DEFAULTS))).toEqual(DEFAULTS);
  });

  it('drops parameters the component does not own', () => {
    expect(toSearch(parseParams('?foo=bar&sort=name&utm=1'))).toBe('?sort=name');
  });
});

describe('withFilterChange', () => {
  const onPage3: BrandListParams = { industries: ['insurance'], sort: 'name', page: 3 };

  it('resets page to 1 when industries change', () => {
    expect(withFilterChange(onPage3, { industries: ['finance'] })).toEqual({
      industries: ['finance'],
      sort: 'name',
      page: 1,
    });
  });

  it('resets page to 1 when sort changes', () => {
    expect(withFilterChange(onPage3, { sort: '-review_count' })).toEqual({
      industries: ['insurance'],
      sort: '-review_count',
      page: 1,
    });
  });

  it('keeps the existing industries and sort when only one is given', () => {
    expect(withFilterChange(onPage3, {})).toEqual({
      industries: ['insurance'],
      sort: 'name',
      page: 1,
    });
  });

  it('normalises the industries it is given', () => {
    expect(withFilterChange(onPage3, { industries: [' a ', 'a', ''] }).industries).toEqual([
      'a',
    ]);
  });

  it('does not mutate the input', () => {
    const copy = { ...onPage3, industries: [...onPage3.industries] };
    withFilterChange(onPage3, { industries: ['x'], sort: 'name' });
    expect(onPage3).toEqual(copy);
  });
});

describe('withPage', () => {
  it('sets a valid page', () => {
    expect(withPage(DEFAULTS, 5).page).toBe(5);
  });

  it('falls back to page 1 for an invalid page', () => {
    expect(withPage({ ...DEFAULTS, page: 5 }, 0).page).toBe(1);
    expect(withPage({ ...DEFAULTS, page: 5 }, Number.NaN).page).toBe(1);
  });
});
