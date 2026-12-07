import { useProva } from "./modalita";
import { VOCI, type Schermata } from "./voci";

type Props = { attiva: Schermata; motore: "controllo" | "ok" | "spento" };

export function BarraLaterale({ attiva, motore }: Props) {
  const prova = useProva();
  const indice = Math.max(0, VOCI.findIndex((v) => v.id === attiva));
  return (
    <nav className="side" aria-label="Navigazione principale">
      <div className="side-marchio">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="3" y="6" width="18" height="13" rx="3" />
          <path d="M3 10h18" />
          <circle cx="16.5" cy="14.5" r="1.2" />
        </svg>
        <span>Portafoglio</span>
      </div>
      <div className="side-voci">
        <span aria-hidden="true" className="side-pillola" style={{ transform: `translateY(${indice * 44}px)` }} />
        {VOCI.map((v) => (
          <a key={v.id} href={`#/${v.id}`} className="side-voce" aria-current={v.id === attiva ? "page" : undefined}>
            {v.nome}
          </a>
        ))}
      </div>
      <div className="side-piede">
        {prova ? (
          <>
            <strong>Dati di prova</strong>
            <span>Movimenti inventati: nessun dato vero.</span>
          </>
        ) : (
          <>
            <strong>Solo su questo PC</strong>
            <span>Dati cifrati, nessun server.</span>
          </>
        )}
        {motore === "spento" && (
          <span role="status" className="avviso-motore">
            Motore non raggiungibile: avvialo con <code>python -m portafoglio.web</code>
          </span>
        )}
      </div>
    </nav>
  );
}
