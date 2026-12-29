// URL state for <BrandList /> (DEC-055). The address bar uses the API's parameter
// names and formats (DEC-050): industry (comma-separated slugs), sort (leading "-" for
// descending), page. Defaults are omitted when writing so the homepage URL stays clean.
//
// Reading is lenient: invalid sort or page values fall back to defaults. Django stays
// the authoritative validator (DEC-056).

import {
  BrandListParams,
  DEFAULT_PAGE,
  DEFAULT_SORT,
  SORT_VALUES,
  SortValue,
} from './types';

const INDUSTRY = 'industry';
const SORT = 'sort';
const PAGE = 'page';

export function isSortValue(value: string): value is SortValue {
  return (SORT_VALUES as readonly string[]).includes(value);
}

function isValidPage(page: number): boolean {
  return Number.isSafeInteger(page) && page >= 1;
}

// Trims each slug, drops blanks, removes duplicates, keeps first-seen order.
export function normaliseIndustries(slugs: readonly string[]): string[] {
  const seen = new Set<string>();
  for (const raw of slugs) {
    const slug = raw.trim();
    if (slug !== '') {
      seen.add(slug);
    }
  }
  return [...seen];
}

// Only plain digits count. Anything else, zero, negative or unsafe falls back to 1.
export function parsePage(raw: string | null): number {
  if (raw === null || !/^\d+$/.test(raw)) {
    return DEFAULT_PAGE;
  }
  const page = Number(raw);
  return isValidPage(page) ? page : DEFAULT_PAGE;
}

// Accepts the search string with or without its leading "?".
// Repeated industry params are merged; each may itself be comma-separated.
export function parseParams(search: string): BrandListParams {
  const query = new URLSearchParams(search);
  const industries = normaliseIndustries(
    query.getAll(INDUSTRY).flatMap((value) => value.split(',')),
  );
  const sortRaw = query.get(SORT);
  return {
    industries,
    sort: sortRaw !== null && isSortValue(sortRaw) ? sortRaw : DEFAULT_SORT,
    page: parsePage(query.get(PAGE)),
  };
}

// Writes only industry, sort and page, and omits any that equal their defaults.
// Returns "" when nothing is set, otherwise a string starting with "?".
export function toSearch(params: BrandListParams): string {
  const parts: string[] = [];

  const industries = normaliseIndustries(params.industries);
  if (industries.length > 0) {
    parts.push(`${INDUSTRY}=${industries.map((slug) => encodeURIComponent(slug)).join(',')}`);
  }
  if (isSortValue(params.sort) && params.sort !== DEFAULT_SORT) {
    parts.push(`${SORT}=${params.sort}`);
  }
  if (isValidPage(params.page) && params.page !== DEFAULT_PAGE) {
    parts.push(`${PAGE}=${params.page}`);
  }

  return parts.length === 0 ? '' : `?${parts.join('&')}`;
}

// A filter or sort change always returns to page 1, so a new result set never opens
// on a page that may no longer exist.
export function withFilterChange(
  params: BrandListParams,
  change: { industries?: readonly string[]; sort?: SortValue },
): BrandListParams {
  return {
    industries:
      change.industries !== undefined
        ? normaliseIndustries(change.industries)
        : params.industries,
    sort: change.sort ?? params.sort,
    page: DEFAULT_PAGE,
  };
}

export function withPage(params: BrandListParams, page: number): BrandListParams {
  return { ...params, page: isValidPage(page) ? page : DEFAULT_PAGE };
}
