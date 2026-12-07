import { useState } from "react";
import { api, ErroreApi, type StatoSicurezza } from "./api";
import { CampoPassword, NuovaPassword } from "./CampiPassword";
import { passwordValida } from "./sicurezza";

function messaggio(e: unknown): string {
  return e instanceof ErroreApi ? e.message : "Il motore non risponde: avvialo con python -m portafoglio.web.";
}

/** Mostra la chiave di recupero una sola volta: va copiata o stampata, e confermata. */
export function ChiaveDiRecupero({ chiave, continua }: { chiave: string; continua: () => void }) {
  const [conservata, setConservata] = useState(false);
  const [copiata, setCopiata] = useState(false);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <h2 style={{ margin: 0, fontSize: 18 }}>La tua chiave di recupero</h2>
      <span className="sottotitolo">Serve solo se dimentichi la password. Senza password e senza questa chiave i dati non si possono più aprire, da nessuno. Questa è l'unica volta che la vedi.</span>
      <code style={{ fontSize: 22, letterSpacing: "0.08em", padding: "14px 18px", borderRadius: 12, background: "var(--chip)", textAlign: "center", userSelect: "all" }}>{chiave}</code>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <button type="button" className="bottone secondario" onClick={() => { void navigator.clipboard?.writeText(chiave); setCopiata(true); }}>{copiata ? "Copiata" : "Copia"}</button>
        <button type="button" className="bottone secondario" onClick={() => window.print()}>Stampa</button>
      </div>
      <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 14 }}>
        <input type="checkbox" checked={conservata} onChange={(e) => setConservata(e.target.checked)} style={{ width: 20, height: 20 }} />
        L'ho conservata in un posto sicuro (stampata o scritta su carta, non sul PC)
      </label>
      <button type="button" className="bottone" disabled={!conservata} onClick={continua}>Continua</button>
    </div>
  );
}

export function Accesso({ stato, entra }: { stato: StatoSicurezza; entra: () => void }) {
  const [password, setPassword] = useState("");
  const [ripeti, setRipeti] = useState("");
  const [recupero, setRecupero] = useState("");
  const [modo, setModo] = useState<"sblocco" | "dimenticata">("sblocco");
  const [chiaveNuova, setChiaveNuova] = useState("");
  const [errore, setErrore] = useState("");
  const [attesa, setAttesa] = useState(false);

  const prova = async (azione: () => Promise<void>) => {
    setAttesa(true);
    setErrore("");
    try {
      await azione();
    } catch (e) {
      setErrore(messaggio(e));
    } finally {
      setAttesa(false);
    }
  };

  let contenuto;
  if (chiaveNuova) {
    contenuto = <ChiaveDiRecupero chiave={chiaveNuova} continua={entra} />;
  } else if (!stato.esiste) {
    contenuto = (
      <>
        <h1 style={{ margin: 0, fontSize: 24 }}>Imposta la password</h1>
        <span className="sottotitolo">Proteggerà il database con i tuoi movimenti. Deve essere mista: lettere, numeri e simboli. Non viene mai salvata: l'app ne ricava la chiave che apre il database.</span>
        <NuovaPassword prima={password} seconda={ripeti} setPrima={setPassword} setSeconda={setRipeti} />
        <button type="button" className="bottone" disabled={!passwordValida(password, ripeti) || attesa}
          onClick={() => prova(async () => setChiaveNuova((await api.creaPassword(password)).chiave_recupero))}>Salva password</button>
      </>
    );
  } else if (modo === "dimenticata") {
    contenuto = (
      <>
        <h1 style={{ margin: 0, fontSize: 24 }}>Ho dimenticato la password</h1>
        <span className="sottotitolo">Scrivi la chiave di recupero (quella da 20 caratteri) e scegli una password nuova.</span>
        <label className="campo">Chiave di recupero
          <input value={recupero} onChange={(e) => setRecupero(e.target.value)} placeholder="XXXX-XXXX-XXXX-XXXX-XXXX" autoComplete="off" />
        </label>
        <NuovaPassword prima={password} seconda={ripeti} setPrima={setPassword} setSeconda={setRipeti} />
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <button type="button" className="bottone" disabled={!recupero.trim() || !passwordValida(password, ripeti) || attesa}
            onClick={() => prova(async () => setChiaveNuova((await api.recupera(recupero, password)).chiave_recupero))}>Recupera</button>
          <button type="button" className="bottone secondario" onClick={() => { setModo("sblocco"); setErrore(""); }}>Torna indietro</button>
        </div>
      </>
    );
  } else {
    const sblocca = () => prova(async () => { await api.sblocca(stato.con_password ? password : undefined); entra(); });
    contenuto = (
      <>
        <h1 style={{ margin: 0, fontSize: 24 }}>Portafoglio è bloccato</h1>
        {stato.con_password ? (
          <CampoPassword etichetta="Password" valore={password} cambia={setPassword} invio={sblocca} completamento="current-password" />
        ) : (
          <span className="sottotitolo">La password è disattivata: l'app si apre con il tuo utente di Windows.</span>
        )}
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <button type="button" className="bottone" disabled={attesa} onClick={sblocca}>Sblocca</button>
          {stato.con_password && <button type="button" className="bottone secondario" onClick={() => { setModo("dimenticata"); setErrore(""); setPassword(""); }}>Ho dimenticato la password</button>}
        </div>
      </>
    );
  }

  return (
    <main style={{ flex: "1 1 100%", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <div className="scheda" style={{ width: "100%", maxWidth: 560, gap: 14 }}>
        {contenuto}
        {errore && <div role="alert" style={{ background: "var(--warnBg)", border: "1px solid var(--warnLine)", color: "var(--warnInk)", borderRadius: 10, padding: "10px 14px", fontSize: 14 }}>{errore}</div>}
      </div>
    </main>
  );
}
