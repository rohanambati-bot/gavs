/** The mark: a jeweller's balance in gold thread on bahi-red cloth. */
export function BrandMark({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden className="shrink-0">
      <rect x="1" y="1" width="38" height="38" rx="11" fill="#8e1c17" />
      <rect x="1" y="1" width="38" height="38" rx="11" fill="url(#hgh-sheen)" />
      <g fill="none" stroke="#e9c46a" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M20 9v20" />
        <path d="M11 13h18" />
        <path d="M11 13l-4 9h8z" />
        <path d="M29 13l-4 9h8z" />
        <path d="M14 31h12" />
      </g>
      <circle cx="20" cy="9" r="1.8" fill="#e9c46a" />
      <defs>
        <linearGradient id="hgh-sheen" x1="0" y1="0" x2="40" y2="40">
          <stop offset="0" stopColor="#fff" stopOpacity="0.14" />
          <stop offset="0.6" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
      </defs>
    </svg>
  );
}

export function Wordmark({ sub }: { sub?: string }) {
  return (
    <div className="flex items-center gap-2.5">
      <BrandMark />
      <div className="leading-tight">
        <div className="font-display text-[17px] font-semibold tracking-tight text-ink">Har Gram Hisab</div>
        {sub && <div className="text-xs text-muted">{sub}</div>}
      </div>
    </div>
  );
}
