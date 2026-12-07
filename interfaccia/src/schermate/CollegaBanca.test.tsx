import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { CollegaBanca } from "./CollegaBanca";

const clic = async (elemento: HTMLElement) => act(async () => { fireEvent.click(elemento); });
const RITORNO = "https://localhost:8443/enablebanking/callback?state=abc&code=xyz";
let chiamate: { url: string; metodo: string; corpo?: unknown }[] = [];
let collegamenti: unknown[] = [];
let pronta = true;
let erroreCompleta = false;
let sandbox = true;

beforeEach(() => {
  chiamate = [];
  collegamenti = [];
  pronta = true;
  erroreCompleta = false;
  sandbox = true;
  vi.stubGlobal("open", vi.fn());
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    chiamate.push({ url, metodo, corpo: opzioni?.body ? JSON.parse(opzioni.body as string) : undefined });
    const rispondi = (dati: unknown, stato = 200) => Promise.resolve(new Response(stato === 204 ? null : JSON.stringify(dati), { status: stato }));
    if (url === "/api/banca/stato") return rispondi({ pronta, sandbox, collegamenti });
    if (url.startsWith("/api/banca/banche")) return rispondi(["Mock ASPSP"]);
    if (url === "/api/banca/collega") return rispondi({ url: "https://tilisy.enablebanking.com/welcome?x=1" });
    if (url === "/api/banca/completa") {
      if (erroreCompleta) return rispondi({ detail: "Questo indirizzo non corrisponde a un collegamento aperto ora." }, 400);
      collegamenti = [{ id: "sess-1", banca: "Mock ASPSP", paese: "FI", valido_fino: "2027-04-23", conti: ["mock-aspsp-1234"] }];
      return rispondi({ conti: ["mock-aspsp-1234"], nuovi: 7, doppioni: 0, storico: { "mock-aspsp-1234": "2026-01-02" } });
    }
    if (url === "/api/banca/aggiorna") return rispondi({ conti: 1, nuovi: 2, doppioni: 5 });
    if (url.startsWith("/api/banca/collegamenti/")) {
      collegamenti = [];
      return rispondi(null, 204);
    }
    return rispondi({});
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("collega una banca di prova: apri, incolla l'indirizzo, conferma", async () => {
  const dopo = vi.fn();
  const avvisa = vi.fn();
  render(<CollegaBanca dopo={dopo} avvisa={avvisa} />);
  await clic(await screen.findByRole("button", { name: "Cerca le banche" }));
  expect(chiamate.some((c) => c.url === "/api/banca/banche?paese=FI")).toBe(true);
  await clic(await screen.findByRole("button", { name: "Apri la banca" }));
  expect(chiamate.find((c) => c.url === "/api/banca/collega")?.corpo).toEqual({ banca: "Mock ASPSP", paese: "FI" });
  expect(window.open).toHaveBeenCalledWith("https://tilisy.enablebanking.com/welcome?x=1", "_blank", "noopener,noreferrer");
  // se il browser blocca la nuova scheda, resta un link da cliccare
  const link = screen.getByRole("link", { name: "Apri la pagina di Mock ASPSP" });
  expect(link).toHaveAttribute("href", "https://tilisy.enablebanking.com/welcome?x=1");
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
  fireEvent.change(screen.getByRole("textbox", { name: /Indirizzo della pagina dopo l'autorizzazione/ }), { target: { value: RITORNO } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Conferma il collegamento" })));
  expect(chiamate.find((c) => c.url === "/api/banca/completa")?.corpo).toEqual({ indirizzo: RITORNO });
  expect(avvisa).toHaveBeenCalledWith("Mock ASPSP collegata: 1 conto, 7 movimenti nuovi (dati dal 02/01/2026).");
  expect(dopo).toHaveBeenCalled();
  expect(await screen.findByText(/Consenso valido fino al 23\/04\/2027/)).toBeInTheDocument();
});

test("aggiorna e scollega", async () => {
  collegamenti = [{ id: "sess-1", banca: "Mock ASPSP", paese: "FI", valido_fino: "2027-04-23", conti: ["mock-aspsp-1234"] }];
  const avvisa = vi.fn();
  render(<CollegaBanca dopo={() => {}} avvisa={avvisa} />);
  await clic(await screen.findByRole("button", { name: "Aggiorna adesso" }));
  expect(avvisa).toHaveBeenCalledWith("Aggiornato: 2 movimenti nuovi.");
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Scollega Mock ASPSP" })));
  expect(chiamate.some((c) => c.metodo === "DELETE" && c.url === "/api/banca/collegamenti/sess-1")).toBe(true);
  expect(avvisa).toHaveBeenLastCalledWith("Mock ASPSP scollegata. I movimenti già scaricati restano.");
});

test("mostra l'errore del motore", async () => {
  erroreCompleta = true;
  const avvisa = vi.fn();
  render(<CollegaBanca dopo={() => {}} avvisa={avvisa} />);
  await clic(await screen.findByRole("button", { name: "Cerca le banche" }));
  await clic(await screen.findByRole("button", { name: "Apri la banca" }));
  fireEvent.change(screen.getByRole("textbox", { name: /Indirizzo della pagina/ }), { target: { value: RITORNO } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Conferma il collegamento" })));
  expect(avvisa).toHaveBeenCalledWith("Questo indirizzo non corrisponde a un collegamento aperto ora.");
  // il messaggio si vede anche dentro il riquadro, non solo in cima alla pagina
  expect(screen.getByRole("status", { name: "Esito del collegamento" })).toHaveTextContent("non corrisponde");
});

test("senza la chiave spiega dove metterla", async () => {
  pronta = false;
  render(<CollegaBanca dopo={() => {}} avvisa={() => {}} />);
  expect(await screen.findByText(/chiavi-enable-banking/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Cerca le banche" })).toBeNull();
});

test("ricollega la stessa banca (consenso nuovo, stessi conti)", async () => {
  collegamenti = [{ id: "sess-1", banca: "Mock ASPSP", paese: "FI", valido_fino: "2027-04-23", conti: ["mock-aspsp-1234"] }];
  render(<CollegaBanca dopo={() => {}} avvisa={() => {}} />);
  await clic(await screen.findByRole("button", { name: "Ricollega Mock ASPSP" }));
  expect(chiamate.find((c) => c.url === "/api/banca/collega")?.corpo).toEqual({ banca: "Mock ASPSP", paese: "FI" });
  expect(screen.getByRole("link", { name: "Apri la pagina di Mock ASPSP" })).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: /Indirizzo della pagina/ })).toBeInTheDocument();
});

test("con le banche vere il paese di partenza è l'Italia e non ci sono le banche di prova", async () => {
  sandbox = false;
  render(<CollegaBanca dopo={vi.fn()} avvisa={vi.fn()} />);
  const paese = await screen.findByRole("combobox", { name: "Paese" });
  expect(paese).toHaveValue("IT");
  expect(screen.queryByRole("option", { name: /banche di prova/ })).toBeNull();
  await clic(screen.getByRole("button", { name: "Cerca le banche" }));
  expect(chiamate.some((c) => c.url === "/api/banca/banche?paese=IT")).toBe(true);
});
