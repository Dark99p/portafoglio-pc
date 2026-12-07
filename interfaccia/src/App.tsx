import { useEffect, useState } from "react";
import { Accesso } from "./Accesso";
import { api, type StatoSicurezza } from "./api";
import { BarraLaterale } from "./BarraLaterale";
import { VOCI, type Schermata } from "./voci";
import { meseCorrente } from "./formato";
import { Categorie } from "./schermate/Categorie";
import { ContiMovimenti } from "./schermate/ContiMovimenti";
import { Mesi } from "./schermate/Mesi";
import { Panoramica } from "./schermate/Panoramica";
import { Impostazioni } from "./schermate/Impostazioni";
import { Report } from "./schermate/Report";
import { useTema } from "./tema";
import { Prova } from "./modalita";

function daHash(): Schermata {
  const nome = window.location.hash.replace(/^#\/?/, "");
  return VOCI.some((v) => v.id === nome) ? (nome as Schermata) : "panoramica";
}

export default function App() {
  const [schermata, setSchermata] = useState<Schermata>(daHash);
  const [motore, setMotore] = useState<"controllo" | "ok" | "spento">("controllo");
  const [scuro, cambiaTema] = useTema();
  const [sicurezza, setSicurezza] = useState<StatoSicurezza | null>(null);
  const aggiornaSicurezza = () => api.sicurezza().then(setSicurezza).catch(() => setSicurezza(null));

  useEffect(() => {
    const ascolta = () => setSchermata(daHash());
    window.addEventListener("hashchange", ascolta);
    return () => window.removeEventListener("hashchange", ascolta);
  }, []);

  useEffect(() => {
    let attivo = true;
    api
      .salute()
      .then(() => {
        if (!attivo) return;
        setMotore("ok");
        void aggiornaSicurezza();
      })
      .catch(() => attivo && setMotore("spento"));
    return () => {
      attivo = false;
    };
  }, []);

  return (
    <div className={`app${scuro ? " dark" : ""}`}>
      {sicurezza && !sicurezza.sbloccata ? (
        <Accesso stato={sicurezza} entra={() => void aggiornaSicurezza()} />
      ) : (
        <Prova.Provider value={!!sicurezza?.sviluppo}>
      <BarraLaterale attiva={schermata} motore={motore} />
      <main key={schermata}>
        {schermata === "panoramica" && <Panoramica mese={meseCorrente()} />}
        {schermata === "mesi" && <Mesi meseIniziale={meseCorrente()} />}
        {schermata === "report" && <Report />}
        {schermata === "conti" && <ContiMovimenti meseIniziale={meseCorrente()} />}
        {schermata === "categorie" && <Categorie />}
        {schermata === "impostazioni" && (
          <Impostazioni scuro={scuro} cambiaTema={cambiaTema} sicurezza={sicurezza} aggiornaSicurezza={() => void aggiornaSicurezza()} />
        )}
      </main>
        </Prova.Provider>
      )}
    </div>
  );
}
