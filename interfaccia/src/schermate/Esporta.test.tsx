import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Esporta } from "./Esporta";

let chiamate: { url: string; metodo: string; corpo?: unknown }[] = [];

beforeEach(() => {
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    const corpo = opzioni?.body ? JSON.parse(opzioni.body as string) : undefined;
    chiamate.push({ url, metodo, corpo });
    if (url === "/api/esporta/mesi") {
      return Promise.resolve(new Response(JSON.stringify([
        { mese: "2026-10", nome: "Ottobre 2026" }, { mese: "2026-09", nome: "Settembre 2026" }, { mese: "2026-08", nome: "Agosto 2026" },
      ])));
    }
    if (url === "/api/esporta") {
      const nome = `Portafoglio 2026-09_2026-10.${corpo.formato}`;
      return Promise.resolve(new Response(JSON.stringify({ nome, cartella: "C:\\Users\\x\\Documents\\Portafoglio\\Esportazioni" })));
    }
    return Promise.resolve(new Response("{}"));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("scelte predefinite come nella tavola, esporta e apri il file", async () => {
  const avvisa = vi.fn();
  render(<Esporta avvisa={avvisa} />);
  expect(await screen.findByRole("button", { name: "Ottobre 2026" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("button", { name: "Settembre 2026" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("button", { name: "Agosto 2026" })).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByRole("button", { name: "Categorie e regole" })).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByRole("radio", { name: /Excel/ })).toBeChecked();
  expect(screen.getByRole("radio", { name: /Google Fogli/ })).toBeDisabled();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Esporta" })));
  expect(chiamate.find((c) => c.url === "/api/esporta")?.corpo).toEqual({
    mesi: ["2026-10", "2026-09"], parti: ["riepilogo", "movimenti", "grafici", "acquisti"], formato: "xlsx",
  });
  expect(avvisa).toHaveBeenCalledWith("File creato: Portafoglio 2026-09_2026-10.xlsx (in Documenti › Portafoglio › Esportazioni).");
  expect(screen.getByRole("link", { name: "Apri Portafoglio 2026-09_2026-10.xlsx" }))
    .toHaveAttribute("href", "/api/esporta/file?nome=Portafoglio%202026-09_2026-10.xlsx");
});

test("CSV: solo movimenti, lo dice; senza mesi non esporta", async () => {
  const avvisa = vi.fn();
  render(<Esporta avvisa={avvisa} />);
  await screen.findByRole("button", { name: "Ottobre 2026" });
  fireEvent.click(screen.getByRole("radio", { name: /CSV/ }));
  expect(screen.getByText(/il CSV contiene solo i movimenti/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ottobre 2026" }));
  fireEvent.click(screen.getByRole("button", { name: "Settembre 2026" }));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Esporta" })));
  expect(avvisa).toHaveBeenCalledWith("Scegli almeno un mese.");
  expect(chiamate.some((c) => c.url === "/api/esporta")).toBe(false);
});
