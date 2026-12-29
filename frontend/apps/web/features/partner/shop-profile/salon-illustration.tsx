const chairs = [80, 240, 400];

/** Three mirrors and chairs, shown until the shop has a banner. Colours are SVG attributes: the CSP forbids styles. */
export function SalonIllustration({className}: {className?: string}) {
  return (
    <svg viewBox="0 0 480 200" aria-hidden="true" focusable="false" className={className}>
      <rect width="480" height="200" fill="#dfe6d2" />
      <rect y="164" width="480" height="36" fill="#c3cfb4" />
      {chairs.map((x) => (
        <g key={x} transform={`translate(${x} 0)`}>
          <rect x="-41" y="16" width="82" height="96" rx="41" fill="#748477" />
          <rect x="-34" y="23" width="68" height="82" rx="34" fill="#f4f3ed" />
          <path d="M-18 82 18 40M-6 90 24 55" stroke="#dfe6d2" strokeWidth="5" strokeLinecap="round" />
          <rect x="-54" y="116" width="108" height="7" rx="3.5" fill="#263a2a" />
          <rect x="-23" y="84" width="46" height="54" rx="12" fill="#34513c" />
          <rect x="-34" y="112" width="9" height="32" rx="4.5" fill="#263a2a" />
          <rect x="25" y="112" width="9" height="32" rx="4.5" fill="#263a2a" />
          <rect x="-30" y="134" width="60" height="15" rx="7.5" fill="#263a2a" />
          <rect x="-4" y="149" width="8" height="22" fill="#748477" />
          <rect x="-22" y="170" width="44" height="7" rx="3.5" fill="#263a2a" />
        </g>
      ))}
    </svg>
  );
}
