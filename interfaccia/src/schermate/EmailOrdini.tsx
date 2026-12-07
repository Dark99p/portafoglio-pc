import { useCallback, useEffect, useState } from "react";
import { api, ErroreApi, type CasellaEmail } from "../api";
import { CampoPassword } from "../CampiPassword";

const MOSTRATE = 4;

function dataItaliana(iso: string): string {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;
}

function stato(c: CasellaEmail): { colore: string; testo: string } {
  if (c.esito.startsWith("errore")) return { colore: "var(--neg)", testo: `ultima lettura non riuscita` };
  if (!c.ultima_lettura) return { colore: "var(--prev)", testo: "non ancora letta" };
  return { colore: "#16a34a", testo: `letta il ${dataItaliana(c.ultima_lettura)}` };
}

/** Riquadro "Email degli ordini online": caselle come etichette (tavola v19h), aggiunta, lettura. */
export function EmailOrdini({ avvisa }: { avvisa: (messaggio: string) => void }) {
  const [caselle, setCaselle] = useState<CasellaEmail[] | null>(null);
  const [tutte, setTutte] = useState(false);
  const [indirizzo, setIndirizzo] = useState("");
  const [password, setPassword] = useState("");
  const [server, setServer] = useState("");
  const [occupato, setOccupato] = useState(false);

  const carica = useCallback(() => {
    // una risposta inattesa (motore vecchio o non raggiungibile) nasconde il riquadro invece di rompere la pagina
    const valida = (c: unknown): c is CasellaEmail[] =>
      Array.isArray(c) && c.every((x) => typeof x?.indirizzo === "string" && typeof x?.esito === "string");
    api.caselleEmail().then((c) => setCaselle(valida(c) ? c : null)).catch(() => setCaselle(null));
  }, []);
  useEffect(() => carica(), [carica]);

  const fai = async (azione: () => Promise<string>) => {
    setOccupato(true);
    try {
      avvisa(await azione());
    } catch (e) {
      avvisa(e instanceof ErroreApi ? e.message : "Il motore non risponde.");
    } finally {
      setOccupato(false);
      carica();
    }
  };

  if (!caselle) return null;
  const visibili = tutte ? caselle : caselle.slice(0, MOSTRATE);
  const aggiungi = () => fai(async () => {
    const nuova = indirizzo.trim();
    await api.aggiungiCasella(nuova, password, server.trim() || undefined);
    setIndirizzo("");
    setPassword("");
    setServer("");
    return `Casella ${nuova} aggiunta: l'app ha potuto entrare.`;
  });

  return (
    <div className="scheda">
      <h2>Email degli ordini online</h2>
      <span className="sottotitolo">
        Per sapere cosa hai comprato: l'app legge sul PC solo le email di conferma degli ordini, senza segnarle come lette,
        e tiene solo negozio, data, totale e articoli. Il testo delle email non viene salvato.
      </span>
      <span className="nota">{caselle.length} {caselle.length === 1 ? "casella" : "caselle"}</span>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {visibili.map((c) => {
          const s = stato(c);
          return (
            <span key={c.id} title={`${c.indirizzo} · ${s.testo}`}
              style={{ display: "inline-flex", alignItems: "center", gap: 8, maxWidth: 280, padding: "6px 6px 6px 12px", borderRadius: 999, background: "var(--chip)", fontSize: 13 }}>
              <span className="pallino" style={{ background: s.colore }} aria-hidden="true" />
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{c.indirizzo}</span>
              <button type="button" aria-label={`Togli ${c.indirizzo}`} disabled={occupato}
                onClick={() => fai(async () => { await api.togliCasella(c.id); return `${c.indirizzo} tolta: gli ordini già letti restano.`; })}
                style={{ border: 0, background: "transparent", color: "var(--ink2)", cursor: "pointer", minWidth: 28, minHeight: 28, borderRadius: 999, fontSize: 16 }}>×</button>
            </span>
          );
        })}
        {caselle.length > MOSTRATE && (
          <button type="button" className="bottone secondario" onClick={() => setTutte(!tutte)}>
            {tutte ? "Mostra meno" : `Mostra tutte (${caselle.length})`}
          </button>
        )}
      </div>
      {caselle.length > 0 && (
        <button type="button" className="bottone" style={{ alignSelf: "flex-start" }} disabled={occupato} onClick={() => fai(async () => {
          const r = await api.leggiEmail();
          const errori = r.errori.length ? ` Problemi: ${r.errori.join("; ")}.` : "";
          return `Email lette: ${r.ordini} ${r.ordini === 1 ? "ordine nuovo" : "ordini nuovi"}, ${r.abbinati} abbinati ai movimenti.${errori}`;
        })}>Leggi adesso</button>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 8, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
        <span style={{ fontSize: 13, fontWeight: 600 }}>Aggiungi una casella</span>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
          <label className="campo" style={{ flex: "1 1 200px" }}>Indirizzo email
            <input type="email" value={indirizzo} onChange={(e) => setIndirizzo(e.target.value)} placeholder="nome@gmail.com" autoComplete="off" />
          </label>
          <CampoPassword etichetta="Password per le app" valore={password} cambia={setPassword} invio={aggiungi} completamento="off" inRiga />
          <label className="campo" style={{ flex: "1 1 160px" }}>Server IMAP (facoltativo)
            <input type="text" value={server} onChange={(e) => setServer(e.target.value)} placeholder="proposto in automatico" />
          </label>
        </div>
        <button type="button" className="bottone secondario" style={{ alignSelf: "flex-start" }} disabled={occupato || !indirizzo.trim() || !password}
          onClick={aggiungi}>Aggiungi la casella</button>
        <span className="nota">
          Gmail: serve la verifica in due passaggi; poi su myaccount.google.com/apppasswords crei una "password per le app" da 16 lettere e la incolli qui.
          Non usare la password normale della casella. Server proposto in automatico per Gmail, Outlook/Hotmail, Libero, iCloud, Yahoo e Virgilio.
        </span>
      </div>
    </div>
  );
}
