// Industry filter for <BrandList /> (DEC-057, DEC-058). Native checkboxes inside a fieldset
// with a legend, so keyboard and screen-reader support come from the browser. The industry
// list is editor-owned data, so it arrives as a prop and is never hard-coded (DEC-056).
// Its failure has its own message and retry, and never affects the brand list (DEC-058).

import type { ReactNode } from 'react';

import type { IndustriesState } from './useBrandListState';
import type { Industry } from './types';

export interface IndustryFilterProps {
  status: IndustriesState;
  selected: string[];
  onChange: (slugs: string[]) => void;
  onRetry: () => void;
}

export function IndustryFilter({ status, selected, onChange, onRetry }: IndustryFilterProps): ReactNode {
  if (status.status === 'loading') {
    return <p className="brand-list__filter-status">Loading industries…</p>;
  }

  if (status.status === 'error') {
    return (
      <div className="brand-list__filter-error" role="alert">
        <p>We couldn&apos;t load the industry filter.</p>
        <button type="button" onClick={onRetry}>
          Try again
        </button>
      </div>
    );
  }

  const toggle = (industry: Industry, checked: boolean) =>
    onChange(
      checked
        ? [...selected, industry.slug]
        : selected.filter((slug) => slug !== industry.slug),
    );

  return (
    <fieldset className="brand-list__filter">
      <legend>Industry</legend>
      {status.industries.map((industry) => (
        <label key={industry.slug} className="brand-list__filter-option">
          <input
            type="checkbox"
            checked={selected.includes(industry.slug)}
            onChange={(event) => toggle(industry, event.target.checked)}
          />
          {industry.name} ({industry.brand_count})
        </label>
      ))}
    </fieldset>
  );
}
