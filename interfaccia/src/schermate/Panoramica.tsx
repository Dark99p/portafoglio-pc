import { useEffect, useState } from "react";
import { api, type Conto, type Movimento, type Riepilogo, type SaldoMese } from "../api";
import { dataBreve, etichettaSettimana, euro, meseBreve, nomeMese, percentuale } from "../formato";
import { AvvisoErrore } from "./AvvisoErrore";
import { ColonneSettimane, GraficoSaldi, Torta } from "./grafici";
import { etichettaDati, useProva } from "../modalita";

const OGGI = new Date().toISOString().slice(0, 10);

// Valori da DESIGN.md (classi Tailwind sui token): una scheda e il titolo di sezione, uguali in tutta la pagina.
const SCHEDA = "flex flex-col gap-3 rounded-container border border-line bg-surface p-5 animate-[rise_.5s_cubic-bezier(.2,.7,.2,1)_both]";
const TITOLO = "m-0 text-h2 text-ink";

export function FiltroConti({ conti, scelto, scegli }: { conti: Conto[]; scelto: string; scegli: (id: string) => void }) {
  const voci = [{ id: "tutti", nome: "Tutti i conti", colore: "var(--ink3)" }, ...conti];
  return (
    <div role="group" aria-label="Filtra per conto" className="flex flex-wrap gap-1 rounded-group border border-line-control bg-surface p-1">
      {voci.map((v) => (
        <button key={v.id} type="button" aria-pressed={v.id === scelto} onClick={() => scegli(v.id)}
          className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-lg border-0 bg-transparent px-3.5 text-body font-semibold text-muted hover:bg-chip hover:text-ink aria-pressed:bg-chip-on aria-pressed:text-on-chip-on aria-pressed:hover:bg-chip-on aria-pressed:hover:text-on-chip-on aria-pressed:hover:opacity-90">
          <span aria-hidden="true" className="size-2.5 shrink-0 rounded-full" style={{ background: v.colore }} />
          {v.nome}
        </button>
      ))}
    </div>
  );
}

function Cifra({ etichetta, valore, colore }: { etichetta: string; valore: string; colore: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-small text-muted">{etichetta}</dt>
      <dd className={`m-0 text-figure ${colore}`}>{valore}</dd>
    </div>
  );
}

