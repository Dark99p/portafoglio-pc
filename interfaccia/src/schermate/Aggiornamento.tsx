import { useCallback, useEffect, useState } from "react";
import { api, ErroreApi, type StatoAggiornamenti } from "../api";

const MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];
const GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"];
// ogni mezz'ora: le 3 di notte, la sera dopo il lavoro, la domenica pomeriggio...
const ORE = Array.from({ length: 48 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);

function quando(iso: string): string {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)} ${iso.slice(11, 16)}`;
}

/** Scheda Aggiornamento: quando gira, se è attivo, cronologia, "Aggiorna adesso", dove sono i PDF. */
export function Aggiornamento({ avvisa }: { avvisa: (messaggio: string) => void }) {
  const [stato, setStato] = useState<StatoAggiornamenti | null>(null);
  const [occupato, setOccupato] = useState(false);
  const [giorno, setGiorno] = useState(0);
  const [ora, setOra] = useState("03:00");

  const carica = useCallback(() => {
    api.aggiornamenti().then((s) => {
      if (!s || !Array.isArray(s.ultimi)) return setStato(null);
      setStato(s);
      setGiorno(s.giorno ?? 0);
      setOra(s.ora ?? "03:00");
    }).catch(() => setStato(null));
  }, []);
  useEffect(() => carica(), [carica]);

  if (!stato) return null;
  const prossimo = stato.prossimo;
  // giorno della settimana del prossimo aggiornamento (0 = lunedì), dalla data stessa
  const giornoProssimo = (new Date(`${prossimo.slice(0, 10)}T12:00:00`).getDay() + 6) % 7;
  const etichettaProssimo = `Prossimo: ${GIORNI[giornoProssimo]} ${Number(prossimo.slice(8, 10))} ${MESI[Number(prossimo.slice(5, 7)) - 1]} alle ${prossimo.slice(11, 16)}`;
  const cambiato = !stato.pianificato || giorno !== (stato.giorno ?? 0) || ora !== (stato.ora ?? "03:00");

  const salva = async () => {
    setOccupato(true);
    try {
      await api.pianifica(giorno, ora);
      avvisa(`Aggiornamento automatico: ogni ${GIORNI[giorno]} alle ${ora}.`);
    } catch (e) {
      avvisa(e instanceof ErroreApi ? e.message : "Il motore non risponde.");
    } finally {
      setOccupato(false);
      carica();
    }
  };

  const aggiornaOra = async () => {
    setOccupato(true);
    try {
      const r = await api.aggiornaOra();
      const report = r.report.length ? `, ${r.report.length} ${r.report.length === 1 ? "report creato" : "report creati"}` : "";
      avvisa(`Aggiornato: ${r.nuovi} ${r.nuovi === 1 ? "movimento nuovo" : "movimenti nuovi"}${report}.`);
    } catch (e) {
      avvisa(e instanceof ErroreApi ? e.message : "Il motore non risponde.");
    } finally {
      setOccupato(false);
      carica();
    }
  };

  return (
    <div className="griglia">
      <div className="scheda">
        <h2>Quando</h2>
        <span className="sottotitolo">
          {stato.pianificato
            ? `Attivo: ogni ${GIORNI[stato.giorno ?? 0]} alle ${stato.ora ?? "03:00"}`
            : "Non ancora attivo: scegli giorno e ora e premi Attiva."}
        </span>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
          <label className="campo">Giorno
            <select value={giorno} onChange={(e) => setGiorno(Number(e.target.value))}>
              {GIORNI.map((g, i) => <option key={g} value={i}>{g}</option>)}
            </select>
          </label>
          <label className="campo">Ora
            <select value={ora} onChange={(e) => setOra(e.target.value)}>
              {ORE.map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          </label>
          <button type="button" className="bottone" disabled={occupato || !cambiato} onClick={salva}>
            {stato.pianificato ? "Salva" : "Attiva"}
          </button>
        </div>
        {stato.pianificato && <span className="nota">{etichettaProssimo}</span>}
        <span className="nota">
          L'app imposta un'operazione pianificata di Windows solo per il tuo utente, senza privilegi di amministratore.
          Il report copre sempre l'ultima settimana completa, da lunedì a domenica.
        </span>
        <span className="nota">
          Se il PC è in sospensione si risveglia; se è spento, l'aggiornamento parte alla prossima accensione e recupera le settimane perse.
          Con la password attiva, di notte i movimenti restano chiusi in una cassetta cifrata: report e PDF nascono quando apri l'app.
        </span>
        <button type="button" className="bottone" style={{ alignSelf: "flex-start" }} disabled={occupato} onClick={aggiornaOra}>Aggiorna adesso</button>
      </div>

      <div className="scheda">
        <h2>Ultimi aggiornamenti</h2>
        {stato.ultimi.length === 0 ? <span className="vuoto">Nessun aggiornamento ancora.</span> : (
          <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6, fontSize: 14 }}>
            {stato.ultimi.map((u) => (
              <li key={u.inizio + u.fine}>
                {u.esito === "ok"
                  ? `${quando(u.inizio)} · ${u.nuovi} ${u.nuovi === 1 ? "movimento nuovo" : "movimenti nuovi"}`
                  : `${quando(u.inizio)} · Non riuscito: ${u.messaggio}`}
              </li>
            ))}
          </ul>
        )}
        <span className="nota">I PDF del report sono in: {stato.cartella_report}</span>
      </div>
    </div>
  );
}
