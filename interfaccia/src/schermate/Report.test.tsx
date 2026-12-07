import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Report } from "./Report";

const report = (lunedi: string, inizio: string, fine: string, speso: number) => ({
  lunedi, inizio, fine, generato_il: `${lunedi}T03:00`, speso, speso_prima: 17630, differenza: speso - 17630,
  per_conto: [{ id: "rv", nome: "Revolut", colore: "#7c3aed", speso: 10295 }, { id: "bb", nome: "Buddy Bank", colore: "#0d9488", speso: 9899 }],
  per_categoria: speso ? [{ categoria: "Acquisti online", speso: 6889, colore: "#1baf7a" }, { categoria: "Ristoranti e bar", speso: 5270, colore: "#eda100" }] : [],
  piu_alte: speso ? [{ data: "2026-10-14", descrizione: "Zalando · Felpa", importo: 5999, categoria: "Acquisti online", conto: "Revolut" },
    { data: "2026-10-15", descrizione: "Zalando", importo: 1000, categoria: "Acquisti online", conto: "Revolut", articoli: ["Felpa con cappuccio"] }] : [],
  mese: { nome: "2026-10", giorni: 18, speso: 88664, prima: 74000 },
});
let chieste: string[] = [];

beforeEach(() => {
  chieste = [];
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    chieste.push(url);
    let dati: unknown;
    if (url === "/api/report/elenco") dati = [{ lunedi: "2026-10-19", pdf: true }, { lunedi: "2026-10-05", pdf: false }];
    else if (url === "/api/report?lunedi=2026-10-05") dati = report("2026-10-05", "2026-09-28", "2026-10-04", 0);
    else dati = report("2026-10-19", "2026-10-12", "2026-10-18", 20194);
    return Promise.resolve(new Response(JSON.stringify(dati)));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("mostra il report dell'ultima settimana come nella tavola", async () => {
  render(<Report />);
  expect(await screen.findByRole("heading", { name: "Settimana 12–18 ottobre" })).toBeInTheDocument();
  expect(screen.getByText("201,94 €")).toBeInTheDocument();
  expect(screen.getByText("▲ 25,64 € rispetto alla settimana prima (176,30 €)")).toBeInTheDocument();
  expect(screen.getByText("Buddy Bank")).toBeInTheDocument();
  expect(screen.getByText("Zalando · Felpa")).toBeInTheDocument();
  expect(screen.getByText("Felpa con cappuccio · Revolut")).toBeInTheDocument(); // cosa hai comprato, dalle email
  expect(screen.getByText("886,64 € spesi in 18 giorni. A settembre, allo stesso giorno, eri a 740,00 €.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Apri il PDF" })).toHaveAttribute("href", "/api/report/pdf?lunedi=2026-10-19");
});

test("si sceglie un'altra settimana; settimana a cavallo di due mesi e senza spese", async () => {
  render(<Report />);
  const scelta = await screen.findByRole("combobox", { name: "Settimana" });
  await act(async () => fireEvent.change(scelta, { target: { value: "2026-10-05" } }));
  expect(chieste).toContain("/api/report?lunedi=2026-10-05");
  expect(await screen.findByRole("heading", { name: "Settimana 28 settembre – 4 ottobre" })).toBeInTheDocument();
  expect(screen.getByText("Nessuna spesa in questa settimana.")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Apri il PDF" })).toBeNull();
});
