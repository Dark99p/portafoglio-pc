import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Aggiornamento } from "./Aggiornamento";

let pianificato = false;
let giorno = 0;
let ora = "03:00";
let chiamate: { url: string; metodo: string; corpo?: unknown }[] = [];

const stato = () => ({
  ultimi: [{ inizio: "2026-10-26T03:00:00", fine: "2026-10-26T03:00:20", esito: "ok", nuovi: 12, messaggio: "aggiornamento notturno" },
    { inizio: "2026-10-19T03:00:00", fine: "2026-10-19T03:00:10", esito: "errore", nuovi: 0, messaggio: "Enable Banking ha risposto con un errore (401)." }],
  prossimo: giorno === 0 ? "2026-11-02T03:00:00" : "2026-10-28T20:30:00",
  pianificato, giorno, ora, cartella_report: "C:\\Users\\utente\\Documents\\Portafoglio\\Report",
});

beforeEach(() => {
  pianificato = false;
  giorno = 0;
  ora = "03:00";
  chiamate = [];
  vi.stubGlobal("fetch", vi.fn((url: string, opzioni?: RequestInit) => {
    const metodo = opzioni?.method ?? "GET";
    const corpo = opzioni?.body ? JSON.parse(opzioni.body as string) : undefined;
    chiamate.push({ url, metodo, corpo });
    if (url === "/api/aggiornamenti/ora") return Promise.resolve(new Response(JSON.stringify({ nuovi: 4, report: ["2026-10-26"] })));
    if (url === "/api/aggiornamenti/pianifica") {
      pianificato = true;
      giorno = corpo.giorno;
      ora = corpo.ora;
    }
    return Promise.resolve(new Response(JSON.stringify(stato())));
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("non ancora attivo: si attiva dall'app scegliendo giorno e ora", async () => {
  const avvisa = vi.fn();
  render(<Aggiornamento avvisa={avvisa} />);
  expect(await screen.findByText(/Non ancora attivo/)).toBeInTheDocument();
  expect(screen.queryByText(/pianifica\.ps1/)).toBeNull(); // niente più comandi da copiare
  fireEvent.change(screen.getByRole("combobox", { name: "Giorno" }), { target: { value: "2" } });
  fireEvent.change(screen.getByRole("combobox", { name: "Ora" }), { target: { value: "20:30" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Attiva" })));
  expect(chiamate.find((c) => c.url === "/api/aggiornamenti/pianifica")?.corpo).toEqual({ giorno: 2, ora: "20:30" });
  expect(avvisa).toHaveBeenCalledWith("Aggiornamento automatico: ogni mercoledì alle 20:30.");
  expect(await screen.findByText("Attivo: ogni mercoledì alle 20:30")).toBeInTheDocument();
  expect(screen.getByText("Prossimo: mercoledì 28 ottobre alle 20:30")).toBeInTheDocument();
});

test("già attivo: mostra giorno e ora, cronologia e aggiorna adesso", async () => {
  pianificato = true;
  const avvisa = vi.fn();
  render(<Aggiornamento avvisa={avvisa} />);
  expect(await screen.findByText("Attivo: ogni lunedì alle 03:00")).toBeInTheDocument();
  expect(screen.getByRole("combobox", { name: "Giorno" })).toHaveValue("0");
  expect(screen.getByRole("combobox", { name: "Ora" })).toHaveValue("03:00");
  expect(screen.getByRole("button", { name: "Salva" })).toBeDisabled(); // niente da salvare finché non cambi qualcosa
  expect(screen.getByText("Prossimo: lunedì 2 novembre alle 03:00")).toBeInTheDocument();
  expect(screen.getByText("26/10/2026 03:00 · 12 movimenti nuovi")).toBeInTheDocument();
  expect(screen.getByText(/Non riuscito: Enable Banking ha risposto con un errore \(401\)/)).toBeInTheDocument();
  const pulsante = screen.getByRole("button", { name: "Aggiorna adesso" });
  await act(async () => fireEvent.click(pulsante));
  expect(avvisa).toHaveBeenCalledWith("Aggiornato: 4 movimenti nuovi, 1 report creato.");
});
