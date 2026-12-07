import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Panoramica } from "./Panoramica";

const conti = [
  { id: "uc", banca: "UniCredit", nome: "UniCredit", tipo: "Conto corrente", colore: "#0d9488", saldo: 164301 },
  { id: "rv", banca: "Revolut", nome: "Revolut", tipo: "Conto personale", colore: "#7c3aed", saldo: 38485 },
];
const saldi = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"].map((mese, i) => ({
  mese,
  per_conto: { uc: 150000 + i * 2000, rv: 30000 + i * 1000 },
  totale: 180000 + i * 3000,
}));
const riepilogo = {
  mese: "2026-10",
  entrate: 99000,
  uscite: 83329,
  differenza: 15671,
  movimenti: 22,
  per_categoria: [
    { categoria: "Casa e bollette", uscite: 42000, colore: "#2a78d6" },
    { categoria: "Da controllare", uscite: 500, colore: "#f59e0b" },
  ],
  per_settimana: [
    { inizio: "2026-10-01", fine: "2026-10-04", per_conto: { uc: 42999, rv: 3809 } },
    { inizio: "2026-10-05", fine: "2026-10-11", per_conto: { uc: 6580, rv: 0 } },
  ],
  cumulato: [],
};
const vuoto = { ...riepilogo, entrate: 0, uscite: 0, differenza: 0, movimenti: 0, per_categoria: [], per_settimana: [] };
const movimenti = [
  { impronta: "a", conto: "uc", data: "2026-10-22", descrizione: "ESSELUNGA", nota: "", importo: -3460, categoria: "Spesa alimentare", categoria_manuale: 0 },
];

let chiamate: string[] = [];
beforeEach(() => {
  chiamate = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      chiamate.push(url);
      let dati: unknown = riepilogo;
      if (url.startsWith("/api/conti")) dati = conti;
      else if (url.startsWith("/api/saldi")) dati = saldi;
      else if (url.startsWith("/api/movimenti")) dati = movimenti;
      else if (url.includes("conto=rv")) dati = vuoto;
      return Promise.resolve(new Response(JSON.stringify(dati)));
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("mostra indicatori, saldo diviso per conto e ultimi movimenti", async () => {
  render(<Panoramica mese="2026-10" />);
  expect(await screen.findByText("2.027,86 €")).toBeInTheDocument(); // somma dei saldi di oggi dei conti
  expect(screen.getByText("990,00 €")).toBeInTheDocument();
  expect(screen.getByText("833,29 €")).toBeInTheDocument();
  expect(screen.getByText("+156,71 €")).toBeInTheDocument();
  expect(screen.getByText("ESSELUNGA")).toBeInTheDocument();
  expect(screen.getByText(/La voce più grande è casa e bollette: 50%/)).toBeInTheDocument();
});

test("il filtro per conto chiede i dati di quel conto", async () => {
  render(<Panoramica mese="2026-10" />);
  await screen.findByText("833,29 €");
  await act(async () => fireEvent.click(screen.getByRole("button", { name: /Revolut/ })));
  expect(chiamate.some((u) => u.startsWith("/api/riepilogo") && u.includes("conto=rv"))).toBe(true);
  expect((await screen.findAllByText("Nessuna uscita a ottobre")).length).toBe(2); // torta e colonne
});

test("Panoramica: se i dati non arrivano lo dice", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  render(<Panoramica mese="2026-10" />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Non riesco a leggere i dati");
});
