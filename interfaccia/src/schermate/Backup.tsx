import { useCallback, useEffect, useState } from "react";
import { api, ErroreApi, type StatoBackup } from "../api";

/** "2026-10-26 2130" -> "26/10/2026 alle 21:30" */
function quando(creato: string): string {
  return `${creato.slice(8, 10)}/${creato.slice(5, 7)}/${creato.slice(0, 4)} alle ${creato.slice(11, 13)}:${creato.slice(13, 15)}`;
}

/** Riquadro "Copia di sicurezza" (Impostazioni > Privacy): ultimo backup, cartella, backup adesso, ripristino. */
export function Backup({ avvisa, dopoRipristino }: { avvisa: (messaggio: string) => void; dopoRipristino: () => void }) {
  const [stato, setStato] = useState<StatoBackup | null>(null);
  const [daConfermare, setDaConfermare] = useState("");
  const [occupato, setOccupato] = useState(false);

  const carica = useCallback(() => {
    api.statoBackup().then((s) => setStato(s && Array.isArray(s.backup) ? s : null)).catch(() => setStato(null));
  }, []);
  useEffect(() => carica(), [carica]);

  const fai = async (azione: () => Promise<string>) => {
    setOccupato(true);
    try {
      avvisa(await azione());
    } catch (e) {
      avvisa(e instanceof ErroreApi ? e.message : "Il motore non risponde.");
    } finally {
      setOccupato(false);
      carica();
    }
  };

  if (!stato) return null;
  const ultimo = stato.backup[0];

  return (
    <div className="scheda">
      <h2>Copia di sicurezza</h2>
      {stato.sviluppo ? (
        <span className="sottotitolo">Stai usando il database di prova: il backup si fa sull'app vera, con la password.</span>
      ) : (
        <>
          <span className="sottotitolo">
            {ultimo ? `Ultimo backup: ${quando(ultimo.creato)}` : "Nessun backup ancora."}
          </span>
          <span className="nota">
            Cartella: {stato.cartella}. L'app ne fa uno da sola ogni settimana e tiene gli ultimi 8. Il backup è cifrato:
            si riapre solo con la password o con la chiave di recupero, quindi conserva anche quella. Attenzione: chi ruba
            un backup fatto prima di un cambio di password lo apre con la password di allora; se cambi password perché
            qualcuno la conosceva, cancella i backup più vecchi dalla cartella.
          </span>
          <button type="button" className="bottone" style={{ alignSelf: "flex-start" }} disabled={occupato}
            onClick={() => fai(async () => `Backup fatto: ${(await api.faiBackup()).nome}.`)}>Fai un backup adesso</button>
          {stato.backup.length > 0 && (
            <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 6 }}>
              {stato.backup.map((b) => (
                <li key={b.nome} style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", justifyContent: "space-between", fontSize: 14 }}>
                  <span>{quando(b.creato)} · {(b.dimensione / 1_000_000).toFixed(1).replace(".", ",")} MB</span>
                  {daConfermare === b.nome ? (
                    <span style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      <span className="nota">I dati attuali vengono messi da parte, la password resta quella di oggi.</span>
                      <button type="button" className="bottone" disabled={occupato} onClick={() => fai(async () => {
                        const r = await api.ripristinaBackup(b.nome);
                        setDaConfermare("");
                        dopoRipristino();
                        return r.chiavi === "attuali"
                          ? `Backup del ${quando(b.creato)} ripristinato. La password resta quella di oggi.`
                          : "Backup di un'altra installazione ripristinato: apri l'app con la password di quel backup.";
                      })}>Sì, ripristina</button>
                      <button type="button" className="bottone secondario" onClick={() => setDaConfermare("")}>Annulla</button>
                    </span>
                  ) : (
                    <button type="button" className="bottone secondario" aria-label={`Ripristina il backup del ${quando(b.creato)}`}
                      onClick={() => setDaConfermare(b.nome)}>Ripristina</button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
