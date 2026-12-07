export function InterruttoreTema({ scuro, cambia }: { scuro: boolean; cambia: () => void }) {
  return (
    <button type="button" role="switch" aria-checked={scuro} aria-label="Tema scuro" title={scuro ? "Tema scuro: tocca per il chiaro" : "Tema chiaro: tocca per lo scuro"} onClick={cambia} className="tema">
      <span aria-hidden="true" className="tema-pomello" />
      <span className="tema-icona tema-sole">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
      </span>
      <span className="tema-icona tema-luna">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" />
        </svg>
      </span>
    </button>
  );
}
