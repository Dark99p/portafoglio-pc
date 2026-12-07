// Accesso al motore locale (127.0.0.1). Tutti gli importi sono centesimi interi.

export type Conto = { id: string; banca: string; nome: string; tipo: string; colore: string; saldo: number; collegato?: boolean; risparmio?: boolean };
export type CategoriaUscite = { categoria: string; uscite: number; colore: string };
export type SettimanaUscite = { inizio: string; fine: string; per_conto: Record<string, number> };
export type Riepilogo = {
  mese: string;
  entrate: number;
  uscite: number;
  differenza: number;
  movimenti: number;
  per_categoria: CategoriaUscite[];
  per_settimana: SettimanaUscite[];
  cumulato: { giorno: number; uscite: number }[];
};
export type SaldoMese = { mese: string; per_conto: Record<string, number>; totale: number };
export type Movimento = {
  impronta: string;
  conto: string;
  data: string;
  descrizione: string;
  nota: string;
  importo: number;
  categoria: string | null;
  categoria_manuale: number;
  articoli?: string[];
};
export type StatoSicurezza = { esiste: boolean; con_password: boolean; sbloccata: boolean; sviluppo: boolean };
export type Categoria = { nome: string; colore: string; predefinita: boolean };
export type Collegamento = { id: string; banca: string; paese: string; valido_fino: string; conti: string[] };
export type StatoBanca = { pronta: boolean; sandbox: boolean; collegamenti: Collegamento[] };
export type ReportSettimana = {
  lunedi: string;
  inizio: string;
  fine: string;
  generato_il: string;
  speso: number;
  speso_prima: number;
  differenza: number;
  per_conto: { id: string; nome: string; colore: string; speso: number }[];
  per_categoria: { categoria: string; speso: number; colore: string }[];
  piu_alte: { data: string; descrizione: string; importo: number; categoria: string; conto: string; articoli?: string[] }[];
  mese: { nome: string; giorni: number; speso: number; prima: number };
};
export type StatoAggiornamenti = {
  ultimi: { inizio: string; fine: string; esito: string; nuovi: number; messaggio: string }[];
  prossimo: string;
  pianificato: boolean;
  giorno?: number; // 0 = lunedì
  ora?: string;
  cartella_report: string;
};
export type CasellaEmail = { id: number; indirizzo: string; server: string; porta: number; ultima_lettura: string | null; esito: string; ordini: number };
export type FormatoEsportazione = "pdf" | "xlsx" | "csv" | "ods";
export type StatoBackup = { cartella: string; backup: { nome: string; creato: string; dimensione: number }[]; sviluppo: boolean };
export type Regola = { id: number; testo: string; categoria: string; origine: string };
export type StatoSyncthing = { disponibile: boolean; errore: string; dispositivi: { id: string; nome: string }[]; condivisa_con: string[] | null };
export type StatoTelefono = {
  abbinato: boolean;
  cartella: string;
  ultima_copia: string | null;
  esito: { applicate: number; saltate: { id: string | null; motivo: string }[]; richieste: string[]; errore: string } | null;
};

export class ErroreApi extends Error {
  stato: number;
  constructor(stato: number, messaggio: string) {
    super(messaggio);
    this.stato = stato;
  }
}

async function chiama<T>(metodo: string, url: string, corpo?: unknown): Promise<T> {
  // X-Portafoglio: protezione CSRF, il motore rifiuta le modifiche senza questa intestazione
  const opzioni: RequestInit = { method: metodo, headers: { "X-Portafoglio": "1" } };
  if (corpo instanceof FormData) opzioni.body = corpo;
  else if (corpo !== undefined) {
    opzioni.body = JSON.stringify(corpo);
    opzioni.headers = { "X-Portafoglio": "1", "Content-Type": "application/json" };
  }
  const risposta = await fetch(url, opzioni);
  if (risposta.status === 204) return undefined as T;
  const dati = await risposta.json().catch(() => ({}));
  if (!risposta.ok && risposta.status) {
    const dettaglio = (dati as { detail?: unknown }).detail;
    throw new ErroreApi(risposta.status, typeof dettaglio === "string" ? dettaglio : "Richiesta non riuscita.");
  }
  return dati as T;
}

function query(parametri: Record<string, string | undefined | null>): string {
  const p = new URLSearchParams();
  for (const [chiave, valore] of Object.entries(parametri)) if (valore) p.set(chiave, valore);
  const testo = p.toString();
  return testo ? `?${testo}` : "";
}

