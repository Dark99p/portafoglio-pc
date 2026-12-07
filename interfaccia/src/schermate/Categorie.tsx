import { useCallback, useEffect, useState, type CSSProperties, type KeyboardEvent } from "react";
import { api, ErroreApi, type Categoria, type Conto, type Movimento, type Regola } from "../api";
import { dataBreve, euro } from "../formato";
import { COLORE_DA_CONTROLLARE, PALETTE } from "../palette";
import { AvvisoErrore } from "./AvvisoErrore";
import { etichettaDati, useProva } from "../modalita";

const stileCampione = (colore: string, scelto: boolean, occupato: boolean, misura = 32): CSSProperties => ({
  width: misura, height: misura, borderRadius: "50%", padding: 0, background: colore, cursor: occupato ? "not-allowed" : "pointer",
  opacity: occupato ? 0.25 : 1, border: `3px solid ${scelto ? "var(--ink)" : "var(--card)"}`, boxShadow: "0 0 0 1px var(--line)",
  transform: `scale(${scelto ? 1.12 : 1})`, transition: "transform .15s ease",
});

function SceltaColore({ etichetta, attuale, occupati, scegli }: { etichetta: string; attuale: string; occupati: Map<string, string>; scegli: (c: string) => void }) {
  const fuoriTavolozza = !PALETTE.some(([c]) => c === attuale.toLowerCase());
  return (
    <div role="group" aria-label={etichetta} style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
      {PALETTE.map(([colore, nome]) => {
        const di = occupati.get(colore);
        const scelto = attuale.toLowerCase() === colore;
        return (
          <button key={colore} type="button" aria-label={`${nome}${di ? ` (già usato da ${di})` : scelto ? " (attuale)" : ""}`} title={`${nome}${di ? ` (già usato da ${di})` : ""}`}
            aria-pressed={scelto} aria-disabled={!!di} onClick={() => !di && !scelto && scegli(colore)} style={stileCampione(colore, scelto, !!di)} />
        );
      })}
      <label title="Altro colore" style={{
        position: "relative", display: "inline-block", width: 32, height: 32, borderRadius: "50%", cursor: "pointer", boxShadow: "0 0 0 1px var(--line)",
        background: fuoriTavolozza ? attuale : "conic-gradient(#ef4444, #f59e0b, #eab308, #22c55e, #06b6d4, #3b82f6, #a855f7, #ec4899, #ef4444)",
        border: `3px solid ${fuoriTavolozza ? "var(--ink)" : "var(--card)"}`, boxSizing: "border-box",
      }}>
        <input type="color" value={attuale} onChange={(e) => scegli(e.target.value)} aria-label={`Altro colore per ${etichetta.toLowerCase()}`}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0, cursor: "pointer", border: 0, padding: 0, margin: 0 }} />
      </label>
    </div>
  );
}

