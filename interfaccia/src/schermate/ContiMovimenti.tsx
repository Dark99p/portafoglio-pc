import { useCallback, useEffect, useState } from "react";
import { api, type Categoria, type Conto, type Movimento } from "../api";
import { dataBreve, etichettaSettimana, euro, mesePrecedente, nomeMese, settimaneDelMese } from "../formato";
import { AvvisoErrore } from "./AvvisoErrore";
import { etichettaDati, useProva } from "../modalita";

const TRASFERIMENTO = "Trasferimento tra conti";
const DA_CONTROLLARE = "Da controllare";
const ULTIMI_3 = "ultimi-3";
const TUTTI_MESI = "tutti";
type Tipo = "tutti" | "entrate" | "uscite";

export function ContiMovimenti({ meseIniziale }: { meseIniziale: string }) {
  const prova = useProva();
  const [conti, setConti] = useState<Conto[]>([]);
  const [categorie, setCategorie] = useState<Categoria[]>([]);
  const [conto, setConto] = useState("tutti");
  const [tipo, setTipo] = useState<Tipo>("tutti");
  const [categoria, setCategoria] = useState("tutte");
  const annoIniziale = Number(meseIniziale.slice(0, 4));
  const [anno, setAnno] = useState(annoIniziale);
  const [anni, setAnni] = useState<number[]>([annoIniziale]);
  const [mese, setMese] = useState(meseIniziale);
  const [settimana, setSettimana] = useState("tutto");
  const [testo, setTesto] = useState("");
  const [righe, setRighe] = useState<Movimento[]>([]);
  const [avviso, setAvviso] = useState("");
  const [errore, setErrore] = useState<unknown>(null);

  // i mesi dell'anno scelto, dal più recente; nell'anno in corso solo fino al mese di oggi
  const ultimoMese = anno === annoIniziale ? Number(meseIniziale.slice(5, 7)) : 12;
  const mesi = Array.from({ length: ultimoMese }, (_, i) => `${anno}-${String(ultimoMese - i).padStart(2, "0")}`);
  const unMese = mese !== ULTIMI_3 && mese !== TUTTI_MESI;
  const settimane = unMese ? settimaneDelMese(mese) : [];

  useEffect(() => {
    api.conti().then(setConti).catch(setErrore);
    api.categorie().then(setCategorie).catch(setErrore);
    api.anni().then((a) => setAnni([...new Set([annoIniziale, ...a])].sort((x, y) => y - x))).catch(() => undefined);
  }, [annoIniziale]);

  const carica = useCallback(() => {
    const filtroConto = conto === "tutti" ? null : conto;
    const filtroCategoria = categoria === "tutte" ? null : categoria;
    api
      .movimenti({
        mese: unMese ? mese : null,
        anno: mese === TUTTI_MESI ? String(anno) : null,
        conto: filtroConto,
        categoria: filtroCategoria,
        testo: testo.trim() || null,
        settimana: settimana === "tutto" || !unMese ? null : settimana,
      })
      .then((m) => {
        const limite = `${mesePrecedente(mesePrecedente(meseIniziale))}-01`;
        setRighe(mese === ULTIMI_3 ? m.filter((x) => x.data >= limite) : m);
        setErrore(null);
      })
      .catch(setErrore);
  }, [conto, categoria, mese, anno, unMese, settimana, testo, meseIniziale]);

  useEffect(() => {
    carica();
  }, [carica]);

  const visibili = righe.filter((m) =>
    tipo === "tutti" ? true : m.categoria === TRASFERIMENTO ? false : tipo === "entrate" ? m.importo > 0 : m.importo < 0,
  );
  const entrate = visibili.filter((m) => m.categoria !== TRASFERIMENTO && m.importo > 0).reduce((s, m) => s + m.importo, 0);
  const uscite = visibili.filter((m) => m.categoria !== TRASFERIMENTO && m.importo < 0).reduce((s, m) => s - m.importo, 0);
  const contoDi = (id: string) => conti.find((c) => c.id === id);
  const coloreDi = (nome: string | null) => categorie.find((c) => c.nome === nome)?.colore ?? "#64748b";
  const opzioni = [...categorie.map((c) => c.nome)].sort((a, b) => a.localeCompare(b, "it"));
  const titoloPeriodo = mese === ULTIMI_3 ? "Ultimi 3 mesi" : mese === TUTTI_MESI ? `Tutto il ${anno}` : settimana !== "tutto" ? `Settimana ${etichettaSettimana(settimane.find((s) => s.inizio === settimana) ?? { inizio: settimana, fine: settimana })}` : nomeMese(mese);

  async function cambia(m: Movimento, nuova: string) {
    const categoriaNuova = nuova === DA_CONTROLLARE ? null : nuova;
    try {
      const esito = await api.cambiaCategoria(m.impronta, categoriaNuova, categoriaNuova !== null);
      const altri = esito.aggiornati - 1;
      setAvviso(
        categoriaNuova
          ? `Fatto: "${m.descrizione}" ora è in ${categoriaNuova}.${esito.regola ? ` Regola creata: contiene "${esito.regola}" → ${categoriaNuova}.` : ""}${altri > 0 ? ` Sistemati anche ${altri} altri movimenti.` : ""}`
          : `"${m.descrizione}" è tornato tra quelli da controllare.`,
      );
      carica();
    } catch (e) {
      setErrore(e);
    }
  }

  const schede = [
    { id: "tutti", nome: "Tutti i conti", saldo: conti.reduce((s, c) => s + c.saldo, 0), sotto: conti.map((c) => c.nome).join(" + "), colore: "var(--ink3)" },
    ...conti.map((c) => ({ id: c.id, nome: `${c.nome} · ${c.tipo.toLowerCase()}`, saldo: c.saldo, sotto: c.banca, colore: c.colore })),
  ];

  return (
    <>
      <header className="testata">
        <div className="testata-titoli">
          <small>{etichettaDati(prova)}</small>
          <h1>Conti e movimenti</h1>
        </div>
      </header>
      <AvvisoErrore errore={errore} />

      <section aria-label="Scegli il conto" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 16 }}>
        {schede.map((s) => {
          const scelto = s.id === conto;
          return (
            <button
              key={s.id}
              type="button"
              aria-pressed={scelto}
              onClick={() => setConto(s.id)}
              style={{
                textAlign: "left", cursor: "pointer", display: "flex", flexDirection: "column", gap: 6, padding: 20, borderRadius: 16,
                border: `1px solid ${scelto ? "var(--chipOn)" : "var(--line)"}`, background: scelto ? "var(--chipOn)" : "var(--card)", color: scelto ? "var(--chipOnInk)" : "var(--ink)",
                transition: "background .2s ease, color .2s ease", animation: "rise .5s cubic-bezier(.2,.7,.2,1) both",
              }}
            >
              <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, fontWeight: 500, opacity: 0.85 }}>
                <span className="pallino" style={{ background: s.colore, width: 10, height: 10 }} />
                {s.nome}
              </span>
              <span style={{ fontSize: 28, fontWeight: 700, letterSpacing: "-0.02em" }}>{euro(s.saldo)}</span>
              <span style={{ fontSize: 12, opacity: 0.75 }}>{s.sotto}</span>
            </button>
          );
        })}
      </section>

      <section className="scheda" style={{ gap: 16 }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end" }}>
          <div role="group" aria-label="Tipo di movimento" style={{ display: "flex", gap: 4, background: "var(--chip)", padding: 4, borderRadius: 12 }}>
            {(["tutti", "entrate", "uscite"] as Tipo[]).map((t) => (
              <button key={t} type="button" aria-pressed={tipo === t} onClick={() => setTipo(t)}
                style={{ border: 0, cursor: "pointer", minHeight: 40, padding: "0 16px", borderRadius: 9, fontSize: 14, fontWeight: 600, background: tipo === t ? "var(--card)" : "transparent", color: tipo === t ? "var(--ink)" : "var(--ink2)" }}>
                {t === "tutti" ? "Tutti" : t === "entrate" ? "Entrate" : "Uscite"}
              </button>
            ))}
          </div>
          <label className="campo">Categoria
            <select value={categoria} onChange={(e) => setCategoria(e.target.value)}>
              <option value="tutte">Tutte le categorie</option>
              {opzioni.map((c) => <option key={c} value={c}>{c}</option>)}
              <option value={DA_CONTROLLARE}>{DA_CONTROLLARE}</option>
            </select>
          </label>
          <label className="campo">Anno
            <select value={anno} onChange={(e) => { setAnno(Number(e.target.value)); setMese(TUTTI_MESI); setSettimana("tutto"); }}>
              {anni.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
          <label className="campo">Mese
            <select value={mese} onChange={(e) => { setMese(e.target.value); setSettimana("tutto"); }}>
              <option value={TUTTI_MESI}>Tutti i mesi</option>
              {mesi.map((m) => <option key={m} value={m}>{nomeMese(m)}</option>)}
              {anno === annoIniziale && <option value={ULTIMI_3}>Ultimi 3 mesi</option>}
            </select>
          </label>
          <label className="campo">Settimana del mese
            <select value={settimana} disabled={!unMese} onChange={(e) => setSettimana(e.target.value)}>
              <option value="tutto">{unMese ? "Tutto il mese" : "Scegli prima un mese"}</option>
              {settimane.map((s) => <option key={s.inizio} value={s.inizio}>Settimana {etichettaSettimana(s)}</option>)}
            </select>
          </label>
          <label className="campo" style={{ flex: "1 1 220px" }}>Cerca
            <input type="search" value={testo} onChange={(e) => setTesto(e.target.value)} placeholder="Negozio, nota…" />
          </label>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 24, alignItems: "center", fontSize: 13, color: "var(--ink2)", padding: "12px 0", borderTop: "1px solid var(--line)", borderBottom: "1px solid var(--line)" }}>
          <span style={{ fontWeight: 600, color: "var(--ink)" }}>{titoloPeriodo}</span>
          <span>{visibili.length} {visibili.length === 1 ? "movimento" : "movimenti"}</span>
          <span>Entrate <strong style={{ color: "var(--pos)" }}>{euro(entrate)}</strong></span>
          <span>Uscite <strong style={{ color: "var(--neg)" }}>{euro(uscite)}</strong></span>
          <span style={{ color: "var(--ink3)" }}>Trasferimenti tra conti esclusi dai totali</span>
        </div>

        {avviso && <div role="status" style={{ background: "var(--chip)", borderRadius: 10, padding: "10px 14px", fontSize: 13, color: "var(--ink2)" }}>{avviso}</div>}

        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", minWidth: 760, borderCollapse: "collapse", fontSize: 14 }}>
            <thead>
              <tr style={{ textAlign: "left", color: "var(--ink3)", fontSize: 12 }}>
                <th scope="col" style={{ padding: 8, fontWeight: 500 }}>Data</th>
                <th scope="col" style={{ padding: 8, fontWeight: 500 }}>Descrizione</th>
                <th scope="col" style={{ padding: 8, fontWeight: 500 }}>Categoria (clicca per cambiarla)</th>
                <th scope="col" style={{ padding: 8, fontWeight: 500 }}>Conto</th>
                <th scope="col" style={{ padding: 8, fontWeight: 500, textAlign: "right" }}>Importo</th>
              </tr>
            </thead>
            <tbody>
              {visibili.map((m) => {
                const daControllare = m.categoria === null;
                const trasferimento = m.categoria === TRASFERIMENTO;
                const c = contoDi(m.conto);
                const perche = m.categoria_manuale ? "Perché: scelta da te" : daControllare ? "Perché: nessuna regola la riconosce" : "Perché: una regola";
                return (
                  <tr key={m.impronta} style={{ borderTop: "1px solid var(--line)", animation: "fadeIn .3s ease both" }}>
                    <td style={{ padding: "12px 8px", color: "var(--ink3)" }}>{dataBreve(m.data)}</td>
                    <td className="a-capo" style={{ padding: "12px 8px" }}>
                      <div style={{ fontWeight: 500 }}>{m.descrizione}</div>
                      {m.articoli && m.articoli.length > 0 && <div style={{ fontSize: 12, color: "var(--ink2)" }}>{m.articoli.join(" · ")}</div>}
                      {m.nota && <div style={{ fontSize: 12, color: "var(--ink3)" }}>{m.nota}</div>}
                    </td>
                    <td style={{ padding: 8 }}>
                      <label style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "0 4px 0 12px", borderRadius: 999, background: daControllare ? "var(--warnBg)" : "var(--chip)", border: `1px solid ${daControllare ? "var(--warnLine)" : "transparent"}` }}>
                        <span className="pallino" style={{ background: coloreDi(m.categoria) }} />
                        <span style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clipPath: "inset(50%)" }}>Categoria di {m.descrizione}</span>
                        <select value={m.categoria ?? DA_CONTROLLARE} title={perche} onChange={(e) => cambia(m, e.target.value)}
                          style={{ minHeight: 36, border: 0, background: "transparent", color: "var(--ink)", fontSize: 13, cursor: "pointer", paddingRight: 4 }}>
                          {opzioni.map((o) => <option key={o} value={o}>{o}</option>)}
                          <option value={DA_CONTROLLARE}>{DA_CONTROLLARE}</option>
                        </select>
                      </label>
                    </td>
                    <td style={{ padding: "12px 8px", color: "var(--ink2)" }}>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span className="pallino" style={{ background: c?.colore ?? "var(--ink3)" }} />{c?.nome ?? m.conto}</span>
                    </td>
                    <td style={{ padding: "12px 8px", textAlign: "right", fontWeight: 600, color: trasferimento ? "var(--ink3)" : m.importo > 0 ? "var(--pos)" : "var(--ink)" }}>
                      {euro(m.importo, true)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {!visibili.length && <div className="vuoto">Nessun movimento con questi filtri.</div>}
        </div>
      </section>
    </>
  );
}
