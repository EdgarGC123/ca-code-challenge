// Sort control for <BrandList /> (DEC-050, DEC-058). A labelled native <select>. Every option
// value comes from the SORT_VALUES allow-list in types.ts, and the labels map to it exhaustively,
// so adding a sort fails the typecheck until it has a label.

import type { ReactNode } from 'react';
import { useId } from 'react';

import type { SortValue } from './types';
import { SORT_VALUES } from './types';

const SORT_LABELS: Record<SortValue, string> = {
  '-average_rating': 'Highest rated',
  average_rating: 'Lowest rated',
  '-review_count': 'Most reviewed',
  review_count: 'Fewest reviewed',
  name: 'Name A–Z',
  '-name': 'Name Z–A',
};

export interface SortControlProps {
  value: SortValue;
  onChange: (sort: SortValue) => void;
}

export function SortControl({ value, onChange }: SortControlProps): ReactNode {
  const id = useId();
  return (
    <div className="brand-list__sort">
      <label htmlFor={id}>Sort by</label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value as SortValue)}
      >
        {SORT_VALUES.map((sort) => (
          <option key={sort} value={sort}>
            {SORT_LABELS[sort]}
          </option>
        ))}
      </select>
    </div>
  );
}
