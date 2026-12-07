import { useCallback, useEffect, useState } from "react";
import { api, ErroreApi, type StatoSyncthing, type StatoTelefono } from "../api";

/** "2026-11-02T10:42:00" -> "02/11/2026 alle 10:42" */
function quando(iso: string): string {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)} alle ${iso.slice(11, 16)}`;
}

const modifiche = (n: number) => `${n} ${n === 1 ? "modifica" : "modifiche"}`;

/** Riquadro "Telefono" (Impostazioni > Telefono): abbinamento dell'app Android con il QR, cartella condivisa, stato. */
export function Telefono({ avvisa }: { avvisa: (messaggio: string) => void }) {
  const [stato, setStato] = useState<StatoTelefono | null>(null);
  const [abbinamento, setAbbinamento] = useState<{ codice: string; qr: string } | null>(null);
  const [cartella, setCartella] = useState("");
  const [daConfermare, setDaConfermare] = useState(false);
  const [occupato, setOccupato] = useState(false);
  const [sync, setSync] = useState<StatoSyncthing | null>(null);
  const [scelti, setScelti] = useState<string[]>([]);

  const carica = useCallback(() => {
    api.statoTelefono().then((s) => {
      setStato(s);
      setCartella(s.cartella);
    }).catch(() => setStato(null));
  }, []);
  useEffect(() => carica(), [carica]);
  useEffect(() => {
    api.statoSyncthing().then((s) => {
      setSync(s);
      setScelti(s.condivisa_con ?? []);
    }).catch(() => setSync(null));
  }, []);

  const fai = async (azione: () => Promise<string | void>) => {
    setOccupato(true);
    try {
      const messaggio = await azione();
      if (messaggio) avvisa(messaggio);
    } catch (e) {
      avvisa(e instanceof ErroreApi ? e.message : "Il motore non risponde.");
    } finally {
      setOccupato(false);
      carica();
    }
  };

  if (!stato) return null;
  const esito = stato.esito;

  return (
    <div className="scheda">
      <h2>Telefono</h2>
      <span className="sottotitolo">
        L'app Android riceve una copia cifrata dei dati in questa cartella (con Syncthing, da dispositivo a dispositivo: nessun
        server) e rimanda qui le modifiche fatte sul telefono.
      </span>

      {abbinamento && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
          <img src={`data:image/svg+xml;utf8,${encodeURIComponent(abbinamento.qr)}`} alt="QR per abbinare il telefono" width={220} height={220}
            style={{ background: "#ffffff", borderRadius: 12, padding: 8 }} />
          <div style={{ display: "flex", flexDirection: "column", gap: 8, flex: "1 1 260px" }}>
            <span className="sottotitolo">Inquadra il QR con l'app sul telefono, oppure scrivi questo codice:</span>
            <code style={{ fontSize: 16, fontWeight: 600, letterSpacing: "0.04em", wordBreak: "break-all", userSelect: "all" }}>{abbinamento.codice}</code>
            <span className="nota">
              Il codice è la chiave del telefono: non mandarlo a nessuno e non fotografarlo. Non viene più mostrato: se lo perdi,
              abbina di nuovo (il codice vecchio smette di valere).
            </span>
            <button type="button" className="bottone secondario" style={{ alignSelf: "flex-start" }} onClick={() => setAbbinamento(null)}>Fatto, nascondi</button>
          </div>
        </div>
      )}

      {stato.abbinato ? (
        <>
          <span className="sottotitolo">
            {stato.ultima_copia ? `Ultima copia per il telefono: ${quando(stato.ultima_copia)}.` : "Telefono abbinato: la copia si scrive alla prossima modifica."}
          </span>
          {esito && (
            <span className="nota" role="status">
              {esito.errore
                ? esito.errore
                : `Dal telefono: ${modifiche(esito.applicate)} ${esito.applicate === 1 ? "applicata" : "applicate"}${
                    esito.saltate.length ? `, ${esito.saltate.length} ${esito.saltate.length === 1 ? "saltata" : "saltate"} (${esito.saltate.map((s) => s.motivo).join("; ")})` : ""
                  }`}
            </span>
          )}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <button type="button" className="bottone" disabled={occupato} onClick={() => fai(async () => {
              const r = await api.sincronizzaTelefono();
              return r.errore ? r.errore : `Sincronizzato: ${modifiche(r.applicate)} ${r.applicate === 1 ? "arrivata" : "arrivate"} dal telefono.`;
            })}>Sincronizza adesso</button>
            <button type="button" className="bottone secondario" disabled={occupato} onClick={() => fai(async () => {
              setAbbinamento(await api.abbinaTelefono());
              return "Codice nuovo: quello di prima non vale più. Riabbina il telefono.";
            })}>Abbina di nuovo</button>
            {daConfermare ? (
              <span style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <span className="nota">Il telefono non riceverà più i dati (quelli che ha restano illeggibili senza chiave).</span>
                <button type="button" className="bottone" disabled={occupato} onClick={() => fai(async () => {
                  await api.scollegaTelefono();
                  setDaConfermare(false);
                  setAbbinamento(null);
                  return "Telefono scollegato.";
                })}>Sì, scollega</button>
                <button type="button" className="bottone secondario" onClick={() => setDaConfermare(false)}>Annulla</button>
              </span>
            ) : (
              <button type="button" className="bottone secondario" onClick={() => setDaConfermare(true)}>Scollega il telefono</button>
            )}
          </div>
        </>
      ) : (
        !abbinamento && (
          <button type="button" className="bottone" style={{ alignSelf: "flex-start" }} disabled={occupato} onClick={() => fai(async () => {
            setAbbinamento(await api.abbinaTelefono());
          })}>Abbina un telefono</button>
        )
      )}

      {sync && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span className="sottotitolo">Syncthing: con quali dispositivi condividere la cartella «Portafoglio-telefono»</span>
          {sync.disponibile ? (
            <>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 16 }}>
                {sync.dispositivi.map((d) => (
                  <label key={d.id} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 14 }}>
                    <input type="checkbox" checked={scelti.includes(d.id)}
                      onChange={(e) => setScelti(e.target.checked ? [...scelti, d.id] : scelti.filter((x) => x !== d.id))} />
                    {d.nome}
                  </label>
                ))}
              </div>
              <button type="button" className="bottone secondario" style={{ alignSelf: "flex-start" }} disabled={occupato || scelti.length === 0} onClick={() => fai(async () => {
                const s = await api.condividiConSyncthing(scelti);
                setSync(s);
                const nomi = s.dispositivi.filter((d) => (s.condivisa_con ?? []).includes(d.id)).map((d) => d.nome).join(", ");
                return `Cartella «Portafoglio-telefono» condivisa in Syncthing con: ${nomi}. Sul telefono accettala in Syncthing-Fork.`;
              })}>Condividi la cartella con Syncthing</button>
              <span className="nota">
                {sync.condivisa_con ? `Già condivisa con ${sync.condivisa_con.length} ${sync.condivisa_con.length === 1 ? "dispositivo" : "dispositivi"}.` : "Non ancora condivisa."}
                {" "}Portafoglio parla solo con il Syncthing di questo PC (127.0.0.1).
              </span>
            </>
          ) : (
            <span className="nota">{sync.errore} Puoi condividere la cartella a mano dall'interfaccia di Syncthing.</span>
          )}
        </div>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
        <label className="campo" style={{ flex: "1 1 320px" }}>Cartella condivisa con il telefono
          <input type="text" value={cartella} onChange={(e) => setCartella(e.target.value)} spellCheck={false} />
        </label>
        <button type="button" className="bottone secondario" disabled={occupato || !cartella.trim() || cartella === stato.cartella} onClick={() => fai(async () => {
          const r = await api.cambiaCartellaTelefono(cartella.trim());
          return `Cartella del telefono: ${r.cartella}.`;
        })}>Cambia cartella</button>
      </div>
      <span className="nota">È la cartella che Syncthing porta sul telefono: cambiala prima di condividerla.</span>
    </div>
  );
}
