// Grafici in HTML/CSS, come nella tavola approvata: aree con clip-path, torta con conic-gradient, colonne con div.
import { useState, type CSSProperties } from "react";
import type { CategoriaUscite, Conto, SaldoMese, SettimanaUscite } from "../api";
import { etichettaSettimana, euro, meseBreve, nomeMese, percentuale } from "../formato";

const f = (n: number) => n.toFixed(2);

/* ---------- Saldo mese per mese: un'area per conto + linea del totale ---------- */
export function GraficoSaldi({ saldi, conti }: { saldi: SaldoMese[]; conti: Conto[] }) {
  const [sopra, setSopra] = useState(-1);
  if (!saldi.length || !conti.length) return <div className="vuoto">Nessun saldo da mostrare.</div>;
  const n = saldi.length;
  const strati = conti.map((c) => ({ conto: c, valori: saldi.map((s) => Math.max(0, s.per_conto[c.id] ?? 0)) }));
  const cima = saldi.map((_, i) => strati.reduce((somma, s) => somma + s.valori[i], 0));
  const massimo = Math.max(...cima, 100);
  const passo = massimo > 300000 ? 100000 : massimo > 150000 ? 50000 : massimo > 60000 ? 20000 : 10000;
  const yMax = Math.ceil((massimo * 1.12) / passo) * passo;
  const xP = (i: number) => (n === 1 ? 50 : 3 + i * (94 / (n - 1)));
  const yP = (v: number) => 100 - (v / yMax) * 100;
  // base[k][i] = somma degli strati sotto lo strato k, nel mese i
  const basi = strati.map((_, k) => saldi.map((_, i) => strati.slice(0, k).reduce((t, s) => t + s.valori[i], 0)));
  const aree = strati.map((s, k) => {
    const alto = s.valori.map((v, i) => `${f(xP(i))}% ${f(yP(basi[k][i] + v))}%`);
    const basso = basi[k].map((b, i) => `${f(xP(i))}% ${f(yP(b))}%`).reverse();
    return { colore: s.conto.colore, poligono: [...alto, ...basso].join(", ") };
  });
  const sotto = cima.map((v, i) => `${f(xP(i))}% calc(${f(yP(v))}% - 1.5px)`);
  const sopraLinea = cima.map((v, i) => `${f(xP(i))}% calc(${f(yP(v))}% + 1.5px)`).reverse();
  const tacche: number[] = [];
  for (let t = 0; t <= yMax; t += passo) tacche.push(t);
  const ultimo = n - 1;
  const punto = (i: number, r: number): CSSProperties => ({
    position: "absolute", width: 2 * r, height: 2 * r, borderRadius: "50%", background: "var(--ink)", border: "2px solid var(--card)",
    left: `${f(xP(i))}%`, top: `${f(yP(cima[i]))}%`, transform: "translate(-50%, -50%)", boxSizing: "content-box", transition: "top .5s cubic-bezier(.2,.7,.2,1)",
  });
  return (
    <>
      <div className="legenda">
        {conti.map((c) => (
          <span key={c.id}><span className="quadretto" style={{ background: c.colore }} />{c.nome}</span>
        ))}
        {conti.length > 1 && <span><span style={{ width: 16, height: 3, borderRadius: 2, background: "var(--ink)" }} />Totale (linea)</span>}
      </div>
      <div
        role="img"
        aria-label={`Saldo a fine mese: ${saldi.map((s, i) => `${meseBreve(s.mese)} ${euro(cima[i])}`).join(", ")}`}
        onMouseLeave={() => setSopra(-1)}
        style={{ position: "relative", height: 240, marginLeft: 52, marginTop: 8 }}
      >
        {tacche.map((t) => (
          <div key={t}>
            <div style={{ position: "absolute", left: 0, right: 0, top: `${f(yP(t))}%`, borderTop: "1px solid var(--grid)" }} />
            <div style={{ position: "absolute", left: -56, width: 48, textAlign: "right", top: `${f(yP(t))}%`, transform: "translateY(-50%)", fontSize: 12, color: "var(--ink3)" }}>
              {t === 0 ? "0 €" : `${(t / 100).toLocaleString("it-IT")} €`}
            </div>
          </div>
        ))}
        {/* l'animazione di comparsa sta sul contenitore: sulle aree annullerebbe il loro ritaglio */}
        <div style={{ position: "absolute", inset: 0, animation: "reveal .9s ease both" }}>
          {aree.map((a, i) => (
            <div key={i} style={{ position: "absolute", inset: 0, background: a.colore, opacity: 0.9, clipPath: `polygon(${a.poligono})`, transition: "clip-path .5s cubic-bezier(.2,.7,.2,1)" }} />
          ))}
        </div>
        {conti.length > 1 && (
          <div style={{ position: "absolute", inset: 0, background: "var(--ink)", clipPath: `polygon(${[...sotto, ...sopraLinea].join(", ")})`, transition: "clip-path .5s cubic-bezier(.2,.7,.2,1)" }} />
        )}
        <div style={punto(ultimo, 4)} />
        <div style={{ position: "absolute", right: `${f(100 - xP(ultimo))}%`, top: `calc(${f(yP(cima[ultimo]))}% - 30px)`, fontSize: 13, fontWeight: 600, whiteSpace: "nowrap", background: "var(--card)", padding: "2px 6px", borderRadius: 6 }}>
          {euro(cima[ultimo])}
        </div>
        {saldi.map((s, i) => (
          <div key={s.mese} onMouseEnter={() => setSopra(i)} style={{ position: "absolute", top: 0, bottom: 0, left: `${f(Math.max(0, xP(i) - 47 / Math.max(1, n - 1)))}%`, width: `${f(94 / Math.max(1, n - 1))}%`, cursor: "crosshair" }} />
        ))}
        {sopra >= 0 && (
          <>
            <div style={{ position: "absolute", top: 0, bottom: 0, left: `${f(xP(sopra))}%`, borderLeft: "1px dashed var(--ink3)", pointerEvents: "none" }} />
            <div style={{ ...punto(sopra, 5), pointerEvents: "none" }} />
            <div
              style={{
                position: "absolute", top: 0, zIndex: 2, background: "var(--tip)", color: "var(--tipInk)", fontSize: 12, padding: "10px 12px", borderRadius: 10, minWidth: 170, pointerEvents: "none", boxShadow: "0 6px 20px rgba(0,0,0,.18)",
                ...(xP(sopra) > 55 ? { right: `calc(${f(100 - xP(sopra))}% + 12px)` } : { left: `calc(${f(xP(sopra))}% + 12px)` }),
              }}
            >
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Fine {nomeMese(saldi[sopra].mese).split(" ")[0].toLowerCase()}</div>
              {strati.map((s) => (
                <div key={s.conto.id} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}><span>{s.conto.nome}</span><span>{euro(s.valori[sopra])}</span></div>
              ))}
              {conti.length > 1 && <div style={{ display: "flex", justifyContent: "space-between", gap: 12, fontWeight: 600 }}><span>Totale</span><span>{euro(cima[sopra])}</span></div>}
            </div>
          </>
        )}
      </div>
      <div style={{ position: "relative", height: 18, marginLeft: 52 }}>
        {saldi.map((s, i) => (
          <span key={s.mese} style={{ position: "absolute", left: `${f(xP(i))}%`, transform: "translateX(-50%)", fontSize: 12, color: "var(--ink3)" }}>{meseBreve(s.mese)}</span>
        ))}
      </div>
    </>
  );
}

