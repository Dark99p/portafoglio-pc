import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { settimaneDelMese } from "../formato";
import { ContiMovimenti } from "./ContiMovimenti";

const conti = [
  { id: "uc", banca: "UniCredit", nome: "UniCredit", tipo: "Conto corrente", colore: "#0d9488", saldo: 164301 },
  { id: "rv", banca: "Revolut", nome: "Revolut", tipo: "Conto personale", colore: "#7c3aed", saldo: 38485 },
];
const categorie = [
  { nome: "Altro", colore: "#a8a49c", predefinita: true },
  { nome: "Casa e bollette", colore: "#2a78d6", predefinita: true },
];
const movimenti = [
  { impronta: "t", conto: "uc", data: "2026-10-21", descrizione: "POS 4821 TABACCHI 23", nota: "", importo: -500, categoria: null, categoria_manuale: 0 },
  { impronta: "s", conto: "uc", data: "2026-10-10", descrizione: "STIPENDIO", nota: "", importo: 95000, categoria: "Entrate", categoria_manuale: 0 },
];
let chiamate: { url: string; metodo: string; corpo?: string }[] = [];

beforeEach(() => {
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    chiamate.push({ url, metodo: opzioni?.method ?? "GET", corpo: opzioni?.body as string | undefined });
    let dati: unknown = [];
    if (url.startsWith("/api/conti")) dati = conti;
    else if (url.startsWith("/api/categorie")) dati = categorie;
    else if (url.startsWith("/api/anni")) dati = [2026, 2025];
    else if (url.startsWith("/api/movimenti/")) dati = { aggiornati: 2, regola: "TABACCHI" };
    else if (url.startsWith("/api/movimenti")) dati = movimenti;
    return Promise.resolve(new Response(JSON.stringify(dati)));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("settimane del mese come nel calendario", () => {
  expect(settimaneDelMese("2026-10").map((s) => `${s.inizio}/${s.fine}`)).toEqual([
    "2026-10-01/2026-10-04", "2026-10-05/2026-10-11", "2026-10-12/2026-10-18", "2026-10-19/2026-10-25", "2026-10-26/2026-10-31",
  ]);
});

test("cambiare la categoria crea la regola", async () => {
  render(<ContiMovimenti meseIniziale="2026-10" />);
  const riga = (await screen.findByText("POS 4821 TABACCHI 23")).closest("tr")!;
  await act(async () => fireEvent.change(within(riga).getByRole("combobox"), { target: { value: "Altro" } }));
  const patch = chiamate.find((c) => c.metodo === "PATCH")!;
  expect(patch.url).toBe("/api/movimenti/t");
  expect(JSON.parse(patch.corpo!)).toEqual({ categoria: "Altro", crea_regola: true });
  expect(await screen.findByRole("status")).toHaveTextContent('Regola creata: contiene "TABACCHI" → Altro');
});

test("filtri: settimana, entrate, conto", async () => {
  render(<ContiMovimenti meseIniziale="2026-10" />);
  await screen.findByText("STIPENDIO");
  await act(async () => fireEvent.change(screen.getByLabelText("Settimana del mese"), { target: { value: "2026-10-12" } }));
  expect(chiamate.some((c) => c.url.includes("settimana=2026-10-12"))).toBe(true);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Entrate" })));
  expect(screen.queryByText("POS 4821 TABACCHI 23")).not.toBeInTheDocument();
  expect(screen.getByText("STIPENDIO")).toBeInTheDocument();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: /Revolut · conto personale/ })));
  expect(chiamate.some((c) => c.url.includes("conto=rv"))).toBe(true);
});


test("tutti i mesi di un anno, e l'anno da un menu", async () => {
  render(<ContiMovimenti meseIniziale="2026-10" />);
  const anno = await screen.findByRole("combobox", { name: "Anno" });
  const mese = screen.getByRole("combobox", { name: "Mese" });
  await screen.findByRole("option", { name: "2025" });
  expect(anno).toHaveValue("2026");
  const opzioni = within(mese).getAllByRole("option").map((o) => o.textContent);
  expect(opzioni[0]).toBe("Tutti i mesi");
  expect(opzioni).toContain("Gennaio 2026");
  expect(opzioni).not.toContain("Novembre 2026");  // i mesi che devono ancora venire non ci sono
  expect(opzioni).toContain("Ultimi 3 mesi");

  await act(async () => fireEvent.change(mese, { target: { value: "tutti" } }));
  const ultima = chiamate.filter((c) => c.url.startsWith("/api/movimenti?")).at(-1)!.url;
  expect(ultima).toContain("anno=2026");
  expect(ultima).not.toContain("mese=");
  expect(screen.getByRole("combobox", { name: "Settimana del mese" })).toBeDisabled();

  await act(async () => fireEvent.change(anno, { target: { value: "2025" } }));
  expect(mese).toHaveValue("tutti");
  const del2025 = within(mese).getAllByRole("option").map((o) => o.textContent);
  expect(del2025).toContain("Dicembre 2025");
  expect(del2025).not.toContain("Ultimi 3 mesi");
  expect(chiamate.filter((c) => c.url.startsWith("/api/movimenti?")).at(-1)!.url).toContain("anno=2025");
});