export function Panoramica({ mese }: { mese: string }) {
  const prova = useProva();
  const [conto, setConto] = useState("tutti");
  const [conti, setConti] = useState<Conto[]>([]);
  const [saldi, setSaldi] = useState<SaldoMese[]>([]);
  const [riepilogo, setRiepilogo] = useState<Riepilogo | null>(null);
  const [ultimi, setUltimi] = useState<Movimento[]>([]);
  const [errore, setErrore] = useState<unknown>(null);
  const filtro = conto === "tutti" ? null : conto;

  useEffect(() => {
    api.conti().then(setConti).catch(() => setConti([]));
    api.saldi(6).then(setSaldi).catch(() => setSaldi([]));
  }, []);

  useEffect(() => {
    let attivo = true;
    api
      .riepilogo(mese, filtro)
      .then((r) => {
        if (!attivo) return;
        setRiepilogo(r);
        setErrore(null);
      })
      .catch((e: unknown) => {
        if (!attivo) return;
        setRiepilogo(null);
        setErrore(e);
      });
    api.movimenti({ conto: filtro }).then((m) => attivo && setUltimi(m.slice(0, 6))).catch(() => attivo && setUltimi([]));
    return () => {
      attivo = false;
    };
  }, [mese, filtro]);

  const mostrati = filtro ? conti.filter((c) => c.id === filtro) : conti;
  const saldoOggi = mostrati.reduce((s, c) => s + c.saldo, 0);
  const nomeDelMese = nomeMese(mese).split(" ")[0].toLowerCase();
  const nomeConto = (id: string) => conti.find((c) => c.id === id)?.nome ?? id;

  const totali = saldi.map((s) => mostrati.reduce((t, c) => t + (s.per_conto[c.id] ?? 0), 0));
  const titoloSaldi = totali.length >= 2
    ? `Oggi ${euro(saldoOggi)} · ${euro(totali.at(-1)! - totali.at(-2)!, true)} da ${nomeMese(saldi.at(-2)!.mese).split(" ")[0].toLowerCase()}, ${euro(totali.at(-1)! - totali[0], true)} da ${nomeMese(saldi[0].mese).split(" ")[0].toLowerCase()}`
    : `Oggi ${euro(saldoOggi)}`;

  const categorie = riepilogo?.per_categoria ?? [];
  const totaleUscite = riepilogo?.uscite ?? 0;
  const titoloTorta = categorie.length
    ? `La voce più grande è ${categorie[0].categoria.toLowerCase()}: ${percentuale(categorie[0].uscite, totaleUscite)} delle uscite del mese`
    : `Nessuna uscita a ${nomeDelMese}`;
  const settimane = riepilogo?.per_settimana ?? [];
  const totaliSettimane = settimane.map((s) => Object.values(s.per_conto).reduce((a, b) => a + b, 0));
  const piuCara = totaliSettimane.indexOf(Math.max(...totaliSettimane));
  const titoloColonne = totaliSettimane.some((v) => v > 0)
    ? `La settimana più cara è ${etichettaSettimana(settimane[piuCara])} (${euro(totaliSettimane[piuCara])})`
    : `Nessuna uscita a ${nomeDelMese}`;

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <small className="text-small text-subtle">{etichettaDati(prova)}{ultimi[0] ? ` · aggiornati al ${dataBreve(ultimi[0].data)}` : ""}</small>
          <h1 className="m-0 text-h1 text-ink">{nomeMese(mese)}</h1>
        </div>
        <FiltroConti conti={conti} scelto={conto} scegli={setConto} />
      </header>

      <AvvisoErrore errore={errore} />

      {/* Un solo numero domina la pagina: il saldo. Il mese è un riquadro solo, con tre cifre sulla stessa linea. */}
      <section aria-label="Saldo e mese" className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] items-stretch gap-4">
        <div className={SCHEDA}>
          <span className="text-small text-muted">
            {filtro ? `Saldo ${nomeConto(filtro)}` : `Saldo totale (${conti.length} ${conti.length === 1 ? "conto" : "conti"})`}
          </span>
          <strong className="text-display text-ink">{euro(saldoOggi)}</strong>
          {totali.length >= 2 && (
            <span className="text-small text-muted">{euro(totali.at(-1)! - totali.at(-2)!, true)} rispetto a fine {meseBreve(saldi.at(-2)!.mese)}</span>
          )}
          {!filtro && conti.length > 1 && (
            <ul aria-label="Saldo per conto" className="m-0 mt-1 flex list-none flex-col gap-2 border-t border-line p-0 pt-3">
              {conti.map((c) => (
                <li key={c.id} className="grid grid-cols-[10px_1fr_auto] items-center gap-2 text-body">
                  <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ background: c.colore }} />
                  <span className="min-w-0 truncate text-muted">{c.nome}</span>
                  <strong className="font-semibold text-ink">{euro(c.saldo)}</strong>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className={SCHEDA}>
          <h2 className={TITOLO}>{nomeMese(mese)}: entrate e uscite</h2>
          <dl className="m-0 grid grid-cols-[repeat(auto-fit,minmax(130px,1fr))] items-baseline gap-4">
            <Cifra etichetta="Entrate" valore={euro(riepilogo?.entrate ?? 0)} colore="text-positive" />
            <Cifra etichetta="Uscite" valore={euro(totaleUscite)} colore="text-negative" />
            <Cifra etichetta="Differenza" valore={euro(riepilogo?.differenza ?? 0, true)} colore="text-ink" />
          </dl>
          <span className="mt-auto text-caption text-subtle">
            {riepilogo?.movimenti ?? 0} movimenti. I trasferimenti tra i tuoi conti non contano.
          </span>
        </div>
      </section>

      <section aria-label="Grafici e ultimi movimenti" className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,380px),1fr))] items-start gap-4">
        <div className={SCHEDA}>
          <h2 className={TITOLO}>Quanto hai sui conti, mese per mese</h2>
          <span className="text-body text-muted">{titoloSaldi}</span>
          <GraficoSaldi saldi={saldi} conti={mostrati} />
          <span className="text-caption text-subtle">Saldo a fine mese. Passa il mouse su un mese per i dettagli.</span>
        </div>
        <div className={SCHEDA}>
          <h2 className={TITOLO}>Dove vanno i soldi</h2>
          <span className="text-body text-muted">{titoloTorta}</span>
          {categorie.length
            ? <Torta categorie={categorie} titoloCentro={`Uscite di ${nomeDelMese}`} />
            : <div className="p-6 text-center text-body text-subtle">Nessuna uscita in questo mese.</div>}
        </div>
        <div className={SCHEDA}>
          <h2 className={TITOLO}>Uscite per settimana</h2>
          <span className="text-body text-muted">{titoloColonne}</span>
          <ColonneSettimane settimane={settimane} conti={mostrati} oggi={OGGI} />
        </div>
        <div className={SCHEDA}>
          <div className="flex items-center justify-between gap-3">
            <h2 className={TITOLO}>Ultimi movimenti</h2>
            {/* area di almeno 24×24 px (WCAG 2.5.8) */}
            <a href="#/conti" className="-mr-2 inline-flex min-h-8 items-center rounded-control px-2 text-small font-medium text-positive hover:text-ink">Vedi tutti</a>
          </div>
          {ultimi.length ? (
            <ul className="m-0 flex list-none flex-col p-0">
              {ultimi.map((m) => {
                const trasferimento = m.categoria === "Trasferimento tra conti";
                const coloreImporto = trasferimento ? "text-subtle" : m.importo > 0 ? "text-positive" : "text-ink";
                return (
                  <li key={m.impronta} className="grid grid-cols-[52px_1fr_auto] items-center gap-3 border-t border-line py-2.5">
                    <small className="text-caption text-subtle">{dataBreve(m.data)}</small>
                    <span className="flex min-w-0 flex-col gap-0.5">
                      <span className="truncate text-body font-medium text-ink">{m.descrizione}</span>
                      <small className="truncate text-caption text-subtle">{m.categoria ?? "Da controllare"} · {nomeConto(m.conto)}</small>
                    </span>
                    <span className={`whitespace-nowrap text-body font-semibold ${coloreImporto}`}>{euro(m.importo, !trasferimento)}</span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="p-6 text-center text-body text-subtle">Nessun movimento.</div>
          )}
        </div>
      </section>
    </>
  );
}
