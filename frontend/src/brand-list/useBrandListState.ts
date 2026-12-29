// State machine for <BrandList /> (DEC-055, DEC-058). Plain React hooks, no router.
// The page URL is the source of truth: initial state is read from location.search, every
// change pushes a history entry, and popstate re-reads the URL. Each fetch aborts the
// previous one, and aborts are ignored, never shown as errors.

import { useCallback, useEffect, useState } from 'react';

import { fetchBrands, fetchIndustries, isAbortError } from './api';
import type { BrandListParams, BrandRow, Industry, Paginated, SortValue } from './types';
import { parseParams, toSearch, withFilterChange, withPage } from './urlState';

export type IndustriesState =
  | { status: 'loading' }
  | { status: 'ready'; industries: Industry[] }
  | { status: 'error' };

export interface BrandListState {
  params: BrandListParams;
  // Last successful response. Kept while a refresh is in flight so cards stay visible.
  data: Paginated<BrandRow> | null;
  // A request is in flight. With data === null this is the initial load (skeletons);
  // with data present it is a refresh (old cards dimmed, aria-busy).
  loading: boolean;
  error: boolean;
  industries: IndustriesState;
  // Text for the polite live region. Empty until the first result arrives.
  announcement: string;
  setIndustries: (slugs: readonly string[]) => void;
  setSort: (sort: SortValue) => void;
  setPage: (page: number) => void;
  clearFilters: () => void;
  retryBrands: () => void;
  retryIndustries: () => void;
}

function readUrl(): BrandListParams {
  return parseParams(window.location.search);
}

function announce(data: Paginated<BrandRow>): string {
  if (data.count === 0) {
    return 'No brands match these filters';
  }
  return data.count === 1 ? '1 brand found' : `${data.count} brands found`;
}

export function useBrandListState(): BrandListState {
  const [params, setParamsState] = useState<BrandListParams>(readUrl);
  const [data, setData] = useState<Paginated<BrandRow> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [announcement, setAnnouncement] = useState('');
  const [industries, setIndustriesState] = useState<IndustriesState>({ status: 'loading' });
  const [brandsAttempt, setBrandsAttempt] = useState(0);
  const [industriesAttempt, setIndustriesAttempt] = useState(0);

  // Back and Forward: re-read the URL.
  useEffect(() => {
    const onPopState = () => setParamsState(readUrl());
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  // Brands: re-fetch on every params change or retry. The cleanup aborts the previous
  // request, so a superseded response can never overwrite a newer one.
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(false);
    fetchBrands(params, controller.signal)
      .then((result) => {
        setData(result);
        setAnnouncement(announce(result));
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) {
          return;
        }
        setError(true);
        setLoading(false);
      });
    return () => controller.abort();
  }, [params, brandsAttempt]);

  // Industries load separately; a failure only affects the filter panel (DEC-058).
  useEffect(() => {
    const controller = new AbortController();
    setIndustriesState({ status: 'loading' });
    fetchIndustries(controller.signal)
      .then((list) => setIndustriesState({ status: 'ready', industries: list }))
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) {
          return;
        }
        setIndustriesState({ status: 'error' });
      });
    return () => controller.abort();
  }, [industriesAttempt]);

  const commit = useCallback((next: BrandListParams) => {
    const url = `${window.location.pathname}${toSearch(next)}`;
    window.history.pushState(null, '', url);
    setParamsState(next);
  }, []);

  return {
    params,
    data,
    loading,
    error,
    industries,
    announcement,
    setIndustries: (slugs) => commit(withFilterChange(params, { industries: slugs })),
    setSort: (sort) => commit(withFilterChange(params, { sort })),
    setPage: (page) => commit(withPage(params, page)),
    clearFilters: () => commit(withFilterChange(params, { industries: [] })),
    retryBrands: () => setBrandsAttempt((n) => n + 1),
    retryIndustries: () => setIndustriesAttempt((n) => n + 1),
  };
}
