// Regole della password (le stesse del motore) e barra di sicurezza (come nella tavola v19l).

// Come il motore (cassaforte.LUNGHEZZA_MINIMA): vale per le password nuove, quelle già impostate aprono ancora.
export const LUNGHEZZA_MINIMA = 12;

export function requisitiMancanti(password: string): string[] {
  const mancano: string[] = [];
  if (password.length < LUNGHEZZA_MINIMA) mancano.push(`Almeno ${LUNGHEZZA_MINIMA} caratteri`);
  if (!/\p{L}/u.test(password)) mancano.push("Almeno una lettera");
  if (!/\d/.test(password)) mancano.push("Almeno un numero");
  if (!/[^\p{L}\d\s]|_/u.test(password)) mancano.push("Almeno un simbolo");
  return mancano;
}

const LIVELLI = [
  { etichetta: "Molto debole", colore: "#dc2626", consiglio: "troppo facile da indovinare" },
  { etichetta: "Debole", colore: "#ea580c", consiglio: "aggiungi lettere, numeri e simboli" },
  { etichetta: "Discreta", colore: "#ca8a04", consiglio: "allungala un po'" },
  { etichetta: "Buona", colore: "#65a30d", consiglio: "va bene" },
  { etichetta: "Forte", colore: "#16a34a", consiglio: "ottima" },
];

/** Lunghezza e varietà alzano il punteggio; sequenze, ripetizioni e parole comuni lo abbassano. */
export function valutaPassword(p: string) {
  let punti = 0;
  if (p.length >= 8) punti++;
  if (p.length >= 12) punti++;
  if (p.length >= 16) punti++;
  if (/\p{Ll}/u.test(p) && /\p{Lu}/u.test(p)) punti++;
  if (/\d/.test(p)) punti++;
  if (/[^\p{L}\d\s]/u.test(p)) punti++;
  if (/(.)\1\1/.test(p) || /(0123|1234|2345|3456|4567|5678|6789|abcd|qwer|asdf)/i.test(p) || /(password|qwerty|admin|ciao|amore)/i.test(p)) punti -= 2;
  const livello = !p || p.length < 8 ? 0 : Math.max(0, Math.min(4, punti - 2));
  return { livello, ...LIVELLI[livello] };
}

export function passwordValida(prima: string, seconda: string): boolean {
  return requisitiMancanti(prima).length === 0 && prima === seconda;
}
