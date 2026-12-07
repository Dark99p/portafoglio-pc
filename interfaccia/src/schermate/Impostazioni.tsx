import { useCallback, useEffect, useState } from "react";
import { api, ErroreApi, type Conto, type StatoSicurezza } from "../api";
import { CampoPassword, NuovaPassword } from "../CampiPassword";
import { passwordValida } from "../sicurezza";
import { euro } from "../formato";
import { InterruttoreTema } from "../InterruttoreTema";
import { PALETTE } from "../palette";
import { AvvisoErrore } from "./AvvisoErrore";
import { Backup } from "./Backup";
import { Aggiornamento } from "./Aggiornamento";
import { CollegaBanca } from "./CollegaBanca";
import { EmailOrdini } from "./EmailOrdini";
import { Esporta } from "./Esporta";
import { Telefono } from "./Telefono";
import { etichettaDati, useProva } from "../modalita";

type Scheda = "conti" | "agg" | "dati" | "tel" | "priv";
const SCHEDE: [Scheda, string][] = [["conti", "Conti"], ["agg", "Aggiornamento"], ["dati", "File ed email"], ["tel", "Telefono"], ["priv", "Privacy"]];
const CHIAVE_SCHEDA = "portafoglio-imp-scheda";

function schedaSalvata(): Scheda {
  try {
    const s = localStorage.getItem(CHIAVE_SCHEDA);
    if (SCHEDE.some(([id]) => id === s)) return s as Scheda;
  } catch {
    /* archivio non disponibile */
  }
  return "conti";
}

