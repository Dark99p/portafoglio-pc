import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Mesi } from "./Mesi";

const conti = [{ id: "uc", banca: "UniCredit", nome: "UniCredit", tipo: "Conto corrente", colore: "#0d9488", saldo: 100000 }];
const cumulato = (fino: number, valore: (g: number) => number) => Array.from({ length: fino }, (_, i) => ({ giorno: i + 1, uscite: valore(i + 1) }));
const ottobre = {
  mese: "2026-10", entrate: 95000, uscite: 60000, differenza: 35000, movimenti: 3,
  per_categoria: [{ categoria: "Casa e bollette", uscite: 42000, colore: "#2a78d6" }, { categoria: "Altro", uscite: 18000, colore: "#a8a49c" }],
  per_settimana: [], cumulato: cumulato(31, (g) => (g >= 10 ? 60000 : 42000)),
};
const settembre = {
  mese: "2026-09", entrate: 95000, uscite: 50000, differenza: 45000, movimenti: 2,
  per_categoria: [{ categoria: "Casa e bollette", uscite: 42000, colore: "#2a78d6" }],
  per_settimana: [], cumulato: cumulato(30, (g) => (g >= 20 ? 50000 : 42000)),
};
const agosto = { ...settembre, mese: "2026-08", movimenti: 0, uscite: 0, entrate: 0, per_categoria: [], cumulato: cumulato(31, () => 0) };
const movimenti = [
  { impronta: "a", conto: "uc", data: "2026-10-01", descrizione: "BONIFICO AFFITTO", nota: "", importo: -42000, categoria: "Casa e bollette", categoria_manuale: 0 },
  { impronta: "b", conto: "uc", data: "2026-10-10", descrizione: "STIPENDIO", nota: "", importo: 95000, categoria: "Entrate", categoria_manuale: 0 },
  { impronta: "c", conto: "uc", data: "2026-10-12", descrizione: "Amazon", nota: "Cavo USB-C", importo: -18000, categoria: "Acquisti online", categoria_manuale: 0 },
];

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    let dati: unknown = [];
    if (url.startsWith("/api/conti")) dati = conti;
    else if (url.startsWith("/api/riepilogo")) dati = url.includes("2026-10") ? ottobre : url.includes("2026-09") ? settembre : agosto;
    else if (url.startsWith("/api/movimenti")) dati = url.includes("2026-10") ? movimenti : [];
    return Promise.resolve(new Response(JSON.stringify(dati)));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("confronta con il mese prima allo stesso giorno", async () => {
  render(<Mesi meseIniziale="2026-10" oggi="2026-10-15" />);
  expect(await screen.findByText(/Più del mese prima: \+180,00 €/)).toBeInTheDocument(); // 600 € contro 420 € al 15
  expect(screen.getByText("nuova")).toBeInTheDocument(); // "Altro" non c'era a settembre
  expect(screen.getByText("Cavo USB-C")).toBeInTheDocument(); // acquisti online
});

test("cambio mese e limite all'indietro", async () => {
  render(<Mesi meseIniziale="2026-10" oggi="2026-10-15" />);
  await screen.findByText(/Più del mese prima/);
  expect(screen.getByRole("button", { name: /Novembre/ })).toBeDisabled();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: /Settembre/ })));
  expect(await screen.findByRole("heading", { name: "Settembre 2026" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Agosto/ })).toBeDisabled(); // agosto senza movimenti
});

test("se i dati non arrivano lo dice, invece di mostrare zeri", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  render(<Mesi meseIniziale="2026-10" oggi="2026-10-15" />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Non riesco a leggere i dati");
});
