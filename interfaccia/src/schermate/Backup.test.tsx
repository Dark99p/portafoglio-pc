import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Backup } from "./Backup";

let sviluppo = false;
let chiamate: { url: string; metodo: string; corpo?: unknown }[] = [];
const elenco = [
  { nome: "Portafoglio 2026-10-26 2130.backup", creato: "2026-10-26 2130", dimensione: 2_500_000 },
  { nome: "Portafoglio 2026-10-19 0300.backup", creato: "2026-10-19 0300", dimensione: 2_400_000 },
];

beforeEach(() => {
  sviluppo = false;
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    chiamate.push({ url, metodo, corpo: opzioni?.body ? JSON.parse(opzioni.body as string) : undefined });
    if (url === "/api/backup" && metodo === "GET") return Promise.resolve(new Response(JSON.stringify({ cartella: "D:\\Backup Portafoglio", backup: elenco, sviluppo })));
    if (url === "/api/backup") return Promise.resolve(new Response(JSON.stringify({ nome: "Portafoglio 2026-10-26 2200.backup" })));
    if (url === "/api/backup/ripristina") return Promise.resolve(new Response(JSON.stringify({ stato: "ripristinato", prima: "C:\\x\\prima del ripristino", chiavi: "attuali" })));
    return Promise.resolve(new Response("{}"));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("mostra l'ultimo backup e la cartella, e ne fa uno adesso", async () => {
  const avvisa = vi.fn();
  render(<Backup avvisa={avvisa} dopoRipristino={() => {}} />);
  expect(await screen.findByText("Ultimo backup: 26/10/2026 alle 21:30")).toBeInTheDocument();
  expect(screen.getByText(/D:\\Backup Portafoglio/)).toBeInTheDocument();
  const fai = screen.getByRole("button", { name: "Fai un backup adesso" });
  await act(async () => fireEvent.click(fai));
  expect(chiamate.some((c) => c.metodo === "POST" && c.url === "/api/backup")).toBe(true);
  expect(avvisa).toHaveBeenCalledWith("Backup fatto: Portafoglio 2026-10-26 2200.backup.");
});

test("il ripristino chiede conferma e poi blocca l'app", async () => {
  const avvisa = vi.fn();
  const dopo = vi.fn();
  render(<Backup avvisa={avvisa} dopoRipristino={dopo} />);
  const ripristina = await screen.findByRole("button", { name: "Ripristina il backup del 19/10/2026 alle 03:00" });
  fireEvent.click(ripristina);
  expect(chiamate.some((c) => c.url === "/api/backup/ripristina")).toBe(false); // solo dopo la conferma
  const conferma = screen.getByRole("button", { name: "Sì, ripristina" });
  await act(async () => fireEvent.click(conferma));
  expect(chiamate.find((c) => c.url === "/api/backup/ripristina")?.corpo).toEqual({ nome: "Portafoglio 2026-10-19 0300.backup" });
  expect(dopo).toHaveBeenCalled();
  expect(avvisa).toHaveBeenCalledWith("Backup del 19/10/2026 alle 03:00 ripristinato. La password resta quella di oggi.");
});

test("con il database di prova lo dice e non offre i pulsanti", async () => {
  sviluppo = true;
  render(<Backup avvisa={() => {}} dopoRipristino={() => {}} />);
  expect(await screen.findByText(/si fa sull'app vera/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Fai un backup adesso" })).toBeNull();
});
