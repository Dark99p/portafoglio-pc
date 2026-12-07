import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { EmailOrdini } from "./EmailOrdini";

type Casella = { id: number; indirizzo: string; server: string; porta: number; ultima_lettura: string | null; esito: string; ordini: number };
let caselle: Casella[] = [];
let chiamate: { url: string; metodo: string; corpo?: unknown }[] = [];
const casella = (id: number, indirizzo: string, esito = "ok", ultima: string | null = "2026-10-26"): Casella =>
  ({ id, indirizzo, server: "imap.esempio", porta: 993, ultima_lettura: ultima, esito, ordini: 2 });

beforeEach(() => {
  caselle = [casella(1, "prova@esempio.example"), casella(2, "mai-letta@esempio.example", "", null)];
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    chiamate.push({ url, metodo, corpo: opzioni?.body ? JSON.parse(opzioni.body as string) : undefined });
    const rispondi = (dati: unknown, stato = 200) => Promise.resolve(new Response(stato === 204 ? null : JSON.stringify(dati), { status: stato }));
    if (url === "/api/email" && metodo === "GET") return rispondi(caselle);
    if (url === "/api/email" && metodo === "POST") {
      const corpo = JSON.parse(opzioni!.body as string);
      if (corpo.password !== "app-password-finta") return rispondi({ detail: "Accesso non riuscito: controlla l'indirizzo e la password per le app." }, 400);
      caselle = [...caselle, casella(3, corpo.indirizzo, "", null)];
      return rispondi({ id: 3 }, 201);
    }
    if (url.startsWith("/api/email/") && metodo === "DELETE") {
      caselle = caselle.filter((c) => `/api/email/${c.id}` !== url);
      return rispondi(null, 204);
    }
    if (url === "/api/email/leggi") return rispondi({ caselle: 2, ordini: 3, abbinati: 2, errori: [] });
    return rispondi({});
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("elenco con pallini, leggi adesso e togli", async () => {
  const avvisa = vi.fn();
  render(<EmailOrdini avvisa={avvisa} />);
  expect(await screen.findByText("2 caselle")).toBeInTheDocument();
  expect(screen.getByTitle("prova@esempio.example · letta il 26/10/2026")).toBeInTheDocument();
  expect(screen.getByTitle("mai-letta@esempio.example · non ancora letta")).toBeInTheDocument();
  const leggi = screen.getByRole("button", { name: "Leggi adesso" });
  await act(async () => fireEvent.click(leggi));
  expect(avvisa).toHaveBeenCalledWith("Email lette: 3 ordini nuovi, 2 abbinati ai movimenti.");
  const togli = screen.getByRole("button", { name: "Togli prova@esempio.example" });
  await act(async () => fireEvent.click(togli));
  expect(chiamate.some((c) => c.metodo === "DELETE" && c.url === "/api/email/1")).toBe(true);
  expect(await screen.findByText("1 casella")).toBeInTheDocument();
});

test("aggiunge una casella con la password per le app; errore mostrato", async () => {
  const avvisa = vi.fn();
  render(<EmailOrdini avvisa={avvisa} />);
  await screen.findByText("2 caselle");
  fireEvent.change(screen.getByRole("textbox", { name: "Indirizzo email" }), { target: { value: "nuova@gmail.com" } });
  fireEvent.change(screen.getByLabelText("Password per le app"), { target: { value: "sbagliata" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Aggiungi la casella" })));
  expect(avvisa).toHaveBeenLastCalledWith("Accesso non riuscito: controlla l'indirizzo e la password per le app.");
  fireEvent.change(screen.getByLabelText("Password per le app"), { target: { value: "app-password-finta" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Aggiungi la casella" })));
  expect(chiamate.filter((c) => c.metodo === "POST" && c.url === "/api/email").at(-1)?.corpo).toEqual({ indirizzo: "nuova@gmail.com", password: "app-password-finta" });
  expect(avvisa).toHaveBeenLastCalledWith("Casella nuova@gmail.com aggiunta: l'app ha potuto entrare.");
  expect((screen.getByLabelText("Password per le app") as HTMLInputElement).value).toBe("");
});

test("oltre 4 caselle compare Mostra tutte", async () => {
  caselle = [1, 2, 3, 4, 5, 6].map((i) => casella(i, `c${i}@esempio.example`));
  render(<EmailOrdini avvisa={() => {}} />);
  expect(await screen.findByText("6 caselle")).toBeInTheDocument();
  expect(screen.queryByText("c5@esempio.example")).toBeNull();
  const mostra = screen.getByRole("button", { name: "Mostra tutte (6)" });
  await act(async () => fireEvent.click(mostra));
  expect(screen.getByText("c6@esempio.example")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Mostra meno" })).toBeInTheDocument();
});
