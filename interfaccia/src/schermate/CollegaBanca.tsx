import { useCallback, useEffect, useState } from "react";
import { api, ErroreApi, type StatoBanca } from "../api";

// Paesi delle banche di Enable Banking; nella sandbox la banca di prova è "Mock ASPSP" (Finlandia).
// Con le banche vere (produzione) la Finlandia di prova non serve e si parte dall'Italia.
const PAESI: [string, string][] = [["FI", "Finlandia (banche di prova)"], ["IT", "Italia (anche Revolut e Buddy Bank)"], ["LT", "Lituania"]];
const paesiPer = (sandbox: boolean) => (sandbox ? PAESI : PAESI.filter(([codice]) => codice !== "FI"));

function dataItaliana(iso: string): string {
  const [anno, mese, giorno] = iso.split("-");
  return `${giorno}/${mese}/${anno}`;
}

/** Collegamento con Enable Banking: apri la banca, autorizza, incolla l'indirizzo di ritorno. */
export function CollegaBanca({ dopo, avvisa }: { dopo: () => void; avvisa: (messaggio: string) => void }) {
  const [stato, setStato] = useState<StatoBanca | null>(null);
  const [paeseScelto, setPaese] = useState<string | null>(null);
  const [banche, setBanche] = useState<string[] | null>(null);
  const [banca, setBanca] = useState("");
  const [aperta, setAperta] = useState("");
  const [pagina, setPagina] = useState("");
  const [indirizzo, setIndirizzo] = useState("");
  const [occupato, setOccupato] = useState(false);
  const [esito, setEsito] = useState("");

  const carica = useCallback(() => {
    // una risposta inattesa (motore vecchio o non raggiungibile) nasconde la scheda invece di rompere la pagina
    api.statoBanca().then((r) => setStato(r && Array.isArray(r.collegamenti) ? r : null)).catch(() => setStato(null));
  }, []);
  useEffect(() => carica(), [carica]);

  const apri = async (nome: string, codicePaese: string) => {
    const { url } = await api.collegaBanca(nome, codicePaese);
    window.open(url, "_blank", "noopener,noreferrer");  // alcuni browser la bloccano: sotto resta il link
    setPagina(url);
    setAperta(nome);
    setIndirizzo("");
    return `Pagina di ${nome} pronta: se non si è aperta da sola, usa il link qui sotto.`;
  };

  const fai = async (azione: () => Promise<string>) => {
    setOccupato(true);
    let messaggio: string;
    try {
      messaggio = await azione();
    } catch (e) {
      messaggio = e instanceof ErroreApi ? e.message : "Il motore non risponde.";
    }
    try {
      avvisa(messaggio);
      setEsito(messaggio);  // visibile anche qui: l'avviso in cima alla pagina può essere fuori vista
    } finally {
      setOccupato(false);
      carica();
    }
  };

  if (!stato) return null;
  const collegamenti = stato.collegamenti;
  const paese = paeseScelto ?? (stato.sandbox ? "FI" : "IT");

  return (
    <>
      {collegamenti.map((c) => (
        <article key={c.id} className="scheda" aria-label={`Collegamento ${c.banca}`}>
          <h2>{c.banca}</h2>
          <span className="sottotitolo">
            {c.conti.length} {c.conti.length === 1 ? "conto collegato" : "conti collegati"} · sola lettura · Consenso valido fino al {dataItaliana(c.valido_fino)}
          </span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <button type="button" className="bottone" disabled={occupato} onClick={() => fai(async () => {
              const r = await api.aggiornaBanche();
              dopo();
              return `Aggiornato: ${r.nuovi} ${r.nuovi === 1 ? "movimento nuovo" : "movimenti nuovi"}.`;
            })}>Aggiorna adesso</button>
            <button type="button" className="bottone secondario" disabled={occupato} aria-label={`Ricollega ${c.banca}`}
              title="Nuovo consenso per la stessa banca: aggiunge i conti nuovi (es. un salvadanaio) e rinnova la scadenza"
              onClick={() => fai(() => apri(c.banca, c.paese))}>Ricollega</button>
            <button type="button" className="bottone secondario" disabled={occupato} aria-label={`Scollega ${c.banca}`} onClick={() => fai(async () => {
              await api.scollegaBanca(c.id);
              dopo();
              return `${c.banca} scollegata. I movimenti già scaricati restano.`;
            })}>Scollega</button>
          </div>
        </article>
      ))}

      <div className="scheda">
        <h2>Collega una banca</h2>
        {esito && <div role="status" aria-label="Esito del collegamento" className="nota" style={{ padding: "8px 12px", borderRadius: 10, background: "var(--chip)" }}>{esito}</div>}
        {!stato.pronta ? (
          <span className="sottotitolo">
            Manca la chiave di Enable Banking. Mettila (il file .pem scaricato alla registrazione) nella cartella
            Documenti\chiavi-enable-banking e ricarica la pagina.
          </span>
        ) : (
          <>
            <span className="sottotitolo">
              {stato.sandbox ? "Modalità di prova (sandbox): banche e movimenti sono finti. " : ""}
              L'app legge soltanto: non può fare pagamenti. Il consenso dura 180 giorni.
            </span>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
              <label className="campo" style={{ flex: "1 1 200px" }}>Paese
                <select value={paese} onChange={(e) => { setPaese(e.target.value); setBanche(null); setAperta(""); }}>
                  {paesiPer(stato.sandbox).map(([codice, nome]) => <option key={codice} value={codice}>{nome}</option>)}
                </select>
              </label>
              <button type="button" className="bottone secondario" disabled={occupato} onClick={() => fai(async () => {
                const elenco = await api.banche(paese);
                setBanche(elenco);
                setBanca(elenco.includes("Mock ASPSP") ? "Mock ASPSP" : elenco[0] ?? "");
                return elenco.length ? `${elenco.length} banche trovate.` : "Nessuna banca in questo paese.";
              })}>Cerca le banche</button>
            </div>
            {banche && banche.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
                <label className="campo" style={{ flex: "1 1 200px" }}>Banca
                  <select value={banca} onChange={(e) => setBanca(e.target.value)}>
                    {banche.map((b) => <option key={b} value={b}>{b}</option>)}
                  </select>
                </label>
                <button type="button" className="bottone" disabled={occupato || !banca} onClick={() => fai(() => apri(banca, paese))}>Apri la banca</button>
              </div>
            )}
            {aperta && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
                <a className="bottone" href={pagina} target="_blank" rel="noopener noreferrer" style={{ alignSelf: "flex-start", textDecoration: "none", display: "inline-flex", alignItems: "center" }}>
                  Apri la pagina di {aperta}
                </a>
                <span className="nota">
                  Dopo l'autorizzazione il browser mostra una pagina che non si carica: è normale. Copia l'indirizzo dalla barra in alto
                  (inizia con https://localhost:8443/) e incollalo qui. Vale 15 minuti.
                </span>
                <label className="campo">Indirizzo della pagina dopo l'autorizzazione
                  <input type="text" value={indirizzo} onChange={(e) => setIndirizzo(e.target.value)} placeholder="https://localhost:8443/enablebanking/callback?…" />
                </label>
                <button type="button" className="bottone" style={{ alignSelf: "flex-start" }} disabled={occupato || !indirizzo.trim()} onClick={() => fai(async () => {
                  const r = await api.completaCollegamento(indirizzo);
                  setAperta("");
                  setIndirizzo("");
                  setBanche(null);
                  dopo();
                  const conti = `${r.conti.length} ${r.conti.length === 1 ? "conto" : "conti"}`;
                  // il primo scaricamento chiede dal 1° gennaio: la banca può darne meno, e lo diciamo
                  const date = Object.values(r.storico ?? {}).sort();
                  const dal = date.length ? ` (dati dal ${dataItaliana(date[0])})` : "";
                  return `${aperta} collegata: ${conti}, ${r.nuovi} ${r.nuovi === 1 ? "movimento nuovo" : "movimenti nuovi"}${dal}.`;
                })}>Conferma il collegamento</button>
              </div>
            )}
          </>
        )}
      </div>
    </>
  );
}
