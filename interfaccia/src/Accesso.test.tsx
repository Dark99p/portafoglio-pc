import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Accesso } from "./Accesso";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function risposte(mappa: Record<string, { stato: number; dati: unknown }>) {
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    const r = mappa[url] ?? { stato: 200, dati: {} };
    return Promise.resolve(new Response(JSON.stringify(r.dati), { status: r.stato }));
  }));
}

test("primo avvio: password mista, poi la chiave di recupero va confermata", async () => {
  risposte({ "/api/sicurezza/crea": { stato: 201, dati: { chiave_recupero: "ABCD-EFGH-JKLM-NPQR-STUV" } } });
  const entra = vi.fn();
  render(<Accesso stato={{ esiste: false, con_password: false, sbloccata: false, sviluppo: false }} entra={entra} />);
  expect(screen.getByRole("heading", { name: "Imposta la password" })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "abcd1234" } });
  fireEvent.change(screen.getByLabelText("Ripeti la password"), { target: { value: "abcd1234" } });
  expect(screen.getByRole("button", { name: "Salva password" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "Casa#2026xyz" } });
  fireEvent.change(screen.getByLabelText("Ripeti la password"), { target: { value: "Casa#2026xyz" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Salva password" })));
  expect(await screen.findByText("ABCD-EFGH-JKLM-NPQR-STUV")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Continua" })).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: /L'ho conservata/ }));
  fireEvent.click(screen.getByRole("button", { name: "Continua" }));
  expect(entra).toHaveBeenCalled();
});

test("sblocco: password sbagliata e occhio per campo", async () => {
  risposte({ "/api/sicurezza/sblocca": { stato: 401, dati: { detail: "Password non corretta." } } });
  render(<Accesso stato={{ esiste: true, con_password: true, sbloccata: false, sviluppo: false }} entra={vi.fn()} />);
  const campo = screen.getByLabelText("Password");
  expect(campo).toHaveAttribute("type", "password");
  fireEvent.click(screen.getByRole("button", { name: "Mostra la password" }));
  expect(campo).toHaveAttribute("type", "text");
  fireEvent.change(campo, { target: { value: "Sbagliata#1" } });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Sblocca" })));
  expect(await screen.findByRole("alert")).toHaveTextContent("Password non corretta.");
});
