import { useEffect, useState, type CSSProperties } from "react";
import { api, type Conto, type Movimento, type Riepilogo } from "../api";
import { dataBreve, etichettaSettimana, euro, meseBreve, mesePrecedente, nomeMese, nomeNegozio } from "../formato";
import { AvvisoErrore } from "./AvvisoErrore";
import { FiltroConti } from "./Panoramica";

const TRASFERIMENTO = "Trasferimento tra conti";
const f = (n: number) => n.toFixed(2);
const oggiIso = () => new Date().toISOString().slice(0, 10);

function meseSuccessivo(mese: string): string {
  const [anno, numero] = mese.split("-").map(Number);
  return numero === 12 ? `${anno + 1}-01` : `${anno}-${String(numero + 1).padStart(2, "0")}`;
}

function minuscolo(mese: string): string {
  return nomeMese(mese).split(" ")[0].toLowerCase();
}

export function Mesi({ meseIniziale, oggi = oggiIso() }: { meseIniziale: string; oggi?: string }) {
  const [mese, setMese] = useState(meseIniziale);
  const [conto, setConto] = useState("tutti");
  const [conti, setConti] = useState<Conto[]>([]);
  const [attuale, setAttuale] = useState<Riepilogo | null>(null);
  const [prima, setPrima] = useState<Riepilogo | null>(null);
  const [movimenti, setMovimenti] = useState<Movimento[]>([]);
  const [errore, setErrore] = useState<unknown>(null);
  const filtro = conto === "tutti" ? null : conto;
  const precedente = mesePrecedente(mese);

  useEffect(() => {
    api.conti().then(setConti).catch(() => setConti([]));
  }, []);

  useEffect(() => {
    let attivo = true;
    Promise.all([api.riepilogo(mese, filtro), api.riepilogo(precedente, filtro), api.movimenti({ mese, conto: filtro })])
      .then(([a, p, m]) => {
        if (!attivo) return;
        setAttuale(a);
        setPrima(p);
        setMovimenti(m);
        setErrore(null);
      })
      .catch((e: unknown) => {
        if (!attivo) return;
        setAttuale(null);
        setErrore(e);
      });
    return () => {
      attivo = false;
    };
  }, [mese, precedente, filtro]);

  const meseOggi = oggi.slice(0, 7);
  const giorniMese = attuale?.cumulato.length ?? 0;
  const contati = mese === meseOggi ? Math.min(Number(oggi.slice(8, 10)), giorniMese) : mese < meseOggi ? giorniMese : 0;
  const completo = contati === giorniMese;
  const spesaAl = (r: Riepilogo | null, giorno: number) => (r && giorno > 0 ? r.cumulato[Math.min(giorno, r.cumulato.length) - 1]?.uscite ?? 0 : 0);
  const oraAttuale = spesaAl(attuale, contati);
  const oraPrima = spesaAl(prima, contati);
  const finePrima = spesaAl(prima, prima?.cumulato.length ?? 0);
  const differenza = oraAttuale - oraPrima;
  const verdetto = differenza > 0 ? `▲ Più del mese prima: ${euro(differenza, true)}` : differenza < 0 ? `▼ Meno del mese prima: ${euro(differenza, true)}` : "= Come il mese prima";
  const stileVerdetto: CSSProperties = {
    alignSelf: "flex-start", fontSize: 14, fontWeight: 700, padding: "6px 12px", borderRadius: 999,
    ...(differenza > 0 ? { background: "var(--warnBg)", color: "var(--warnInk)", border: "1px solid var(--warnLine)" }
      : differenza < 0 ? { background: "var(--infoBg)", color: "var(--infoInk)", border: "1px solid var(--infoLine)" }
      : { background: "var(--chip)", color: "var(--ink2)" }),
  };
  const nomeConto = (id: string) => conti.find((c) => c.id === id)?.nome ?? id;
  const unConto = filtro ? conti.find((c) => c.id === filtro) : undefined;
  const coloreAttuale = unConto?.colore ?? "#2563eb";
  const colorePrima = coloreAttuale.toLowerCase() === "#ea580c" ? "#475569" : "#ea580c";
  const titoloRitmo = `${completo ? `A ${minuscolo(mese)} hai speso` : `Al ${contati} ${minuscolo(mese)} hai speso`} ${euro(oraAttuale)}${unConto ? ` con ${unConto.nome}` : ""}: ${
    differenza > 0 ? `${euro(differenza)} in più` : differenza < 0 ? `${euro(-differenza)} in meno` : "quasi uguale"
  } rispetto a ${minuscolo(precedente)} allo stesso giorno.${completo ? "" : ` A fine ${minuscolo(precedente)} il totale era ${euro(finePrima)}.`}`;

  // Grafico del ritmo: spesa cumulata giorno per giorno, mese attuale contro mese prima.
  const puntiAttuale: [number, number][] = [[0, 0], ...(attuale?.cumulato.slice(0, contati).map((c) => [c.giorno, c.uscite] as [number, number]) ?? [])];
  const puntiPrima: [number, number][] = [[0, 0], ...(prima?.cumulato.map((c) => [c.giorno, c.uscite] as [number, number]) ?? [])];
  const massimo = Math.max(100, ...puntiAttuale.map((p) => p[1]), ...puntiPrima.map((p) => p[1]));
  const passo = massimo > 150000 ? 50000 : massimo > 60000 ? 30000 : massimo > 25000 ? 10000 : 5000;
  const yMax = Math.ceil((massimo * 1.1) / passo) * passo;
  const xP = (giorno: number) => (giorno / 31) * 100;
  const yP = (v: number) => 100 - (v / yMax) * 100;
  const striscia = (punti: [number, number][], colore: string, spessore: number): CSSProperties => {
    const su = punti.map(([g, v]) => `${f(xP(g))}% calc(${f(yP(v))}% - ${spessore}px)`);
    const giu = punti.map(([g, v]) => `${f(xP(g))}% calc(${f(yP(v))}% + ${spessore}px)`).reverse();
    return { position: "absolute", inset: 0, background: colore, clipPath: `polygon(${[...su, ...giu].join(", ")})`, transition: "clip-path .5s cubic-bezier(.2,.7,.2,1)" };
  };
  const tacche: number[] = [];
  for (let v = 0; v <= yMax; v += passo) tacche.push(v);

  const uscite = (m: Movimento) => (m.categoria !== TRASFERIMENTO && m.importo < 0 ? -m.importo : 0);
  const entrate = (xs: Movimento[]) => xs.filter((m) => m.categoria !== TRASFERIMENTO && m.importo > 0).reduce((s, m) => s + m.importo, 0);
  const giorniMedia = Math.max(1, contati);
  const confronto = (a: number, b: number) => {
    const d = a - b;
    if (d === 0) return `= ${minuscolo(precedente)}`;
    return `${d > 0 ? "▲" : "▼"} ${euro(Math.abs(d))}${b ? ` (${d > 0 ? "+" : "−"}${Math.abs(Math.round((d / b) * 100))}%)` : ""} rispetto a ${minuscolo(precedente)}`;
  };
  const indicatori = [
    { nome: "Entrate", valore: euro(attuale?.entrate ?? 0), nota: confronto(attuale?.entrate ?? 0, prima?.entrate ?? 0), colore: "var(--pos)" },
    { nome: "Uscite", valore: euro(attuale?.uscite ?? 0), nota: completo ? confronto(attuale?.uscite ?? 0, prima?.uscite ?? 0) : `a ${minuscolo(precedente)} in tutto ${euro(prima?.uscite ?? 0)}`, colore: "var(--neg)" },
    { nome: "Differenza", valore: euro(attuale?.differenza ?? 0, true), nota: `a ${minuscolo(precedente)} era ${euro(prima?.differenza ?? 0, true)}`, colore: "var(--ink)" },
    { nome: "Spesa media al giorno", valore: euro(Math.round((attuale?.uscite ?? 0) / giorniMedia)), nota: completo ? `mese completo, ${giorniMese} giorni` : `${contati} giorni contati finora`, colore: "var(--ink)" },
  ];

  const categoriePrima = new Map((prima?.per_categoria ?? []).map((c) => [c.categoria, c.uscite]));
  const massimoCategoria = attuale?.per_categoria[0]?.uscite || 1;
  const settimane = (attuale?.per_settimana ?? []).map((s) => {
    const dentro = movimenti.filter((m) => m.data >= s.inizio && m.data <= s.fine);
    const grande = [...dentro].sort((a, b) => uscite(b) - uscite(a))[0];
    return {
      s,
      entrate: entrate(dentro),
      uscite: dentro.reduce((t, m) => t + uscite(m), 0),
      grande: grande && uscite(grande) > 0 ? `${nomeNegozio(grande.descrizione)} · ${euro(uscite(grande))}` : "—",
      quanti: dentro.length,
    };
  });
  const online = movimenti.filter((m) => m.categoria === "Acquisti online" && m.importo < 0);
  const negozi = new Map<string, { quanti: number; totale: number }>();
  for (const m of movimenti) {
    const u = uscite(m);
    if (u > 0) {
      const nome = nomeNegozio(m.descrizione);
      const voce = negozi.get(nome) ?? { quanti: 0, totale: 0 };
      negozi.set(nome, { quanti: voce.quanti + 1, totale: voce.totale + u });
    }
  }
  const principali = [...negozi.entries()].sort((a, b) => b[1].totale - a[1].totale).slice(0, 5);
  const massimoNegozio = principali[0]?.[1].totale || 1;
  const prossimoDisattivato = mese >= meseOggi;
  const indietroDisattivato = (prima?.movimenti ?? 0) === 0;

  return (
    <>
      <header className="testata">
        <div className="testata-titoli">
          <small>Pagina del mese · {unConto ? unConto.nome : conti.length === 2 ? "entrambi i conti" : "tutti i conti"}</small>
          <h1>{nomeMese(mese)}</h1>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          <button type="button" className="bottone secondario" disabled={indietroDisattivato} onClick={() => setMese(precedente)}>← {nomeMese(precedente).split(" ")[0]}</button>
          <button type="button" className="bottone secondario" disabled={prossimoDisattivato} onClick={() => setMese(meseSuccessivo(mese))}>{nomeMese(meseSuccessivo(mese)).split(" ")[0]} →</button>
          <FiltroConti conti={conti} scelto={conto} scegli={setConto} />
        </div>
      </header>

      <AvvisoErrore errore={errore} />
      <section className="griglia-kpi">
        {indicatori.map((k) => (
          <div key={k.nome} className="kpi">
            <small>{k.nome}</small>
            <strong style={{ fontSize: 28, color: k.colore }}>{k.valore}</strong>
            <span>{k.nota}</span>
          </div>
        ))}
      </section>

      <div className="scheda">
        <h2>Stai spendendo più o meno del mese prima?</h2>
        <span style={stileVerdetto}>{verdetto}</span>
        <span className="sottotitolo">{titoloRitmo}</span>
        <div className="legenda">
          <span><span style={{ width: 22, height: 4, borderRadius: 2, background: coloreAttuale }} />{nomeMese(mese).split(" ")[0]}: {euro(oraAttuale)} al {contati} {meseBreve(mese)}</span>
          <span><span style={{ width: 22, height: 2, borderRadius: 2, background: colorePrima }} />{nomeMese(precedente).split(" ")[0]}: {euro(oraPrima)} allo stesso giorno · {euro(finePrima)} a fine mese</span>
        </div>
        <div role="img" aria-label={titoloRitmo} style={{ position: "relative", height: 220, marginLeft: 60, marginTop: 8 }}>
          {tacche.map((v) => (
            <div key={v}>
              <div style={{ position: "absolute", left: 0, right: 0, top: `${f(yP(v))}%`, borderTop: "1px solid var(--grid)" }} />
              <div style={{ position: "absolute", left: -60, width: 52, textAlign: "right", top: `${f(yP(v))}%`, transform: "translateY(-50%)", fontSize: 12, color: "var(--ink3)" }}>{(v / 100).toLocaleString("it-IT")} €</div>
            </div>
          ))}
          <div style={striscia(puntiPrima, colorePrima, 1)} />
          <div style={striscia(puntiAttuale, coloreAttuale, 2)} />
          {contati > 0 && !completo && <div style={{ position: "absolute", top: 0, bottom: 0, left: `${f(xP(contati))}%`, borderLeft: "1px dashed var(--ink3)", opacity: 0.6 }} />}
        </div>
        <div style={{ position: "relative", height: 18, marginLeft: 60 }}>
          {[1, 8, 15, 22, 29].map((g) => (
            <span key={g} style={{ position: "absolute", left: `${f(xP(g))}%`, transform: "translateX(-50%)", fontSize: 12, color: "var(--ink3)", whiteSpace: "nowrap" }}>{g} {meseBreve(mese)}</span>
          ))}
        </div>
        <span className="nota">La linea spessa è {minuscolo(mese)}, quella sottile {minuscolo(precedente)}: se la spessa sta sopra, stai spendendo di più.</span>
      </div>

      <section className="griglia">
        <div className="scheda">
          <h2>Categorie</h2>
          {attuale?.per_categoria.length ? (
            <ul className="lista" style={{ gap: 10 }}>
              {attuale.per_categoria.map((c) => {
                const prima = categoriePrima.get(c.categoria) ?? 0;
                const d = c.uscite - prima;
                const testo = d === 0 ? "uguale" : !prima ? "nuova" : `${d > 0 ? "▲ +" : "▼ −"}${Math.abs(Math.round((d / prima) * 100))}%`;
                return (
                  <li key={c.categoria} style={{ display: "grid", gridTemplateColumns: "10px minmax(110px, 1fr) 2fr auto 64px", gap: 10, alignItems: "center", fontSize: 14 }}>
                    <span className="quadretto" style={{ width: 10, height: 10, background: c.colore }} />
                    <span>{c.categoria}</span>
                    <span style={{ height: 10, background: "var(--grid)", borderRadius: 4 }}>
                      <span style={{ display: "block", height: "100%", borderRadius: 4, width: `${f((c.uscite / massimoCategoria) * 100)}%`, background: c.colore, transformOrigin: "left", animation: "growX .7s cubic-bezier(.2,.7,.2,1) both" }} />
                    </span>
                    <strong>{euro(c.uscite)}</strong>
                    <span style={{ textAlign: "right", fontSize: 12, fontWeight: 600, color: d === 0 ? "var(--ink3)" : d > 0 ? "var(--neg)" : "var(--pos)" }}>{testo}</span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="vuoto">Nessuna uscita in questo mese.</div>
          )}
        </div>

        <div className="scheda">
          <h2>Settimana per settimana</h2>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <thead>
              <tr style={{ textAlign: "left", color: "var(--ink3)", fontSize: 12 }}>
                <th style={{ fontWeight: 500, padding: "6px 0" }}>Settimana</th><th style={{ fontWeight: 500 }}>Entrate</th><th style={{ fontWeight: 500 }}>Uscite</th><th style={{ fontWeight: 500 }}>Spesa più grande</th><th style={{ fontWeight: 500, textAlign: "right" }}>Movimenti</th>
              </tr>
            </thead>
            <tbody>
              {settimane.map((w) => (
                <tr key={w.s.inizio} style={{ borderTop: "1px solid var(--line)" }}>
                  <td style={{ padding: "8px 0", fontWeight: 500 }}>{etichettaSettimana(w.s)}</td>
                  <td>{w.entrate ? euro(w.entrate) : "—"}</td>
                  <td>{euro(w.uscite)}</td>
                  <td className="a-capo" style={{ color: "var(--ink2)" }}>{w.grande}</td>
                  <td style={{ textAlign: "right" }}>{w.quanti}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="scheda">
          <h2>Acquisti online</h2>
          {online.length ? (
            <ul className="lista">
              {online.map((m) => (
                <li key={m.impronta} className="riga-movimento">
                  <small>{dataBreve(m.data)}</small>
                  <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                    <span style={{ fontSize: 14, fontWeight: 500 }}>{m.nota || "Articolo non indicato"}</span>
                    <small>{nomeNegozio(m.descrizione)} · {nomeConto(m.conto)}</small>
                  </span>
                  <strong style={{ fontSize: 14 }}>{euro(-m.importo)}</strong>
                </li>
              ))}
            </ul>
          ) : (
            <div className="vuoto">Nessun acquisto online in questo mese.</div>
          )}
          <span className="nota">Cosa hai comprato arriverà dalle email degli ordini (fase 8 della roadmap).</span>
        </div>

        <div className="scheda">
          <h2>Dove spendi di più</h2>
          {principali.length ? (
            <ul className="lista" style={{ gap: 10 }}>
              {principali.map(([nome, v]) => (
                <li key={nome} style={{ display: "grid", gridTemplateColumns: "minmax(120px, 1fr) 2fr auto", gap: 10, alignItems: "center", fontSize: 14 }}>
                  <span style={{ display: "flex", flexDirection: "column" }}><span>{nome}</span><small style={{ fontSize: 12, color: "var(--ink3)" }}>{v.quanti} {v.quanti === 1 ? "movimento" : "movimenti"}</small></span>
                  <span style={{ height: 10, background: "var(--grid)", borderRadius: 4 }}>
                    <span style={{ display: "block", height: "100%", borderRadius: 4, width: `${f((v.totale / massimoNegozio) * 100)}%`, background: unConto?.colore ?? "var(--ink2)", transformOrigin: "left", animation: "growX .7s cubic-bezier(.2,.7,.2,1) both" }} />
                  </span>
                  <strong>{euro(v.totale)}</strong>
                </li>
              ))}
            </ul>
          ) : (
            <div className="vuoto">Nessuna spesa in questo mese.</div>
          )}
        </div>
      </section>
    </>
  );
}
