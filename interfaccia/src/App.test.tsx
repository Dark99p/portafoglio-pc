import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App";

function rispondi(url: string) {
  if (url.startsWith("/api/salute")) return { stato: "ok", versione: "0.1.0" };
  if (url.startsWith("/api/sicurezza")) return { esiste: true, con_password: false, sbloccata: true, sviluppo: true };
  if (url.startsWith("/api/conti")) return [];
  if (url.startsWith("/api/saldi")) return [];
  if (url.startsWith("/api/movimenti")) return [];
  if (url.startsWith("/api/categorie")) return [];
  if (url.startsWith("/api/regole")) return [];
  return { mese: "2026-10", entrate: 0, uscite: 0, differenza: 0, movimenti: 0, per_categoria: [], per_settimana: [], cumulato: [] };
}

beforeEach(() => {
  window.location.hash = "";
  localStorage.clear();
  vi.stubGlobal("fetch", vi.fn((url: string) => Promise.resolve(new Response(JSON.stringify(rispondi(url))))));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("la barra laterale cambia schermata", async () => {
  render(<App />);
  expect(screen.getByRole("link", { name: "Panoramica" })).toHaveAttribute("aria-current", "page");
  await act(async () => {
    fireEvent.click(screen.getByRole("link", { name: "Categorie e regole" }));
    window.location.hash = "#/categorie";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(screen.getByRole("link", { name: "Categorie e regole" })).toHaveAttribute("aria-current", "page");
});

test("il tema scuro si ricorda", async () => {
  window.location.hash = "#/impostazioni";
  render(<App />);
  const interruttore = screen.getByRole("switch", { name: "Tema scuro" });
  await act(async () => fireEvent.click(interruttore));
  expect(localStorage.getItem("portafoglio-tema")).toBe("dark");
  expect(document.querySelector(".app")).toHaveClass("dark");
});

test("dice se il motore non è raggiungibile", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  render(<App />);
  expect(await screen.findByText(/Motore non raggiungibile/)).toBeInTheDocument();
});

test("se l'app è bloccata mostra lo sblocco al posto delle schermate", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    const dati = url.startsWith("/api/sicurezza") ? { esiste: true, con_password: true, sbloccata: false, sviluppo: false } : rispondi(url);
    return Promise.resolve(new Response(JSON.stringify(dati)));
  }));
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Portafoglio è bloccato" })).toBeInTheDocument();
  expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
});
