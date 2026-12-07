import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Impostazioni } from "./Impostazioni";

const conti = [
  { id: "uc", banca: "UniCredit", nome: "UniCredit", tipo: "Conto corrente", colore: "#0d9488", saldo: 164301 },
  { id: "rv", banca: "Revolut", nome: "Revolut", tipo: "Conto personale", colore: "#7c3aed", saldo: 38485 },
];
let chiamate: { url: string; metodo: string; corpo?: BodyInit | null }[] = [];

beforeEach(() => {
  localStorage.clear();
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    chiamate.push({ url, metodo, corpo: opzioni?.body });
    let dati: unknown = conti;
    if (url.startsWith("/api/importa")) dati = { letti: 3, nuovi: 3, doppioni: 0, scartate: 0, trasferimenti: 1 };
    else if (metodo === "PATCH") dati = { stato: "ok" };
    return Promise.resolve(new Response(JSON.stringify(dati)));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("rinomina un conto", async () => {
  render(<Impostazioni scuro={false} cambiaTema={() => {}} />);
  const pulsante = await screen.findByRole("button", { name: "Rinomina Revolut · conto personale" });
  await act(async () => fireEvent.click(pulsante));
  fireEvent.change(screen.getByRole("textbox", { name: "Rinomina Revolut · conto personale" }), { target: { value: "Revolut spese" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Salva" })));
  const patch = chiamate.find((c) => c.metodo === "PATCH")!;
  expect(patch.url).toBe("/api/conti/rv");
  expect(JSON.parse(patch.corpo as string)).toEqual({ nome: "Revolut spese" });
});

test("le schede si ricordano e il file si importa davvero", async () => {
  render(<Impostazioni scuro={false} cambiaTema={() => {}} />);
  const scheda = await screen.findByRole("tab", { name: "File ed email" });
  await act(async () => fireEvent.click(scheda));
  expect(localStorage.getItem("portafoglio-imp-scheda")).toBe("dati");
  const file = new File(["Type,Product"], "estratto.csv", { type: "text/csv" });
  await act(async () => fireEvent.change(screen.getByLabelText(/Scegli un file dal PC/), { target: { files: [file] } }));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Importa" })));
  expect(chiamate.some((c) => c.metodo === "POST" && c.url === "/api/importa" && c.corpo instanceof FormData)).toBe(true);
  expect(await screen.findByRole("status")).toHaveTextContent("3 movimenti nuovi");
});

test("interruttore del tema in alto", async () => {
  const cambia = vi.fn();
  render(<Impostazioni scuro={false} cambiaTema={cambia} />);
  fireEvent.click(await screen.findByRole("switch", { name: "Tema scuro" }));
  expect(cambia).toHaveBeenCalled();
});

test("Privacy: cambia password con quella attuale, e blocca adesso", async () => {
  localStorage.setItem("portafoglio-imp-scheda", "priv");
  const aggiorna = vi.fn();
  render(<Impostazioni scuro={false} cambiaTema={() => {}} sicurezza={{ esiste: true, con_password: true, sbloccata: true, sviluppo: false }} aggiornaSicurezza={aggiorna} />);
  fireEvent.change(await screen.findByLabelText("Password attuale"), { target: { value: "Casa#2026xyz" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "Mare-Blu-2026!" } });
  fireEvent.change(screen.getByLabelText("Ripeti la password"), { target: { value: "Mare-Blu-2026!" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Cambia password" })));
  const cambio = chiamate.find((c) => c.url === "/api/sicurezza/cambia")!;
  expect(JSON.parse(cambio.corpo as string)).toEqual({ vecchia: "Casa#2026xyz", nuova: "Mare-Blu-2026!" });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Blocca adesso" })));
  expect(chiamate.some((c) => c.url === "/api/sicurezza/blocca")).toBe(true);
  expect(aggiorna).toHaveBeenCalled();
});

test("un conto si può segnare come risparmio", async () => {
  render(<Impostazioni scuro={false} cambiaTema={() => {}} />);
  const pulsante = await screen.findByRole("button", { name: "Segna Revolut come risparmio" });
  await act(async () => fireEvent.click(pulsante));
  const patch = chiamate.find((c) => c.metodo === "PATCH")!;
  expect(patch.url).toBe("/api/conti/rv");
  expect(JSON.parse(patch.corpo as string)).toEqual({ risparmio: true });
});
