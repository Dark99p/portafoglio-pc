import { useEffect, useState } from "react";
import { api, type ReportSettimana } from "../api";
import { euro, nomeMese } from "../formato";
import { AvvisoErrore } from "./AvvisoErrore";

const MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];

function giorno(iso: string): { g: number; mese: string } {
  return { g: Number(iso.slice(8, 10)), mese: MESI[Number(iso.slice(5, 7)) - 1] };
}

/** "12–18 ottobre", oppure "28 settembre – 4 ottobre" quando la settimana passa da un mese all'altro. */
function periodo(inizio: string, fine: string): string {
  const a = giorno(inizio);
  const b = giorno(fine);
  return a.mese === b.mese ? `${a.g}–${b.g} ${b.mese}` : `${a.g} ${a.mese} – ${b.g} ${b.mese}`;
}

function etichettaLunedi(iso: string): string {
  const d = giorno(iso);
  return `Lunedì ${d.g} ${d.mese}`;
}

export function Report() {
  const [elenco, setElenco] = useState<{ lunedi: string; pdf: boolean }[]>([]);
  const [scelto, setScelto] = useState("");
  const [report, setReport] = useState<ReportSettimana | null>(null);
  const [errore, setErrore] = useState<unknown>(null);

  useEffect(() => {
    api.elencoReport().then((e) => { setElenco(e); setScelto(e[0]?.lunedi ?? ""); }).catch(setErrore);
  }, []);

  useEffect(() => {
    if (!scelto) return;
    let attivo = true;
    api.report(scelto).then((r) => { if (attivo) { setReport(r); setErrore(null); } }).catch((e) => attivo && setErrore(e));
    return () => { attivo = false; };
  }, [scelto]);

  const conPdf = elenco.find((e) => e.lunedi === scelto)?.pdf;
  const massimo = Math.max(1, ...(report?.per_categoria.map((c) => c.speso) ?? []));
  const nomeMeseCorto = report ? nomeMese(report.mese.nome).split(" ")[0] : "";
  const mesePrima = report ? MESI[(Number(report.mese.nome.slice(5, 7)) + 10) % 12] : "";

  return (
    <>
      <header className="testata">
        <div className="testata-titoli">
          <small>{report ? `Report di ${etichettaLunedi(report.lunedi).toLowerCase()}` : "Report del lunedì"}</small>
          <h1>{report ? `Settimana ${periodo(report.inizio, report.fine)}` : "Report del lunedì"}</h1>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
          <label className="campo">Settimana
            <select value={scelto} onChange={(e) => setScelto(e.target.value)}>
              {elenco.map((e) => <option key={e.lunedi} value={e.lunedi}>{etichettaLunedi(e.lunedi)}{e.pdf ? " · PDF" : ""}</option>)}
            </select>
          </label>
          {conPdf && (
            <a className="bottone secondario" href={`/api/report/pdf?lunedi=${scelto}`} target="_blank" rel="noopener noreferrer"
              style={{ display: "inline-flex", alignItems: "center", textDecoration: "none" }}>Apri il PDF</a>
          )}
        </div>
      </header>
      <AvvisoErrore errore={errore} />

      {report && (
        <div className="griglia" style={{ animation: "pageIn .35s cubic-bezier(.2,.7,.2,1) both" }}>
          <section className="scheda" aria-label="Quanto hai speso">
            <span className="sottotitolo">Hai speso</span>
            <strong style={{ fontSize: 40, fontWeight: 700, color: "var(--neg)", letterSpacing: "-0.01em" }}>{euro(report.speso)}</strong>
            <span className="sottotitolo">
              {report.differenza === 0
                ? `Come la settimana prima (${euro(report.speso_prima)})`
                : `${report.differenza > 0 ? "▲" : "▼"} ${euro(Math.abs(report.differenza))} rispetto alla settimana prima (${euro(report.speso_prima)})`}
            </span>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 12, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
              {report.per_conto.map((c) => (
                <div key={c.id} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                  <span className="sottotitolo" style={{ display: "flex", alignItems: "center", gap: 6 }}><span className="pallino" style={{ background: c.colore }} />{c.nome}</span>
                  <strong style={{ fontSize: 15 }}>{euro(c.speso)}</strong>
                </div>
              ))}
            </div>
          </section>

          <section className="scheda" aria-label="Per cosa">
            <h2>Per cosa</h2>
            {report.per_categoria.length === 0 ? <span className="vuoto">Nessuna spesa in questa settimana.</span> : report.per_categoria.map((c) => (
              <div key={c.categoria} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
                  <span>{c.categoria}</span><strong>{euro(c.speso)}</strong>
                </div>
                <div style={{ height: 8, borderRadius: 4, background: "var(--grid)" }} aria-hidden="true">
                  <div style={{ width: `${(c.speso / massimo) * 100}%`, height: "100%", borderRadius: 4, background: c.colore }} />
                </div>
              </div>
            ))}
          </section>

          {report.piu_alte.length > 0 && (
            <section className="scheda" aria-label="Le spese più alte">
              <h2>Le {report.piu_alte.length === 1 ? "spesa più alta" : `${report.piu_alte.length} spese più alte`}</h2>
              {report.piu_alte.map((s) => (
                <div key={`${s.data}-${s.descrizione}-${s.importo}`} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                  <span style={{ display: "flex", flexDirection: "column" }}>
                    <span style={{ fontSize: 14, fontWeight: 600 }}>{s.descrizione}</span>
                    <span className="nota">{s.articoli && s.articoli.length ? s.articoli.join(", ") : s.categoria} · {s.conto}</span>
                  </span>
                  <strong style={{ fontSize: 14 }}>{euro(s.importo)}</strong>
                </div>
              ))}
            </section>
          )}

          <section className="scheda" aria-label="Il mese finora" style={{ background: "var(--chipOn)", color: "var(--chipOnInk)", borderColor: "var(--chipOn)" }}>
            <h2>{nomeMeseCorto} finora</h2>
            <span style={{ fontSize: 14 }}>
              {`${euro(report.mese.speso)} spesi in ${report.mese.giorni} ${report.mese.giorni === 1 ? "giorno" : "giorni"}. A ${mesePrima}, allo stesso giorno, eri a ${euro(report.mese.prima)}.`}
            </span>
          </section>
        </div>
      )}
    </>
  );
}
