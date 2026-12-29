// API client for <BrandList /> (DEC-049, DEC-050, DEC-057).
// Parameter names are the API's own names (industry, sort, page), so nothing is
// translated between the address bar, the component and the request (DEC-055).
// Values are passed through unchanged: Django is the authoritative validator (DEC-056).

import { BrandListParams, BrandRow, Industry, Paginated } from './types';

export const BRANDS_URL = '/api/brands/';
export const INDUSTRIES_URL = '/api/industries/';

// Thrown for any non-2xx response. Carries the status so the caller can tell a 400
// from a 500 without parsing a body.
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, url: string) {
    super(`Request to ${url} failed with status ${status}`);
    this.name = 'ApiError';
    this.status = status;
  }
}

// fetch rejects an aborted request with a DOMException named "AbortError". That error is
// passed through untouched, so callers can ignore it instead of showing an error state.
export function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    (error as { name?: unknown }).name === 'AbortError'
  );
}

// Sends sort and page always, and industry only when at least one slug is selected.
// Industry slugs are comma-separated, as DEC-050 defines.
export function brandQuery(params: BrandListParams): URLSearchParams {
  const query = new URLSearchParams();
  if (params.industries.length > 0) {
    query.set('industry', params.industries.join(','));
  }
  query.set('sort', params.sort);
  query.set('page', String(params.page));
  return query;
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, {
    signal,
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) {
    throw new ApiError(response.status, url);
  }
  return (await response.json()) as T;
}

export function fetchBrands(
  params: BrandListParams,
  signal?: AbortSignal,
): Promise<Paginated<BrandRow>> {
  return getJson<Paginated<BrandRow>>(`${BRANDS_URL}?${brandQuery(params)}`, signal);
}

export function fetchIndustries(signal?: AbortSignal): Promise<Industry[]> {
  return getJson<Industry[]>(INDUSTRIES_URL, signal);
}
