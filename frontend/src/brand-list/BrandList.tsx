// <BrandList /> (DEC-055, DEC-058, DEC-059). Owns layout and the state machine's
// presentation: skeletons, dimmed refresh, empty, error, and the polite live region.
// Focus is never moved on a filter change. Each item is an <li> in the <ul> list, so the list
// semantics hold; the card and skeleton are the <article> and <div> inside it.

import type { ReactNode } from 'react';

import { BrandCard } from './BrandCard';
import { BrandCardSkeleton } from './BrandCardSkeleton';
import { IndustryFilter } from './IndustryFilter';
import { Pagination } from './Pagination';
import { SortControl } from './SortControl';
import { useBrandListState } from './useBrandListState';

const SKELETON_COUNT = 6;

export function BrandList(): ReactNode {
  const state = useBrandListState();
  const { params, data, loading, error, industries, announcement } = state;

  const initialLoading = loading && data === null;
  const refreshing = loading && data !== null;
  const empty = !loading && !error && data !== null && data.results.length === 0;

  const rootClass = [
    'brand-list',
    initialLoading ? 'brand-list--loading' : '',
    refreshing ? 'brand-list--refreshing' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={rootClass}>
      <div className="brand-list__controls">
        <IndustryFilter
          status={industries}
          selected={params.industries}
          onChange={state.setIndustries}
          onRetry={state.retryIndustries}
        />
        <SortControl value={params.sort} onChange={state.setSort} />
      </div>

      {/* Visually hidden, polite: announces counts and the empty state. */}
      <div className="visually-hidden" role="status" aria-live="polite" aria-atomic="true">
        {announcement}
      </div>

      {error && (
        <div className="brand-list__error" role="alert">
          <p>We couldn&apos;t load brands</p>
          <button type="button" onClick={state.retryBrands}>
            Try again
          </button>
        </div>
      )}

      {empty && (
        <div className="brand-list__empty">
          <p>No brands match these filters</p>
          <button type="button" onClick={state.clearFilters}>
            Clear filters
          </button>
        </div>
      )}

      {initialLoading && !error && (
        <ul className="brand-list__items" aria-busy="true">
          {Array.from({ length: SKELETON_COUNT }, (_, i) => (
            <li key={i}>
              <BrandCardSkeleton />
            </li>
          ))}
        </ul>
      )}

      {data !== null && !error && data.results.length > 0 && (
        <ul className="brand-list__items" aria-busy={refreshing ? 'true' : 'false'}>
          {data.results.map((brand) => (
            <li key={brand.slug}>
              <BrandCard brand={brand} />
            </li>
          ))}
        </ul>
      )}

      {data !== null && !error && (data.previous !== null || data.next !== null) && (
        <Pagination
          page={params.page}
          hasPrevious={data.previous !== null}
          hasNext={data.next !== null}
          onPage={state.setPage}
        />
      )}
    </div>
  );
}
