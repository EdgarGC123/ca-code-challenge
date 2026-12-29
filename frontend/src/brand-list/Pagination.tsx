// Pagination for <BrandList /> (DEC-049, DEC-058). A <nav> landmark with native Previous and
// Next buttons. Each button is disabled at its end, and the current page is marked with
// aria-current so assistive technology announces it. Page numbers come from the API's
// next/previous links, so the component never assumes a page size.

import type { ReactNode } from 'react';

export interface PaginationProps {
  page: number;
  hasPrevious: boolean;
  hasNext: boolean;
  onPage: (page: number) => void;
}

export function Pagination({ page, hasPrevious, hasNext, onPage }: PaginationProps): ReactNode {
  return (
    <nav className="brand-list__pagination" aria-label="Brand pages">
      <button type="button" disabled={!hasPrevious} onClick={() => onPage(page - 1)}>
        Previous
      </button>
      <span className="brand-list__current-page" aria-current="page">
        Page {page}
      </span>
      <button type="button" disabled={!hasNext} onClick={() => onPage(page + 1)}>
        Next
      </button>
    </nav>
  );
}