/* ---------- Torta delle uscite per categoria ---------- */
export function Torta({ categorie, titoloCentro }: { categorie: CategoriaUscite[]; titoloCentro: string }) {
  const [scelta, setScelta] = useState(-1);
  const totale = categorie.reduce((s, c) => s + c.uscite, 0);
  let progresso = 0;
  const fermate: string[] = [];
  const confini: [number, number][] = [];
  for (const [i, c] of categorie.entries()) {
    const p = (c.uscite / (totale || 1)) * 100;
    const colore = scelta < 0 || scelta === i ? c.colore : `${c.colore}40`;
    fermate.push(`${colore} ${f(progresso)}% ${f(progresso + p - 0.4)}%`, `var(--card) ${f(progresso + p - 0.4)}% ${f(progresso + p)}%`);
    confini.push([progresso, progresso + p]);
    progresso += p;
  }
  const centro = scelta >= 0 && categorie[scelta]
    ? { k: categorie[scelta].categoria, v: euro(categorie[scelta].uscite), p: `${percentuale(categorie[scelta].uscite, totale)} delle uscite` }
    : { k: titoloCentro, v: euro(totale), p: `${categorie.length} categorie` };
  const muovi = (e: React.MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
    const distanza = Math.sqrt(dx * dx + dy * dy), raggio = r.width / 2;
    let indice = -1;
    if (distanza > raggio * 0.33 && distanza <= raggio) {
      const pc = (((Math.atan2(dx, -dy) * 180) / Math.PI + 360) % 360) / 3.6;
      confini.forEach(([a, b], i) => { if (pc >= a && pc < b) indice = i; });
    }
    if (indice !== scelta) setScelta(indice);
  };
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 24, alignItems: "center" }} onMouseLeave={() => setScelta(-1)}>
      <div
        role="img"
        aria-label={`Uscite per categoria: ${categorie.map((c) => `${c.categoria} ${euro(c.uscite)}`).join(", ")}`}
        onMouseMove={muovi}
        style={{
          position: "relative", width: 220, height: 220, flex: "0 0 220px", borderRadius: "50%", cursor: "pointer", animation: "spinIn .9s cubic-bezier(.2,.7,.2,1) both",
          transition: "transform .25s ease", transform: `scale(${scelta >= 0 ? 1.03 : 1})`,
          background: `conic-gradient(${fermate.length ? fermate.join(", ") : "var(--line) 0% 100%"})`,
        }}
      >
        <div style={{ position: "absolute", inset: "24%", borderRadius: "50%", background: "var(--card)", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", textAlign: "center", pointerEvents: "none" }}>
          <span style={{ fontSize: 12, color: "var(--ink3)" }}>{centro.k}</span>
          <strong style={{ fontSize: 20 }}>{centro.v}</strong>
          <span style={{ fontSize: 12, color: "var(--ink3)" }}>{centro.p}</span>
        </div>
      </div>
      <ul style={{ listStyle: "none", margin: 0, padding: 0, flex: "1 1 220px", display: "flex", flexDirection: "column", gap: 2 }}>
        {categorie.map((c, i) => (
          <li key={c.categoria} onMouseEnter={() => setScelta(i)} style={{ display: "grid", gridTemplateColumns: "12px 1fr auto 40px", gap: 10, alignItems: "center", padding: "6px 8px", borderRadius: 8, fontSize: 14, transition: "background .15s ease", background: scelta === i ? "var(--chip)" : "transparent" }}>
            <span className="quadretto" style={{ background: c.colore }} />
            <span>{c.categoria}</span>
            <strong>{euro(c.uscite)}</strong>
            <span style={{ color: "var(--ink3)", textAlign: "right" }}>{percentuale(c.uscite, totale)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/* ---------- Uscite per settimana: colonne divise per conto ---------- */
export function ColonneSettimane({ settimane, conti, oggi }: { settimane: SettimanaUscite[]; conti: Conto[]; oggi: string }) {
  const [settimana, setSettimana] = useState(-1);
  const [pezzo, setPezzo] = useState("");
  const totali = settimane.map((s) => Object.values(s.per_conto).reduce((a, b) => a + b, 0));
  const massimo = Math.max(...totali, 1);
  const mostrati = conti.filter((c) => settimane.some((s) => c.id in s.per_conto));
  const nome = (id: string) => conti.find((c) => c.id === id)?.nome ?? id;
  let dettaglio = "Passa sopra una colonna per vedere quanto hai speso con ogni conto.";
  if (settimana >= 0) {
    const s = settimane[settimana];
    const [, idPezzo] = pezzo.split("|");
    if (idPezzo && pezzo.startsWith(`${settimana}|`)) {
      dettaglio = `Settimana ${etichettaSettimana(s)} · ${nome(idPezzo)}: ${euro(s.per_conto[idPezzo])} (${percentuale(s.per_conto[idPezzo], totali[settimana])} della settimana)`;
    } else {
      const parti = Object.entries(s.per_conto).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
      dettaglio = `Settimana ${etichettaSettimana(s)}: ${parti.length ? parti.map(([id, v]) => `${nome(id)} ${euro(v)} (${percentuale(v, totali[settimana])})`).join(" · ") : "nessuna uscita"}`;
    }
  }
  return (
    <>
      <div className="legenda">
        {mostrati.map((c) => (
          <span key={c.id}><span className="quadretto" style={{ background: c.colore }} />{c.nome}</span>
        ))}
      </div>
      <div
        role="img"
        aria-label={`Uscite per settimana, divise per conto: ${settimane.map((s, i) => `${etichettaSettimana(s)} ${euro(totali[i])}`).join("; ")}`}
        onMouseLeave={() => { setSettimana(-1); setPezzo(""); }}
        style={{ display: "grid", gridTemplateColumns: `repeat(${Math.max(1, settimane.length)}, minmax(0, 1fr))`, gap: 16, alignItems: "end", height: 210, borderBottom: "1px solid var(--line)" }}
      >
        {settimane.map((s, i) => {
          const parti = mostrati.filter((c) => (s.per_conto[c.id] ?? 0) > 0);
          const inCorso = s.inizio <= oggi && oggi <= s.fine;
          return (
            <div key={s.inizio} onMouseEnter={() => { if (settimana !== i) { setSettimana(i); setPezzo(""); } }} style={{ height: "100%", display: "flex", flexDirection: "column", justifyContent: "flex-end", alignItems: "center", gap: 6 }}>
              <span style={{ fontSize: 13, fontWeight: 600 }}>{euro(totali[i])}</span>
              <div
                style={{
                  display: "flex", flexDirection: "column-reverse", gap: 2, overflow: "hidden", width: "64%", maxWidth: 72, borderRadius: "4px 4px 0 0",
                  outline: settimana === i ? "2px solid var(--ink)" : "0", outlineOffset: 2,
                  minHeight: parti.length * 10 + Math.max(0, parti.length - 1) * 2, height: `${f((totali[i] / massimo) * 82)}%`,
                  transformOrigin: "bottom", animation: `growY .7s cubic-bezier(.2,.7,.2,1) ${(0.1 + i * 0.07).toFixed(2)}s both`,
                  transition: "height .4s cubic-bezier(.2,.7,.2,1)", opacity: inCorso ? 0.4 : 0.9,
                }}
              >
                {parti.map((c) => (
                  <div
                    key={c.id}
                    title={`${c.nome}: ${euro(s.per_conto[c.id])}`}
                    onMouseEnter={() => { setSettimana(i); setPezzo(`${i}|${c.id}`); }}
                    style={{ flex: `${s.per_conto[c.id]} 0 0`, minHeight: 10, cursor: "pointer", background: c.colore, filter: pezzo === `${i}|${c.id}` ? "brightness(1.15) saturate(1.1)" : undefined, transition: "flex-grow .4s cubic-bezier(.2,.7,.2,1), filter .15s ease" }}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.max(1, settimane.length)}, minmax(0, 1fr))`, gap: 16, textAlign: "center", fontSize: 12, color: "var(--ink3)", marginTop: -6 }}>
        {settimane.map((s) => <span key={s.inizio}>{etichettaSettimana(s)}</span>)}
      </div>
      <span aria-live="polite" style={{ fontSize: 13, color: "var(--ink2)", minHeight: 20 }}>{dettaglio}</span>
      <span className="nota">Ogni colonna è divisa per conto: più spendi con un conto, più è grande il suo pezzo. La colonna chiara è la settimana in corso.</span>
    </>
  );
}
