import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Categorie } from "./Categorie";

const categorie = [
  { nome: "Altro", colore: "#a8a49c", predefinita: true },
  { nome: "Spesa alimentare", colore: "#eb6834", predefinita: true },
  { nome: "Abbigliamento", colore: "#db2777", predefinita: false },
];
const regole = [{ id: 1, testo: "Esselunga", categoria: "Spesa alimentare", origine: "predefinita" }];
const movimenti = [
  { impronta: "t", conto: "uc", data: "2026-10-21", descrizione: "POS 4821 TABACCHI 23", nota: "", importo: -500, categoria: null, categoria_manuale: 0 },
  { impronta: "e", conto: "uc", data: "2026-10-17", descrizione: "ESSELUNGA", nota: "", importo: -4076, categoria: "Spesa alimentare", categoria_manuale: 0 },
];
let chiamate: { url: string; metodo: string; corpo?: string }[] = [];

beforeEach(() => {
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    chiamate.push({ url, metodo, corpo: opzioni?.body as string | undefined });
    let dati: unknown = [];
    if (metodo === "DELETE") return Promise.resolve(new Response(null, { status: 204 }));
    if (url.startsWith("/api/categorie") && metodo === "POST") dati = { nome: "Svago", spostati: 3 };
    else if (url.startsWith("/api/categorie")) dati = categorie;
    else if (url.startsWith("/api/regole") && metodo === "POST") dati = { id: 9, applicata_a: 2 };
    else if (url.startsWith("/api/regole")) dati = regole;
    else if (url.startsWith("/api/movimenti/")) dati = { aggiornati: 1, regola: "TABACCHI" };
    else if (url.startsWith("/api/movimenti")) dati = url.includes("Da+controllare") || url.includes("Da%20controllare") ? movimenti.slice(0, 1) : movimenti;
    return Promise.resolve(new Response(JSON.stringify(dati)));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("i colori già usati non si possono scegliere per una nuova categoria", async () => {
  render(<Categorie />);
  await screen.findByText("POS 4821 TABACCHI 23");
  const gruppo = screen.getByRole("group", { name: "Colore della nuova categoria" });
  expect(within(gruppo).getByRole("button", { name: /Arancio \(già usato da Spesa alimentare\)/ })).toHaveAttribute("aria-disabled", "true");
  fireEvent.change(screen.getByLabelText("Nome"), { target: { value: "Svago" } });
  fireEvent.change(screen.getByLabelText(/Parole che la riconoscono/), { target: { value: "Cinema, Teatro" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Crea categoria" })));
  const post = chiamate.find((c) => c.metodo === "POST" && c.url === "/api/categorie")!;
  expect(JSON.parse(post.corpo!)).toMatchObject({ nome: "Svago", parole: ["Cinema", "Teatro"] });
  expect(await screen.findByRole("status")).toHaveTextContent('Categoria "Svago" creata');
});

test("da controllare e regole", async () => {
  render(<Categorie />);
  const riga = (await screen.findByText("POS 4821 TABACCHI 23")).closest("div")!.parentElement!;
  await act(async () => fireEvent.change(within(riga).getByRole("combobox"), { target: { value: "Altro" } }));
  expect(chiamate.some((c) => c.metodo === "PATCH" && c.url === "/api/movimenti/t")).toBe(true);
  fireEvent.change(screen.getByLabelText("Se la descrizione contiene"), { target: { value: "Cinema" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Aggiungi regola" })));
  expect(chiamate.some((c) => c.metodo === "POST" && c.url === "/api/regole")).toBe(true);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Elimina la regola Esselunga" })));
  expect(chiamate.some((c) => c.metodo === "DELETE" && c.url === "/api/regole/1")).toBe(true);
  expect(screen.queryByRole("button", { name: "Elimina la categoria Altro" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Elimina la categoria Abbigliamento" })).toBeInTheDocument();
});
