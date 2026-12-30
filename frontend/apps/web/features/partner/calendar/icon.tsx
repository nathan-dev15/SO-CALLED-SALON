const PATHS = {
  scissors: 'M3 6a3 3 0 1 0 6 0a3 3 0 1 0-6 0M3 18a3 3 0 1 0 6 0a3 3 0 1 0-6 0M8 8l13 13M8 16 21 3M14 10l-2 2',
  store: 'M3 10h18l-2-6H5zM4 10v11h16V10M9 21v-7h6v7',
  left: 'm15 5-7 7 7 7',
  right: 'm9 5 7 7-7 7',
  down: 'm6 9 6 6 6-6',
  close: 'M6 6l12 12M18 6 6 18',
} as const;

export function Icon({name, size = 19, weight = 1.7, className = ''}: {name: keyof typeof PATHS; size?: number; weight?: number; className?: string}) {
  return (
    <svg className={`flex-none ${className}`} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={weight} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
