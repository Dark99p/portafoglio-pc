import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { BarraLaterale } from "./BarraLaterale";
import { Prova } from "./modalita";

afterEach(() => cleanup());

test("con l'app vera non compare 'Dati di prova'", () => {
  render(<BarraLaterale attiva="panoramica" motore="ok" />);
  expect(screen.queryByText("Dati di prova")).toBeNull();
  expect(screen.getByText("Solo su questo PC")).toBeInTheDocument();
});

test("con il database di prova lo dice", () => {
  render(<Prova.Provider value={true}><BarraLaterale attiva="panoramica" motore="ok" /></Prova.Provider>);
  expect(screen.getByText("Dati di prova")).toBeInTheDocument();
  expect(screen.getByText("Movimenti inventati: nessun dato vero.")).toBeInTheDocument();
});
