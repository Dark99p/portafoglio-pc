import { ErroreApi } from "../api";

/** Avviso quando i dati non arrivano: meglio dirlo che mostrare zeri che sembrano veri. */
export function AvvisoErrore({ errore }: { errore: unknown }) {
  if (!errore) return null;
  const dettaglio =
    errore instanceof ErroreApi && errore.stato === 503
      ? "il database è bloccato (manca la chiave o il database di sviluppo)."
      : errore instanceof ErroreApi
        ? errore.message
        : "il motore non risponde. Avvialo con python -m portafoglio.web.";
  return (
    <div role="alert" style={{ background: "var(--warnBg)", border: "1px solid var(--warnLine)", color: "var(--warnInk)", borderRadius: 12, padding: "12px 16px", fontSize: 14 }}>
      Non riesco a leggere i dati: {dettaglio}
    </div>
  );
}
