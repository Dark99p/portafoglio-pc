import { useState } from "react";
import { LUNGHEZZA_MINIMA, requisitiMancanti, valutaPassword } from "./sicurezza";

const OCCHIO = (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />
  </svg>
);
const OCCHIO_BARRATO = (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 3l18 18" /><path d="M10.6 5.1A10.8 10.8 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6A17 17 0 0 0 2 12s3.5 7 10 7a10 10 0 0 0 5.4-1.6" /><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
  </svg>
);

/** Campo password con il suo occhio (mostra/nasconde solo questo campo), come nella tavola v19l. */
export function CampoPassword({ etichetta, valore, cambia, invio, completamento = "new-password", inRiga = false }: {
  etichetta: string; valore: string; cambia: (v: string) => void; invio?: () => void; completamento?: string; inRiga?: boolean;
}) {
  const [visibile, setVisibile] = useState(false);
  const nomeOcchio = `${visibile ? "Nascondi" : "Mostra"} ${etichetta === "Password" ? "la password" : etichetta.toLowerCase()}`;
  return (
    // "flex: 1 1 200px" solo dentro una riga: in una colonna diventerebbe 200 px di altezza
    <label className="campo" style={inRiga ? { flex: "1 1 200px" } : undefined}>
      {etichetta}
      <span style={{ position: "relative", display: "block" }}>
        <input type={visibile ? "text" : "password"} value={valore} autoComplete={completamento} onChange={(e) => cambia(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && invio) { e.preventDefault(); invio(); } }}
          style={{ width: "100%", boxSizing: "border-box", paddingRight: 48 }} />
        <button type="button" aria-label={nomeOcchio} title={nomeOcchio} aria-pressed={visibile} onClick={() => setVisibile(!visibile)}
          style={{ position: "absolute", right: 2, top: "50%", transform: "translateY(-50%)", width: 44, height: 40, border: 0, borderRadius: 8, background: "transparent", color: "var(--ink2)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
          {visibile ? OCCHIO_BARRATO : OCCHIO}
        </button>
      </span>
    </label>
  );
}

/** Nuova password + ripeti, con barra di sicurezza e requisiti che si spuntano. */
export function NuovaPassword({ prima, seconda, setPrima, setSeconda, invio }: {
  prima: string; seconda: string; setPrima: (v: string) => void; setSeconda: (v: string) => void; invio?: () => void;
}) {
  const v = valutaPassword(prima);
  const mancano = requisitiMancanti(prima);
  const requisiti = [
    [`Almeno ${LUNGHEZZA_MINIMA} caratteri`, !mancano.includes(`Almeno ${LUNGHEZZA_MINIMA} caratteri`)],
    ["Almeno una lettera", !mancano.includes("Almeno una lettera")],
    ["Almeno un numero", !mancano.includes("Almeno un numero")],
    ["Almeno un simbolo (es. ! ? # @)", !mancano.includes("Almeno un simbolo")],
    ["Le due password coincidono", prima.length > 0 && prima === seconda],
  ] as const;
  return (
    <>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <CampoPassword etichetta="Password" valore={prima} cambia={setPrima} invio={invio} inRiga />
        <CampoPassword etichetta="Ripeti la password" valore={seconda} cambia={setSeconda} invio={invio} inRiga />
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <div role="meter" aria-label="Sicurezza della password" aria-valuemin={0} aria-valuemax={4} aria-valuenow={v.livello} aria-valuetext={v.etichetta} style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 4 }}>
          {[1, 2, 3, 4].map((n) => (
            <span key={n} style={{ height: 8, borderRadius: 999, transition: "background .3s ease", background: prima && n <= Math.max(1, v.livello) ? v.colore : "var(--line)" }} />
          ))}
        </div>
        <span style={{ fontSize: 13, color: "var(--ink2)" }}>Sicurezza: <strong style={{ color: "var(--ink)" }}>{v.etichetta}</strong>{prima ? ` · ${v.consiglio}` : ""}</span>
      </div>
      <ul aria-label="Requisiti della password" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: "6px 14px", fontSize: 13 }}>
        {requisiti.map(([testo, ok]) => (
          <li key={testo} style={{ display: "flex", alignItems: "center", gap: 6, color: ok ? "var(--ink)" : "var(--ink3)" }}>
            <span aria-hidden="true" style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 18, height: 18, borderRadius: "50%", fontSize: 11, fontWeight: 700, background: ok ? "var(--pos)" : "var(--line)", color: ok ? "var(--card)" : "var(--ink3)" }}>{ok ? "✓" : "•"}</span>
            {testo}
          </li>
        ))}
      </ul>
    </>
  );
}
