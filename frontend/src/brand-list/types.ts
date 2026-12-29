// Types for the <BrandList /> island (DEC-056).
// Developer-owned values (sort fields, field names, response shapes) are typed and
// allow-listed at runtime. Editor-owned data (industries, brands, reviews) is typed by
// shape only and is never listed here: the component fetches it at runtime.

// --- Developer-owned: sort allow-list, mirrors the API contract (DEC-050). ---

export const SORT_KEYS = ['average_rating', 'review_count', 'name'] as const;
export type SortKey = (typeof SORT_KEYS)[number];

export type SortValue = SortKey | `-${SortKey}`;

export const SORT_VALUES: readonly SortValue[] = [
  'average_rating',
  '-average_rating',
  'review_count',
  '-review_count',
  'name',
  '-name',
];

export const DEFAULT_SORT: SortValue = '-average_rating';
export const DEFAULT_PAGE = 1;

// --- Parameters as the component holds them (DEC-055: same names as the API). ---

export interface BrandListParams {
  industries: string[];
  sort: SortValue;
  page: number;
}

// --- Shapes of API responses (data shape only; no values are enumerated). ---

export interface IndustryRef {
  slug: string;
  name: string;
}

export interface Industry extends IndustryRef {
  brand_count: number;
}

export interface TopReview {
  title: string;
  rating: number;
  reviewer_name: string;
  slug: string;
  snippet: string;
}

export interface BrandRow {
  name: string;
  slug: string;
  industry: IndustryRef;
  average_rating: number | null;
  review_count: number;
  short_description: string;
  top_review: TopReview | null;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
