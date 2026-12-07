import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Telefono } from "./Telefono";

let abbinato = false;
let chiamate: { url: string; metodo: string; corpo?: unknown }[] = [];
const risposta = (dati: unknown, stato = 200) => Promise.resolve(new Response(stato === 204 ? null : JSON.stringify(dati), { status: stato }));

beforeEach(() => {
  abbinato = false;
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    chiamate.push({ url, metodo, corpo: opzioni?.body ? JSON.parse(opzioni.body as string) : undefined });
    if (url === "/api/telefono" && metodo === "GET")
      return risposta({ abbinato, cartella: "C:\\Users\\utente\\Documents\\Portafoglio\\Telefono", ultima_copia: abbinato ? "2026-11-02T10:42:00" : null,
        esito: abbinato ? { applicate: 2, saltate: [{ id: "x", motivo: "Categoria inesistente." }], richieste: [], errore: "" } : null });
    if (url === "/api/telefono/abbina") {
      abbinato = true;
      return risposta({ codice: "PF1-ABCD-EFGH", qr: "<svg xmlns='http://www.w3.org/2000/svg'></svg>" });
    }
    if (url === "/api/telefono/sincronizza") return risposta({ applicate: 1, saltate: [], richieste: [], errore: "" });
    if (url === "/api/telefono" && metodo === "DELETE") {
      abbinato = false;
      return risposta(null, 204);
    }
    if (url === "/api/telefono/cartella") return risposta({ cartella: "D:\\Syncthing\\Portafoglio-telefono" });
    if (url === "/api/telefono/syncthing" && metodo === "GET")
      return risposta({ disponibile: true, errore: "", dispositivi: [{ id: "TELEFON-BBBB", nome: "Telefono SM-S928B" }, { id: "TABLETT-CCCC", nome: "Tablet" }], condivisa_con: null });
    if (url === "/api/telefono/syncthing")
      return risposta({ disponibile: true, errore: "", dispositivi: [{ id: "TELEFON-BBBB", nome: "Telefono SM-S928B" }, { id: "TABLETT-CCCC", nome: "Tablet" }], condivisa_con: ["TELEFON-BBBB"] });
    return risposta({});
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("senza telefono: abbinando compaiono il QR e il codice da scrivere a mano", async () => {
  render(<Telefono avvisa={() => {}} />);
  const abbina = await screen.findByRole("button", { name: "Abbina un telefono" });
  await act(async () => fireEvent.click(abbina));
  expect(screen.getByRole("img", { name: "QR per abbinare il telefono" })).toBeInTheDocument();
  expect(screen.getByText("PF1-ABCD-EFGH")).toBeInTheDocument();
  expect(await screen.findByText(/Ultima copia per il telefono: 02\/11\/2026 alle 10:42/)).toBeInTheDocument();
});

test("con il telefono abbinato: esito delle modifiche, sincronizza adesso, scollega con conferma", async () => {
  abbinato = true;
  const avvisa = vi.fn();
  render(<Telefono avvisa={avvisa} />);
  expect(await screen.findByText("Dal telefono: 2 modifiche applicate, 1 saltata (Categoria inesistente.)")).toBeInTheDocument();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Sincronizza adesso" })));
  expect(avvisa).toHaveBeenCalledWith("Sincronizzato: 1 modifica arrivata dal telefono.");
  fireEvent.click(screen.getByRole("button", { name: "Scollega il telefono" }));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Sì, scollega" })));
  expect(chiamate.some((c) => c.url === "/api/telefono" && c.metodo === "DELETE")).toBe(true);
  expect(await screen.findByRole("button", { name: "Abbina un telefono" })).toBeInTheDocument();
});

test("la cartella si cambia scrivendo il percorso", async () => {
  render(<Telefono avvisa={() => {}} />);
  const campo = await screen.findByLabelText("Cartella condivisa con il telefono");
  fireEvent.change(campo, { target: { value: "D:\\Syncthing\\Portafoglio-telefono" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Cambia cartella" })));
  expect(chiamate.find((c) => c.url === "/api/telefono/cartella")?.corpo).toEqual({ cartella: "D:\\Syncthing\\Portafoglio-telefono" });
});

test("Syncthing: si scelgono i dispositivi e Portafoglio crea e condivide la cartella", async () => {
  const avvisa = vi.fn();
  render(<Telefono avvisa={avvisa} />);
  const telefono = await screen.findByRole("checkbox", { name: "Telefono SM-S928B" });
  fireEvent.click(telefono);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Condividi la cartella con Syncthing" })));
  expect(chiamate.find((c) => c.url === "/api/telefono/syncthing" && c.metodo === "POST")?.corpo).toEqual({ dispositivi: ["TELEFON-BBBB"] });
  expect(avvisa).toHaveBeenCalledWith("Cartella «Portafoglio-telefono» condivisa in Syncthing con: Telefono SM-S928B. Sul telefono accettala in Syncthing-Fork.");
});