export const api = {
  salute: () => chiama<{ stato: string; versione: string }>("GET", "/api/salute"),
  sicurezza: () => chiama<StatoSicurezza>("GET", "/api/sicurezza"),
  creaPassword: (password: string) => chiama<{ chiave_recupero: string }>("POST", "/api/sicurezza/crea", { password }),
  sblocca: (password?: string) => chiama("POST", "/api/sicurezza/sblocca", password === undefined ? {} : { password }),
  blocca: () => chiama("POST", "/api/sicurezza/blocca"),
  cambiaPassword: (vecchia: string, nuova: string) => chiama("POST", "/api/sicurezza/cambia", { vecchia, nuova }),
  recupera: (chiave_recupero: string, nuova: string) => chiama<{ chiave_recupero: string }>("POST", "/api/sicurezza/recupera", { chiave_recupero, nuova }),
  disattivaPassword: (password: string) => chiama("POST", "/api/sicurezza/disattiva", { password }),
  attivaPassword: (nuova: string) => chiama("POST", "/api/sicurezza/attiva", { nuova }),
  conti: () => chiama<Conto[]>("GET", "/api/conti"),
  cambiaConto: (id: string, cambio: { nome?: string; colore?: string; risparmio?: boolean }) => chiama("PATCH", `/api/conti/${encodeURIComponent(id)}`, cambio),
  riepilogo: (mese: string, conto?: string | null) => chiama<Riepilogo>("GET", `/api/riepilogo${query({ mese, conto })}`),
  saldi: (mesi = 6) => chiama<SaldoMese[]>("GET", `/api/saldi?mesi=${mesi}`),
  movimenti: (filtri: { mese?: string | null; anno?: string | null; conto?: string | null; categoria?: string | null; testo?: string | null; settimana?: string | null }) =>
    chiama<Movimento[]>("GET", `/api/movimenti${query(filtri)}`),
  /** Gli anni in cui c'è almeno un movimento, dal più recente. */
  anni: () => chiama<number[]>("GET", "/api/anni"),
  cambiaCategoria: (impronta: string, categoria: string | null, crea_regola: boolean) =>
    chiama<{ aggiornati: number; regola: string | null }>("PATCH", `/api/movimenti/${encodeURIComponent(impronta)}`, { categoria, crea_regola }),
  categorie: () => chiama<Categoria[]>("GET", "/api/categorie"),
  aggiungiCategoria: (nome: string, colore: string, parole: string[]) =>
    chiama<{ nome: string; spostati: number }>("POST", "/api/categorie", { nome, colore, parole }),
  cambiaColoreCategoria: (nome: string, colore: string) => chiama("PATCH", `/api/categorie/${encodeURIComponent(nome)}`, { colore }),
  eliminaCategoria: (nome: string) => chiama("DELETE", `/api/categorie/${encodeURIComponent(nome)}`),
  regole: () => chiama<Regola[]>("GET", "/api/regole"),
  aggiungiRegola: (testo: string, categoria: string) => chiama<{ id: number; applicata_a: number }>("POST", "/api/regole", { testo, categoria }),
  eliminaRegola: (id: number) => chiama("DELETE", `/api/regole/${id}`),
  report: (lunedi?: string) => chiama<ReportSettimana>("GET", `/api/report${query({ lunedi })}`),
  elencoReport: () => chiama<{ lunedi: string; pdf: boolean }[]>("GET", "/api/report/elenco"),
  aggiornamenti: () => chiama<StatoAggiornamenti>("GET", "/api/aggiornamenti"),
  pianifica: (giorno: number, ora: string) => chiama<StatoAggiornamenti>("POST", "/api/aggiornamenti/pianifica", { giorno, ora }),
  aggiornaOra: () => chiama<{ nuovi: number; report: string[] }>("POST", "/api/aggiornamenti/ora"),
  caselleEmail: () => chiama<CasellaEmail[]>("GET", "/api/email"),
  aggiungiCasella: (indirizzo: string, password: string, server?: string) =>
    chiama<{ id: number }>("POST", "/api/email", server ? { indirizzo, password, server } : { indirizzo, password }),
  togliCasella: (id: number) => chiama("DELETE", `/api/email/${id}`),
  leggiEmail: () => chiama<{ caselle: number; ordini: number; abbinati: number; errori: string[] }>("POST", "/api/email/leggi"),
  mesiDaEsportare: () => chiama<{ mese: string; nome: string }[]>("GET", "/api/esporta/mesi"),
  esporta: (mesi: string[], parti: string[], formato: FormatoEsportazione) =>
    chiama<{ nome: string; cartella: string }>("POST", "/api/esporta", { mesi, parti, formato }),
  statoBackup: () => chiama<StatoBackup>("GET", "/api/backup"),
  faiBackup: () => chiama<{ nome: string }>("POST", "/api/backup"),
  ripristinaBackup: (nome: string) => chiama<{ stato: string; prima: string; chiavi: "attuali" | "del backup" }>("POST", "/api/backup/ripristina", { nome }),
  statoTelefono: () => chiama<StatoTelefono>("GET", "/api/telefono"),
  abbinaTelefono: () => chiama<{ codice: string; qr: string }>("POST", "/api/telefono/abbina"),
  sincronizzaTelefono: () => chiama<NonNullable<StatoTelefono["esito"]>>("POST", "/api/telefono/sincronizza"),
  scollegaTelefono: () => chiama("DELETE", "/api/telefono"),
  statoSyncthing: () => chiama<StatoSyncthing>("GET", "/api/telefono/syncthing"),
  condividiConSyncthing: (dispositivi: string[]) => chiama<StatoSyncthing>("POST", "/api/telefono/syncthing", { dispositivi }),
  cambiaCartellaTelefono: (cartella: string) => chiama<{ cartella: string }>("PUT", "/api/telefono/cartella", { cartella }),
  statoBanca: () => chiama<StatoBanca>("GET", "/api/banca/stato"),
  banche: (paese: string) => chiama<string[]>("GET", `/api/banca/banche${query({ paese })}`),
  collegaBanca: (banca: string, paese: string) => chiama<{ url: string }>("POST", "/api/banca/collega", { banca, paese }),
  completaCollegamento: (indirizzo: string) => chiama<{ conti: string[]; nuovi: number; doppioni: number; storico?: Record<string, string> }>("POST", "/api/banca/completa", { indirizzo }),
  aggiornaBanche: () => chiama<{ conti: number; nuovi: number; doppioni: number }>("POST", "/api/banca/aggiorna"),
  scollegaBanca: (id: string) => chiama("DELETE", `/api/banca/collegamenti/${encodeURIComponent(id)}`),
  importa: (conto: string, file: File) => {
    const modulo = new FormData();
    modulo.set("conto", conto);
    modulo.set("file", file);
    return chiama<{ letti: number; nuovi: number; doppioni: number; scartate: number; trasferimenti: number }>("POST", "/api/importa", modulo);
  },
};
