import { useEffect, useState } from "react";
import { api, ErroreApi, type FormatoEsportazione } from "../api";

const PARTI: [string, string][] = [
  ["riepilogo", "Riepilogo del mese"], ["movimenti", "Tutti i movimenti"], ["grafici", "Grafici"],
  ["acquisti", "Acquisti online"], ["categorie", "Categorie e regole"],
];
const FORMATI: { id: FormatoEsportazione | "gsheet"; nome: string; spiegazione: string; spento?: boolean }[] = [
  { id: "pdf", nome: "PDF", spiegazione: "da leggere o stampare, con i grafici" },
  { id: "xlsx", nome: "Excel", spiegazione: "un foglio per mese + riepilogo" },
  { id: "gsheet", nome: "Google Fogli", spiegazione: "spento: manderebbe i dati a Google (solo se lo chiedi tu)", spento: true },
  { id: "csv", nome: "CSV", spiegazione: "solo movimenti, per altri programmi" },
  { id: "ods", nome: "LibreOffice", spiegazione: "foglio di calcolo aperto" },
];

/** "Esporta i mesi" (tavola: Impostazioni > File ed email): mesi, cosa includere, tipo di file. */
export function Esporta({ avvisa }: { avvisa: (messaggio: string) => void }) {
  const [mesi, setMesi] = useState<{ mese: string; nome: string }[] | null>(null);
  const [scelti, setScelti] = useState<string[]>([]);
  const [parti, setParti] = useState<string[]>(["riepilogo", "movimenti", "grafici", "acquisti"]);
  const [formato, setFormato] = useState<FormatoEsportazione>("xlsx");
  const [fatto, setFatto] = useState("");
  const [occupato, setOccupato] = useState(false);

  useEffect(() => {
    api.mesiDaEsportare().then((m) => {
      if (!Array.isArray(m) || !m.every((x) => typeof x?.mese === "string" && typeof x?.nome === "string")) return;
      setMesi(m);
      setScelti(m.slice(0, 2).map((x) => x.mese)); // come nella tavola: gli ultimi due mesi
    }).catch(() => setMesi(null));
  }, []);

  if (!mesi) return null;
  const inverti = (lista: string[], valore: string) => (lista.includes(valore) ? lista.filter((x) => x !== valore) : [...lista, valore]);
  const pillola = (attiva: boolean) => ({
    minHeight: 40, padding: "0 14px", borderRadius: 999, fontSize: 14, fontWeight: 600, cursor: "pointer",
    border: `1px solid ${attiva ? "var(--chipOn)" : "var(--line)"}`, background: attiva ? "var(--chipOn)" : "var(--card)", color: attiva ? "var(--chipOnInk)" : "var(--ink)",
  });

  const esporta = async () => {
    setFatto("");
    if (!scelti.length) return avvisa("Scegli almeno un mese.");
    if (!parti.length && formato !== "csv") return avvisa("Scegli almeno una cosa da includere.");
    setOccupato(true);
    try {
      const ordinati = mesi.map((m) => m.mese).filter((m) => scelti.includes(m));
      const r = await api.esporta(ordinati, PARTI.map(([id]) => id).filter((id) => parti.includes(id)), formato);
      setFatto(r.nome);
      avvisa(`File creato: ${r.nome} (in Documenti › Portafoglio › Esportazioni).`);
    } catch (e) {
      avvisa(e instanceof ErroreApi ? e.message : "Il motore non risponde.");
    } finally {
      setOccupato(false);
    }
  };

  return (
    <div className="scheda">
      <h2>Esporta i mesi</h2>
      <span className="sottotitolo">Scegli i mesi, cosa includere e il tipo di file. Il file resta sul PC, in Documenti › Portafoglio › Esportazioni.</span>
      <span className="nota">Mesi</span>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {mesi.map((m) => (
          <button key={m.mese} type="button" aria-pressed={scelti.includes(m.mese)} onClick={() => setScelti(inverti(scelti, m.mese))}
            style={pillola(scelti.includes(m.mese))}>{m.nome}</button>
        ))}
      </div>
      <span className="nota">Cosa includere</span>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {PARTI.map(([id, nome]) => (
          <button key={id} type="button" aria-pressed={parti.includes(id)} onClick={() => setParti(inverti(parti, id))}
            style={pillola(parti.includes(id))}>{nome}</button>
        ))}
      </div>
      <span className="nota">Tipo di file</span>
      <div role="radiogroup" aria-label="Tipo di file" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8 }}>
        {FORMATI.map((f) => {
          const scelto = f.id === formato;
          return (
            <label key={f.id} style={{ display: "flex", gap: 8, alignItems: "flex-start", padding: "12px 14px", borderRadius: 12, cursor: f.spento ? "not-allowed" : "pointer",
              opacity: f.spento ? 0.55 : 1, border: `1px solid ${scelto ? "var(--chipOn)" : "var(--line)"}`, background: scelto ? "var(--chipOn)" : "var(--card)", color: scelto ? "var(--chipOnInk)" : "var(--ink)" }}>
              <input type="radio" name="formato" value={f.id} checked={scelto} disabled={f.spento}
                onChange={() => { if (!f.spento) { setFormato(f.id as FormatoEsportazione); setFatto(""); } }} style={{ marginTop: 3 }} />
              <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                <strong style={{ fontSize: 14 }}>{f.nome}</strong>
                <span style={{ fontSize: 12, opacity: 0.8 }}>{f.spiegazione}</span>
              </span>
            </label>
          );
        })}
      </div>
      {formato === "csv" && <span className="nota">Nota: il CSV contiene solo i movimenti, senza riepilogo né grafici.</span>}
      {formato === "ods" && parti.includes("grafici") && <span className="nota">Nota: nel file LibreOffice i grafici non ci sono (solo tabelle). Per i grafici scegli PDF o Excel.</span>}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <button type="button" className="bottone" disabled={occupato} onClick={esporta}>Esporta</button>
        {fatto && (
          <a className="bottone secondario" href={`/api/esporta/file?nome=${encodeURIComponent(fatto)}`} target="_blank" rel="noopener noreferrer"
            aria-label={`Apri ${fatto}`} style={{ display: "inline-flex", alignItems: "center", textDecoration: "none" }}>Apri il file</a>
        )}
      </div>
    </div>
  );
}
