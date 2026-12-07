// Formattazione all'italiana. Gli importi arrivano sempre in centesimi interi: niente float.

const MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];

export function euro(centesimi: number, segno = false): string {
  const assoluto = Math.abs(centesimi);
  const interi = Math.floor(assoluto / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const testo = `${interi},${String(assoluto % 100).padStart(2, "0")} €`;
  if (centesimi < 0) return `−${testo}`;
  return segno && centesimi > 0 ? `+${testo}` : testo;
}

export function nomeMese(mese: string): string {
  const [anno, numero] = mese.split("-").map(Number);
  const nome = MESI[numero - 1];
  return `${nome.charAt(0).toUpperCase()}${nome.slice(1)} ${anno}`;
}

export function meseBreve(mese: string): string {
  return MESI[Number(mese.slice(5, 7)) - 1].slice(0, 3);
}

export function dataBreve(data: string): string {
  return `${Number(data.slice(8, 10))} ${MESI[Number(data.slice(5, 7)) - 1].slice(0, 3)}`;
}

export function percentuale(parte: number, totale: number): string {
  return totale > 0 ? `${Math.round((parte / totale) * 100)}%` : "0%";
}

export function meseCorrente(oggi = new Date()): string {
  return `${oggi.getFullYear()}-${String(oggi.getMonth() + 1).padStart(2, "0")}`;
}

export function mesePrecedente(mese: string): string {
  const [anno, numero] = mese.split("-").map(Number);
  return numero === 1 ? `${anno - 1}-12` : `${anno}-${String(numero - 1).padStart(2, "0")}`;
}

export function etichettaSettimana(s: { inizio: string; fine: string }): string {
  const mese = dataBreve(s.fine).split(" ")[1];
  return `${Number(s.inizio.slice(8))}–${Number(s.fine.slice(8))} ${mese}`;
}

/** "PAGAMENTO POS ESSELUNGA; MILANO" -> "Esselunga": toglie le parole della banca, città, date e numeri di carta. */
export function nomeNegozio(descrizione: string): string {
  let testo = descrizione.split(";")[0];
  testo = testo.replace(/^(PAGAMENTO POS|ADDEBITO DIRETTO|BONIFICO A FAVORE DI|BONIFICO|PAYPAL \*|POS \d+)\s*/i, "");
  testo = testo.replace(/\b\d{1,2}\/\d{4}\b|\b\d+\b|\bMILANO\b/gi, "").replace(/[*]/g, "").replace(/\s+/g, " ").trim();
  if (!testo) return descrizione;
  const tuttoMaiuscolo = testo === testo.toUpperCase();
  return tuttoMaiuscolo ? testo.toLowerCase().replace(/(^|\s)\S/g, (l) => l.toUpperCase()) : testo;
}

/** Settimane da lunedì a domenica, tagliate ai confini del mese (come servizi.settimane_del_mese nel motore). */
export function settimaneDelMese(mese: string): { inizio: string; fine: string }[] {
  const [anno, numero] = mese.split("-").map(Number);
  const ultimo = new Date(Date.UTC(anno, numero, 0)).getUTCDate();
  const iso = (g: number) => `${mese}-${String(g).padStart(2, "0")}`;
  const settimane: { inizio: string; fine: string }[] = [];
  let giorno = 1;
  while (giorno <= ultimo) {
    const giornoSettimana = (new Date(Date.UTC(anno, numero - 1, giorno)).getUTCDay() + 6) % 7; // 0 = lunedì
    const fine = Math.min(giorno + 6 - giornoSettimana, ultimo);
    settimane.push({ inizio: iso(giorno), fine: iso(fine) });
    giorno = fine + 1;
  }
  return settimane;
}
