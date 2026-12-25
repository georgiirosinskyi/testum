// The name of the app with the "T" of its icon (assets/icon.svg). It takes the
// size and the color of the text around it; the answer box is always yellow.
export function Logo() {
  return (
    <span className="logo" role="img" aria-label="Testum">
      <svg viewBox="0 0 11 10" aria-hidden="true">
        <path d="M0 0H7V10H4V3H0Z" fill="currentColor" />
        <path d="M8 0H11V3H8Z" fill="#ffb020" />
      </svg>
      <span aria-hidden="true">estum</span>
    </span>
  );
}
