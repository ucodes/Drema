// Маскот «Дрёмы» — сонный месяц-соня (оригинальная иллюстрация)
export default function Mascot({ size = 64, awake = false }: { size?: number; awake?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 120 120" aria-label="Дрёма">
      <defs>
        <radialGradient id="glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f4c95d" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#f4c95d" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="60" cy="60" r="58" fill="url(#glow)" />
      <path d="M74 18a42 42 0 1 0 28 66A34 34 0 0 1 74 18z" fill="#f4c95d" />
      {awake ? (
        <>
          <circle cx="52" cy="58" r="4" fill="#2a2206" />
          <circle cx="70" cy="62" r="4" fill="#2a2206" />
        </>
      ) : (
        <>
          <path d="M46 58q6 5 12 0" stroke="#2a2206" strokeWidth="3" fill="none" strokeLinecap="round" />
          <path d="M64 62q6 5 12 0" stroke="#2a2206" strokeWidth="3" fill="none" strokeLinecap="round" />
        </>
      )}
      <circle cx="46" cy="70" r="4" fill="#ff9b8a" opacity="0.6" />
      <path d="M56 76q5 4 10 0" stroke="#2a2206" strokeWidth="2.5" fill="none" strokeLinecap="round" />
      <path d="M84 30c4-6 10-8 16-6-3 2-4 5-4 8" fill="#5b6cff" />
      <circle cx="100" cy="26" r="4" fill="#eef0ff" />
      {!awake && (
        <g fill="#9aa3d1" fontFamily="sans-serif" fontWeight="700">
          <text x="92" y="58" fontSize="12">z</text>
          <text x="100" y="46" fontSize="9">z</text>
        </g>
      )}
    </svg>
  )
}