export function Categorie() {
  const prova = useProva();
  const [categorie, setCategorie] = useState<Categoria[]>([]);
  const [regole, setRegole] = useState<Regola[]>([]);
  const [daControllare, setDaControllare] = useState<Movimento[]>([]);
  const [tutti, setTutti] = useState<Movimento[]>([]);
  const [conti, setConti] = useState<Conto[]>([]);
  const [avviso, setAvviso] = useState("");
  const [errore, setErrore] = useState<unknown>(null);
  const [nome, setNome] = useState("");
  const [parole, setParole] = useState("");
  const [coloreScelto, setColoreScelto] = useState("");
  const [aperta, setAperta] = useState("");
  const [testoRegola, setTestoRegola] = useState("");
  const [categoriaRegola, setCategoriaRegola] = useState("Spesa alimentare");

  const carica = useCallback(() => {
    Promise.all([api.categorie(), api.regole(), api.movimenti({ categoria: "Da controllare" }), api.movimenti({}), api.conti()])
      .then(([c, r, d, t, k]) => {
        setCategorie(c);
        setRegole(r);
        setDaControllare(d);
        setTutti(t);
        setConti(k);
        setErrore(null);
      })
      .catch(setErrore);
  }, []);
  useEffect(() => carica(), [carica]);

  const occupati = new Map(categorie.map((c) => [c.colore.toLowerCase(), c.nome] as [string, string]));
  const libero = PALETTE.find(([c]) => !occupati.has(c))?.[0] ?? "#0891b2";
  const coloreNuova = coloreScelto && !occupati.has(coloreScelto.toLowerCase()) ? coloreScelto : libero;
  const ordinate = [...categorie].sort((a, b) => a.nome.localeCompare(b.nome, "it"));
  const nomeConto = (id: string) => conti.find((c) => c.id === id)?.nome ?? id;

  const esegui = async (azione: () => Promise<string>) => {
    try {
      setAvviso(await azione());
      carica();
    } catch (e) {
      if (e instanceof ErroreApi && e.stato !== 503) setAvviso(e.message);
      else setErrore(e);
    }
  };

  const creaCategoria = () =>
    esegui(async () => {
      const pulito = nome.trim();
      if (!pulito) return "Scrivi il nome della nuova categoria.";
      if (coloreNuova.toLowerCase() === COLORE_DA_CONTROLLARE) return 'Quel colore è riservato a "Da controllare": scegline un altro.';
      const elenco = parole.split(",").map((p) => p.trim()).filter(Boolean);
      const esito = await api.aggiungiCategoria(pulito, coloreNuova, elenco);
      setNome("");
      setParole("");
      setColoreScelto("");
      return `Categoria "${esito.nome}" creata.${esito.spostati ? ` Ho ricontrollato i movimenti passati: ${esito.spostati} hanno ora una categoria.` : ""}`;
    });

  const aggiungiRegola = () =>
    esegui(async () => {
      const testo = testoRegola.trim();
      if (!testo) return "Scrivi il testo da cercare nella descrizione.";
      const esito = await api.aggiungiRegola(testo, categoriaRegola);
      setTestoRegola("");
      return `Regola aggiunta: contiene "${testo}" → ${categoriaRegola}.${esito.applicata_a ? ` Applicata a ${esito.applicata_a} movimenti da controllare.` : ""}`;
    });

  const conInvio = (azione: () => void) => (e: KeyboardEvent) => {
    if (e.key === "Enter") {
      e.preventDefault();
      azione();
    }
  };

  return (
    <>
      <header className="testata">
        <div className="testata-titoli">
          <small>{etichettaDati(prova)}</small>
          <h1>Categorie e regole</h1>
          <span className="sottotitolo">Le regole decidono la categoria di ogni movimento. Ogni modifica vale subito anche in "Conti e movimenti", anche per i movimenti passati.</span>
        </div>
      </header>
      <AvvisoErrore errore={errore} />
      {avviso && <div role="status" style={{ background: "var(--chip)", borderRadius: 12, padding: "12px 16px", fontSize: 14 }}>{avviso}</div>}

      <section className="scheda" style={{ background: "var(--warnBg)", border: "1px solid var(--warnLine)" }}>
        <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span aria-hidden="true" className="pallino" style={{ background: "var(--warnInk)" }} />Da controllare ({daControllare.length})
        </h2>
        <span style={{ fontSize: 13, color: "var(--ink2)" }}>Movimenti che nessuna regola ha riconosciuto. Scegli la categoria: l'app crea anche la regola per le prossime volte.</span>
        {!daControllare.length && <span style={{ fontSize: 14, color: "var(--ink2)" }}>Tutto a posto: nessun movimento da controllare.</span>}
        {daControllare.map((m) => (
          <div key={m.impronta} style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between", background: "var(--warnRow)", border: "1px solid var(--warnRowLine)", borderRadius: 12, padding: "12px 14px" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 200 }}>
              <span style={{ fontWeight: 600, fontSize: 14 }}>{m.descrizione}</span>
              <span style={{ fontSize: 12, color: "var(--ink3)" }}>{dataBreve(m.data)} · {nomeConto(m.conto)} · {euro(m.importo)}</span>
            </div>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "var(--ink2)" }}>Categoria
              <select className="campo-solo" defaultValue="" onChange={(e) => {
                const scelta = e.target.value;
                if (scelta) esegui(async () => {
                  const esito = await api.cambiaCategoria(m.impronta, scelta, true);
                  return `"${m.descrizione}" spostato in ${scelta}.${esito.regola ? ` Regola creata: contiene "${esito.regola}".` : ""}`;
                });
              }}>
                <option value="">Scegli…</option>
                {ordinate.map((c) => <option key={c.nome} value={c.nome}>{c.nome}</option>)}
              </select>
            </label>
          </div>
        ))}
      </section>

      <section className="griglia">
        <div className="scheda">
          <h2>Le tue categorie</h2>
          <div role="group" aria-label="Nuova categoria" style={{ display: "flex", flexDirection: "column", gap: 10, padding: 14, background: "var(--chip)", borderRadius: 12 }}>
            <span style={{ fontSize: 13, fontWeight: 600 }}>Nuova categoria</span>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              <label className="campo" style={{ flex: "1 1 150px" }}>Nome
                <input type="text" value={nome} onChange={(e) => setNome(e.target.value)} onKeyDown={conInvio(creaCategoria)} placeholder="es. Abbigliamento" />
              </label>
              <label className="campo" style={{ flex: "2 1 200px" }}>Parole che la riconoscono (separate da virgola)
                <input type="text" value={parole} onChange={(e) => setParole(e.target.value)} onKeyDown={conInvio(creaCategoria)} placeholder="es. Zalando, Vinted" />
              </label>
            </div>
            <SceltaColore etichetta="Colore della nuova categoria" attuale={coloreNuova} occupati={occupati} scegli={(c) => {
              if (occupati.has(c.toLowerCase()) || c.toLowerCase() === COLORE_DA_CONTROLLARE) setAvviso("Il colore scelto è già usato: scegline un altro.");
              else setColoreScelto(c);
            }} />
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", justifyContent: "space-between" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13, color: "var(--ink2)" }}>
                <span className="pallino" style={{ width: 14, height: 14, background: coloreNuova }} />Anteprima: {nome.trim() || "nuova categoria"}
              </span>
              <button type="button" className="bottone" onClick={creaCategoria}>Crea categoria</button>
            </div>
          </div>
          <ul className="lista">
            {ordinate.map((c) => {
              const suoi = tutti.filter((m) => m.categoria === c.nome);
              const totale = suoi.reduce((s, m) => s - m.importo, 0);
              const regoleSue = regole.filter((r) => r.categoria === c.nome).length;
              return (
                <li key={c.nome} style={{ display: "grid", gridTemplateColumns: "28px 1fr auto auto 44px", gap: 12, alignItems: "center", padding: "8px 0", borderTop: "1px solid var(--line)", fontSize: 14 }}>
                  <button type="button" onClick={() => setAperta(aperta === c.nome ? "" : c.nome)} aria-expanded={aperta === c.nome} aria-label={`Colore della categoria ${c.nome}`} title="Cambia colore"
                    style={{ ...stileCampione(c.colore, aperta === c.nome, false, 28), transform: "none" }} />
                  <span style={{ display: "flex", flexDirection: "column" }}>
                    <span style={{ fontWeight: 500 }}>{c.nome}</span>
                    <span style={{ color: "var(--ink3)", fontSize: 12 }}>{regoleSue} {regoleSue === 1 ? "regola" : "regole"}{c.predefinita ? "" : " · creata da te"}</span>
                  </span>
                  <span style={{ color: "var(--ink3)", fontSize: 12 }}>{suoi.length} {suoi.length === 1 ? "movimento" : "movimenti"}</span>
                  <strong style={{ textAlign: "right" }}>{c.nome === "Trasferimento tra conti" ? "non conta" : euro(c.nome === "Entrate" ? -totale : totale)}</strong>
                  {c.predefinita ? <span /> : (
                    <button type="button" aria-label={`Elimina la categoria ${c.nome}`} onClick={() => esegui(async () => {
                      await api.eliminaCategoria(c.nome);
                      return `Categoria "${c.nome}" eliminata: i suoi movimenti sono stati ricontrollati con le regole.`;
                    })} style={{ width: 44, height: 44, border: "1px solid var(--lineControl)", borderRadius: 10, background: "var(--card)", color: "var(--ink2)", cursor: "pointer", fontSize: 18 }}>×</button>
                  )}
                  {aperta === c.nome && (
                    <div style={{ gridColumn: "1 / -1", padding: "10px 12px", background: "var(--chip)", borderRadius: 12, display: "flex", flexDirection: "column", gap: 6, animation: "fadeIn .25s ease both" }}>
                      <SceltaColore etichetta={`Colore di ${c.nome}`} attuale={c.colore} occupati={new Map([...occupati].filter(([, n]) => n !== c.nome))} scegli={(nuovo) => esegui(async () => {
                        if (nuovo.toLowerCase() === COLORE_DA_CONTROLLARE) return 'Quel colore è riservato a "Da controllare".';
                        await api.cambiaColoreCategoria(c.nome, nuovo);
                        return `Colore di "${c.nome}" cambiato.`;
                      })} />
                      <span className="nota">I colori sbiaditi sono già di un'altra categoria.</span>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          <span className="nota">Clicca il pallino colorato per cambiare il colore di una categoria: ogni colore può averlo una sola categoria. Conteggi e totali riguardano tutti i movimenti caricati.</span>
        </div>

        <div className="scheda">
          <h2>Regole ({regole.length})</h2>
          <div role="group" aria-label="Nuova regola" style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end", padding: 12, background: "var(--chip)", borderRadius: 12 }}>
            <label className="campo" style={{ flex: "1 1 160px" }}>Se la descrizione contiene
              <input type="text" value={testoRegola} onChange={(e) => setTestoRegola(e.target.value)} onKeyDown={conInvio(aggiungiRegola)} placeholder="es. Esselunga" />
            </label>
            <label className="campo" style={{ flex: "1 1 160px" }}>allora la categoria è
              <select value={categoriaRegola} onChange={(e) => setCategoriaRegola(e.target.value)}>
                {ordinate.map((c) => <option key={c.nome} value={c.nome}>{c.nome}</option>)}
              </select>
            </label>
            <button type="button" className="bottone" onClick={aggiungiRegola}>Aggiungi regola</button>
          </div>
          <ul className="lista">
            {regole.map((r) => (
              <li key={r.id} style={{ display: "grid", gridTemplateColumns: "1fr auto 44px", gap: 12, alignItems: "center", padding: "8px 0", borderTop: "1px solid var(--line)", fontSize: 14 }}>
                <span style={{ display: "flex", flexDirection: "column" }}>
                  <span>contiene <strong>"{r.testo}"</strong> → {r.categoria}</span>
                  <span style={{ color: "var(--ink3)", fontSize: 12 }}>{r.origine}</span>
                </span>
                <span className="pallino" style={{ background: categorie.find((c) => c.nome === r.categoria)?.colore }} />
                <button type="button" aria-label={`Elimina la regola ${r.testo}`} onClick={() => esegui(async () => {
                  await api.eliminaRegola(r.id);
                  return `Regola "${r.testo}" eliminata. I movimenti già categorizzati restano come sono.`;
                })} style={{ width: 44, height: 44, border: "1px solid var(--lineControl)", borderRadius: 10, background: "var(--card)", color: "var(--ink2)", cursor: "pointer", fontSize: 18 }}>×</button>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}
