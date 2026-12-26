type Props = { d: string; size?: number };

export function Icon({ d, size = 16 }: Props) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <path d={d} />
    </svg>
  );
}

export const Chevron = ({ up = false }) => <Icon d={up ? 'M6 15l6-6 6 6' : 'M6 9l6 6 6-6'} />;
export const Cross = () => <Icon size={13} d="M6 6l12 12M18 6L6 18" />;
export const Search = () => <Icon size={20} d="M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14M20 20l-4-4" />;
export const Dots = () => <Icon size={20} d="M5 12h.01M12 12h.01M19 12h.01" />;
export const SortArrow = ({ state }: { state: 'none' | 'ascending' | 'descending' }) => (
  <Icon
    size={14}
    d={{ none: 'M8 9l4-4 4 4M8 15l4 4 4-4', ascending: 'M12 19V5M6 11l6-6 6 6', descending: 'M12 5v14M6 13l6 6 6-6' }[state]}
  />
);
