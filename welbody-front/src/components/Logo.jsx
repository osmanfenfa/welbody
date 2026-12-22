// The Welbody mark, drawn from the supplied logo so it stays sharp at any size.
// tone="light" is the original (navy + sky) for light backgrounds;
// tone="dark" brightens the navy so it still reads on the dark login screen.
const TONES = {
  light: { left: '#0b2a63', right: '#4fb8f7' },
  dark:  { left: '#1c4fb8', right: '#2fa9f6' },
}

export default function Logo({ className = 'h-10 w-auto', tone = 'light', title = 'Welbody' }) {
  const c = TONES[tone] || TONES.light
  return (
    <svg viewBox="0 0 478 573" className={className} role="img" aria-label={title}>
      <polygon fill={c.left} points="5,17 91,17 91,385 231,253 231,17 316,17 316,275 7,568" />
      <polygon fill={c.right} points="402,5 473,5 473,536 167,536 167,465 227,408 227,467 402,467" />
    </svg>
  )
}