export function Impostazioni({ scuro, cambiaTema, sicurezza = null, aggiornaSicurezza = () => {} }: {
  scuro: boolean; cambiaTema: () => void; sicurezza?: StatoSicurezza | null; aggiornaSicurezza?: () => void;
}) {
  const prova = useProva();
  const [scheda, setScheda] = useState<Scheda>(schedaSalvata);
  const [conti, setConti] = useState<Conto[]>([]);
  const [avviso, setAvviso] = useState("");
  const [errore, setErrore] = useState<unknown>(null);
  const [rinomina, setRinomina] = useState("");
  const [bozza, setBozza] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [contoFile, setContoFile] = useState("");
  const [attuale, setAttuale] = useState("");
  const [nuova, setNuova] = useState("");
  const [ripeti, setRipeti] = useState("");
  const pulisciPassword = () => { setAttuale(""); setNuova(""); setRipeti(""); };

  const carica = useCallback(() => {
    api.conti().then((c) => { setConti(c); setErrore(null); }).catch(setErrore);
  }, []);
  useEffect(() => carica(), [carica]);

  const vai = (s: Scheda) => {
    setScheda(s);
    try {
      localStorage.setItem(CHIAVE_SCHEDA, s);
    } catch {
      /* la scheda vale fino alla chiusura */
    }
  };

  const esegui = async (azione: () => Promise<string>) => {
    try {
      setAvviso(await azione());
      carica();
    } catch (e) {
      if (e instanceof ErroreApi && e.stato !== 503) setAvviso(e.message);
      else setErrore(e);
    }
  };

  const etichetta = (c: Conto) => `${c.nome} · ${c.tipo.toLowerCase()}`;
  const indice = SCHEDE.findIndex(([id]) => id === scheda);
  const contoImport = contoFile || conti[0]?.id || "";

  return (
    <>
      <header className="testata" style={{ alignItems: "flex-start" }}>
        <div className="testata-titoli">
          <small>{etichettaDati(prova)}</small>
          <h1>Impostazioni</h1>
          <span className="sottotitolo">Qui sotto vedi a colpo d'occhio se è tutto a posto. Tocca un riquadro o una scheda per cambiare qualcosa.</span>
        </div>
        <InterruttoreTema scuro={scuro} cambia={cambiaTema} />
      </header>
      <AvvisoErrore errore={errore} />

      <section aria-label="Stato in breve" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 }}>
        {[
          { id: "conti" as Scheda, area: "Conti", titolo: `${conti.length} ${conti.length === 1 ? "conto" : "conti"}`, sotto: (() => {
            const n = conti.filter((c) => c.collegato).length;
            return n ? `${n} ${n === 1 ? "collegato" : "collegati"} con Enable Banking` : "Nessuno collegato alla banca: aggiornati con i file";
          })() },
          { id: "agg" as Scheda, area: "Aggiornamento", titolo: "Automatico, ogni settimana", sotto: "Giorno e ora nella scheda · report anche in PDF" },
          { id: "priv" as Scheda, area: "Privacy", titolo: "Tutto resta su questo PC", sotto: sicurezza?.sviluppo ? "Database di prova (modalità sviluppo)" : `Database cifrato · password ${sicurezza?.con_password ? "attiva" : "non attiva (protezione di Windows)"}` },
        ].map((t) => (
          <button key={t.id} type="button" onClick={() => vai(t.id)}
            style={{ textAlign: "left", display: "flex", flexDirection: "column", gap: 4, padding: "14px 16px", borderRadius: 14, cursor: "pointer", background: "var(--card)", color: "var(--ink)", border: `1px solid ${scheda === t.id ? "var(--ink)" : "var(--line)"}` }}>
            <span style={{ fontSize: 12, color: "var(--ink3)", fontWeight: 500 }}>{t.area}</span>
            <span style={{ fontSize: 15, fontWeight: 600 }}>{t.titolo}</span>
            <span style={{ fontSize: 13, color: "var(--ink2)" }}>{t.sotto}</span>
          </button>
        ))}
      </section>

      <div role="tablist" aria-label="Sezioni delle impostazioni" style={{ position: "relative", display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", padding: 4, background: "var(--chip)", borderRadius: 14 }}>
        <span aria-hidden="true" style={{ position: "absolute", top: 4, bottom: 4, left: 4, width: "calc((100% - 8px) / 4)", borderRadius: 10, background: "var(--card)", boxShadow: "0 1px 3px rgba(0,0,0,.12)", pointerEvents: "none", transition: "transform .4s cubic-bezier(.2,.8,.2,1)", transform: `translateX(${indice * 100}%)` }} />
        {SCHEDE.map(([id, nome]) => (
          <button key={id} type="button" role="tab" aria-selected={scheda === id} onClick={() => vai(id)}
            style={{ position: "relative", zIndex: 1, border: 0, background: "transparent", minHeight: 44, padding: "6px 8px", borderRadius: 10, fontSize: 14, fontWeight: 600, cursor: "pointer", color: scheda === id ? "var(--ink)" : "var(--ink2)" }}>
            {nome}
          </button>
        ))}
      </div>

      {avviso && <div role="status" style={{ background: "var(--chip)", borderRadius: 10, padding: "10px 14px", fontSize: 13 }}>{avviso}</div>}

      {scheda === "conti" && (
        <section role="tabpanel" aria-label="Conti" style={{ display: "flex", flexDirection: "column", gap: 16, animation: "pageIn .35s cubic-bezier(.2,.7,.2,1) both" }}>
          <span className="sottotitolo">Le banche da cui l'app prende i movimenti. I conti "Collegato" si aggiornano da Enable Banking (sola lettura); gli altri con i file della banca.</span>
          {conti.map((c) => {
            const occupati = new Map(conti.filter((x) => x.id !== c.id).map((x) => [x.colore.toLowerCase(), x.nome] as [string, string]));
            return (
              <article key={c.id} className="scheda">
                <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
                  {rinomina === c.id ? (
                    <span style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                      <input aria-label={`Rinomina ${etichetta(c)}`} value={bozza} placeholder={c.banca} onChange={(e) => setBozza(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Escape") setRinomina("");
                          if (e.key === "Enter") document.getElementById(`salva-${c.id}`)?.click();
                        }}
                        style={{ minHeight: 44, padding: "0 12px", borderRadius: 10, border: "1px solid var(--lineControl)", background: "var(--card)", color: "var(--ink)", fontSize: 14, minWidth: 200 }} />
                      <button id={`salva-${c.id}`} type="button" className="bottone" onClick={() => esegui(async () => {
                        await api.cambiaConto(c.id, { nome: bozza.trim() });
                        setRinomina("");
                        return `Nome cambiato: ora si chiama "${bozza.trim() || c.banca}" in tutte le schermate.`;
                      })}>Salva</button>
                      <button type="button" className="bottone secondario" onClick={() => setRinomina("")}>Annulla</button>
                    </span>
                  ) : (
                    <h2 style={{ display: "flex", alignItems: "center", gap: 10 }}><span className="pallino" style={{ width: 12, height: 12, background: c.colore }} />{etichetta(c)}</h2>
                  )}
                  <span style={{ fontSize: 13, fontWeight: 600, padding: "6px 12px", borderRadius: 999, background: "var(--chip)", color: "var(--ink2)" }}>{[c.collegato ? "Collegato" : prova ? "Dati di prova" : "Aggiornato con i file", c.risparmio ? "Risparmio" : null].filter(Boolean).join(" · ")} · saldo {euro(c.saldo)}</span>
                </div>
                {rinomina === c.id && <span className="nota">Lascia vuoto per tornare al nome della banca ({c.banca}). Invio salva, Esc annulla.</span>}
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                  <button type="button" className="bottone secondario" aria-label={`Rinomina ${etichetta(c)}`} onClick={() => { setRinomina(c.id); setBozza(c.nome === c.banca ? "" : c.nome); }}>Rinomina</button>
                  <button type="button" className="bottone secondario" onClick={() => { setContoFile(c.id); vai("dati"); }}>Importa un file</button>
                  <button type="button" className="bottone secondario" aria-label={`Segna ${c.nome} come ${c.risparmio ? "conto di spesa" : "risparmio"}`}
                    title="Risparmio: conta nel totale di quello che hai, non nei grafici delle spese; gli spostamenti verso di lui non sono spese"
                    onClick={() => esegui(async () => {
                      await api.cambiaConto(c.id, { risparmio: !c.risparmio });
                      return c.risparmio ? `${c.nome} torna un conto di spesa.` : `${c.nome} ora è un conto di risparmio: non entra nei grafici delle spese.`;
                    })}>{c.risparmio ? "Conto di spesa" : "È un risparmio"}</button>
                </div>
                <div role="group" aria-label={`Colore di ${c.nome}`} style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", paddingTop: 12, borderTop: "1px solid var(--line)" }}>
                  <span className="nota" style={{ marginRight: 4 }}>Colore nei grafici</span>
                  {PALETTE.slice(9).map(([colore, nome]) => {
                    const di = occupati.get(colore);
                    const scelto = c.colore.toLowerCase() === colore;
                    return (
                      <button key={colore} type="button" aria-label={`${nome}${di ? ` (già usato da ${di})` : ""}`} aria-pressed={scelto} aria-disabled={!!di}
                        onClick={() => !di && !scelto && esegui(async () => { await api.cambiaConto(c.id, { colore }); return `Colore di ${c.nome} cambiato.`; })}
                        style={{ width: 32, height: 32, borderRadius: "50%", padding: 0, background: colore, cursor: di ? "not-allowed" : "pointer", opacity: di ? 0.3 : 1, border: `3px solid ${scelto ? "var(--ink)" : "var(--card)"}`, boxShadow: "0 0 0 1px var(--line)" }} />
                    );
                  })}
                </div>
              </article>
            );
          })}
          <CollegaBanca dopo={carica} avvisa={setAvviso} />
        </section>
      )}

      {scheda === "agg" && (
        <section role="tabpanel" aria-label="Aggiornamento" style={{ display: "flex", flexDirection: "column", gap: 16, animation: "pageIn .35s cubic-bezier(.2,.7,.2,1) both" }}>
          <Aggiornamento avvisa={(m) => { setAvviso(m); carica(); }} />
        </section>
      )}

      {scheda === "dati" && (
        <section role="tabpanel" aria-label="File ed email" style={{ display: "flex", flexDirection: "column", gap: 16, animation: "pageIn .35s cubic-bezier(.2,.7,.2,1) both" }}>
          <div className="griglia">
            <div className="scheda">
              <h2>Importa un file della banca</h2>
              <span className="sottotitolo">Revolut (CSV o Excel) e UniCredit (CSV). La banca si riconosce dal contenuto del file; i doppioni vengono scartati. Puoi provare con i file in <code>app\dati-di-prova</code>.</span>
              <label className="campo">Importa nel conto
                <select value={contoImport} onChange={(e) => setContoFile(e.target.value)}>
                  {conti.map((c) => <option key={c.id} value={c.id}>{etichetta(c)}</option>)}
                </select>
              </label>
              <label style={{ border: "2px dashed var(--line)", borderRadius: 12, padding: 24, textAlign: "center", fontSize: 14, color: "var(--ink2)", cursor: "pointer", display: "flex", flexDirection: "column", gap: 6, alignItems: "center" }}>
                <span style={{ fontWeight: 600, color: "var(--pos)" }}>Scegli un file dal PC</span>
                <span className="nota">{file ? file.name : ".csv o .xlsx"}</span>
                <input type="file" accept=".csv,.xlsx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} style={{ fontSize: 13, maxWidth: "100%" }} />
              </label>
              <button type="button" className="bottone" disabled={!file || !contoImport} onClick={() => file && esegui(async () => {
                const r = await api.importa(contoImport, file);
                setFile(null);
                return `Importato "${file.name}": ${r.letti} movimenti letti, ${r.nuovi} movimenti nuovi, ${r.doppioni} già presenti${r.scartate ? `, ${r.scartate} righe illeggibili scartate` : ""}${r.trasferimenti ? `, ${r.trasferimenti} trasferimenti tra conti riconosciuti` : ""}.`;
              })}>Importa</button>
            </div>
            <EmailOrdini avvisa={setAvviso} />
          </div>
          <Esporta avvisa={setAvviso} />
        </section>
      )}

      {scheda === "tel" && (
        <section role="tabpanel" aria-label="Telefono" style={{ display: "flex", flexDirection: "column", gap: 16, animation: "pageIn .35s cubic-bezier(.2,.7,.2,1) both" }}>
          <Telefono avvisa={setAvviso} />
        </section>
      )}

      {scheda === "priv" && (
        <section role="tabpanel" aria-label="Privacy" style={{ display: "flex", flexDirection: "column", gap: 16, animation: "pageIn .35s cubic-bezier(.2,.7,.2,1) both" }}>
          <span className="sottotitolo">I tuoi dati restano su questo PC: l'app non ha un server e non manda niente a nessuno.</span>
          <div className="griglia">
            <div className="scheda">
              <h2>Già attivo</h2>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14, color: "var(--ink2)", display: "flex", flexDirection: "column", gap: 6 }}>
                <li>Database cifrato (SQLCipher) con una chiave casuale, salvato fuori dalla cartella del progetto.</li>
                <li>La chiave è chiusa con la tua password (Argon2id + AES-256-GCM): la password non viene mai salvata.</li>
                <li>Dopo 5 password sbagliate l'app fa aspettare sempre di più.</li>
                <li>Il motore risponde solo a questo PC (127.0.0.1) e rifiuta le richieste di altri siti.</li>
                <li>Nessuna richiesta verso internet e nessun dato personale nei log.</li>
              </ul>
            </div>
            {sicurezza?.sviluppo ? (
              <div className="scheda">
                <h2>Password di apertura</h2>
                <span className="sottotitolo">Stai usando il database di prova (modalità sviluppo, variabile PORTAFOGLIO_CHIAVE): la password si usa con il database vero. Avvia il motore senza quella variabile per impostarla.</span>
              </div>
            ) : sicurezza?.con_password ? (
              <div className="scheda">
                <h2>Cambia password</h2>
                <CampoPassword etichetta="Password attuale" valore={attuale} cambia={setAttuale} completamento="current-password" />
                <NuovaPassword prima={nuova} seconda={ripeti} setPrima={setNuova} setSeconda={setRipeti} />
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                  <button type="button" className="bottone" disabled={!attuale || !passwordValida(nuova, ripeti)} onClick={() => esegui(async () => {
                    await api.cambiaPassword(attuale, nuova);
                    pulisciPassword();
                    return "Password cambiata. Dalla prossima apertura vale quella nuova.";
                  })}>Cambia password</button>
                  <button type="button" className="bottone secondario" disabled={!attuale} title="Serve la password attuale" onClick={() => esegui(async () => {
                    await api.disattivaPassword(attuale);
                    pulisciPassword();
                    aggiornaSicurezza();
                    return "Password disattivata: l'app si apre con il tuo utente di Windows. La chiave di recupero resta valida.";
                  })}>Disattiva la password</button>
                </div>
                <span className="nota">Per disattivarla serve la password attuale. Senza password la chiave resta protetta da Windows, legata al tuo utente.</span>
              </div>
            ) : (
              <div className="scheda">
                <h2>Attiva la password</h2>
                <span className="sottotitolo">Ora l'app si apre con il tuo utente di Windows. Con una password è più sicura se altre persone usano il PC.</span>
                <NuovaPassword prima={nuova} seconda={ripeti} setPrima={setNuova} setSeconda={setRipeti} />
                <button type="button" className="bottone" disabled={!passwordValida(nuova, ripeti)} onClick={() => esegui(async () => {
                  await api.attivaPassword(nuova);
                  pulisciPassword();
                  aggiornaSicurezza();
                  return "Password attivata.";
                })}>Attiva la password</button>
              </div>
            )}
          </div>
          <Backup avvisa={setAvviso} dopoRipristino={aggiornaSicurezza} />
          {!sicurezza?.sviluppo && (
            <button type="button" className="bottone secondario" style={{ alignSelf: "flex-start" }} onClick={() => esegui(async () => {
              await api.blocca();
              aggiornaSicurezza();
              return "App bloccata.";
            })}>Blocca adesso</button>
          )}
        </section>
      )}
    </>
  );
}
