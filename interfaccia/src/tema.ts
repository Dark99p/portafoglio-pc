import { useCallback, useState } from "react";

const CHIAVE = "portafoglio-tema";

function iniziale(): boolean {
  try {
    const salvato = localStorage.getItem(CHIAVE);
    if (salvato) return salvato === "dark";
  } catch {
    /* archivio del browser non disponibile: si usa il tema del sistema */
  }
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function useTema(): [boolean, () => void] {
  const [scuro, setScuro] = useState(iniziale);
  const cambia = useCallback(() => {
    setScuro((prima) => {
      const nuovo = !prima;
      try {
        localStorage.setItem(CHIAVE, nuovo ? "dark" : "light");
      } catch {
        /* nessun salvataggio: il tema vale fino alla chiusura */
      }
      return nuovo;
    });
  }, []);
  return [scuro, cambia];
}
