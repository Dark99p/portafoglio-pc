import { createContext, useContext } from "react";

/** true quando il motore usa il database di prova (PORTAFOGLIO_CHIAVE): solo allora si scrive "Dati di prova". */
export const Prova = createContext(false);

export function useProva(): boolean {
  return useContext(Prova);
}

/** La riga piccola sopra il titolo delle schermate. */
export function etichettaDati(prova: boolean): string {
  return prova ? "Dati di prova" : "Solo su questo PC";
}
