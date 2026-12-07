# DESIGN.md — Portafoglio

> La fonte unica dei valori dell'interfaccia. Prima di ogni lavoro sull'interfaccia, leggere tutto questo file.
> I valori si usano per ruolo o token. Un ruolo che manca si aggiunge qui e nei token del codice nella stessa modifica.
> Ricavato il 26/10/2026 dai token del codice (`src/stile.css`), che vengono dalla tavola approvata da Leonardo (v19),
> più le correzioni per WCAG 2.2 AA indicate sotto.

Aggiornato: 2026-10-27 (sera: bordi dei comandi 3:1 e voci con raggio 8 anche nelle altre schermate)

## Direzione

- **Concetto:** il libretto dei conti di casa tenuto con cura. Pagine pulite, numeri in colonna; il colore dice solo
  *di chi* è il denaro (il conto) e *dove* va (la categoria).
- **Qualità:** chiaro a colpo d'occhio, sobrio, preciso nei numeri.
- **Da evitare:**
  - un cruscotto aziendale con riquadri tutti uguali;
  - gradienti, vetro e neon;
  - frasi che spiegano l'ovvio o ripetono un'etichetta.
- **Movimento:** quieto, come girare una pagina. Spostamenti brevi (al massimo 18 px), uscita morbida, niente rimbalzi
  vistosi; il dettaglio tipico è la pillola che scorre sotto la voce scelta.
- **Dettaglio distintivo:** il saldo totale come unico numero grande della pagina, con i conti in colonna sotto.
  Effetti dalla libreria: nessuno.
- **Strumento di lavoro denso:** il carattere viene dalla precisione dei dati (cifre tabulari, allineamenti), non dalla
  decorazione.

## Token del codice

| Piattaforma | File | Nomi |
| --- | --- | --- |
| web: variabili CSS (temi chiaro e scuro) | `src/stile.css` (`.app` e `.app.dark`) | `--bg`, `--card`, `--ink`, ... |
| web: Tailwind v4 (classi) | `src/tailwind.css` (`@theme inline`) | `bg-canvas`, `text-muted`, `rounded-container`, ... |

Le classi Tailwind puntano alle variabili CSS: il tema scuro funziona senza classi `dark:`. Unità: px CSS.
Tailwind è caricato **senza preflight** (solo theme e utilities), così le schermate non ancora convertite non cambiano.

## Caratteri

| Ruolo | Famiglia | Ripiego | Pesi | Caricamento | Note |
| --- | --- | --- | --- | --- | --- |
| interfaccia e numeri | Inter Variable | Inter, system-ui, sans-serif | 400, 500, 600, 700 | `@fontsource-variable/inter` (locale, niente rete) | cifre tabulari ovunque (`font-variant-numeric: tabular-nums`) |

Nessun'altra famiglia. Inter è una scelta già approvata nella tavola: buona leggibilità a 12-14 px e cifre tabulari per
confrontare gli importi.

## Scala tipografica

| Ruolo | Token Tailwind | Misura | Interlinea | Peso | Spaziatura | Uso |
| --- | --- | --- | --- | --- | --- | --- |
| display | `text-display` | 40 | 1.1 | 700 | -0.02em | **un solo** numero per pagina (saldo totale) |
| h1 | `text-h1` | 28 | 1.2 | 700 | -0.01em | titolo della schermata |
| figura | `text-figure` | 22 | 1.2 | 700 | -0.01em | cifre secondarie (entrate, uscite, differenza) |
| h2 | `text-h2` | 16 | 1.3 | 600 | 0 | titolo di una sezione |
| corpo | `text-body` | 14 | 1.5 | 400/500 | 0 | testo e righe delle liste |
| piccolo | `text-small` | 13 | 1.45 | 500 | 0 | etichette, legende, link di sezione |
| nota | `text-caption` | 12 | 1.4 | 400 | 0 | date, metadati |

## Colore

| Ruolo | Variabile | Token Tailwind | Chiaro | Scuro | Uso |
| --- | --- | --- | --- | --- | --- |
| tela | `--bg` | `canvas` | #f3f4f6 | #0d1117 | sfondo dell'app |
| superficie | `--card` | `surface` | #ffffff | #161b22 | schede |
| testo | `--ink` | `ink` | #0f172a | #f1f5f9 | testo principale e cifre |
| testo secondario | `--ink2` | `muted` | #475569 | #c3cad6 | etichette, sottotitoli |
| testo terziario | `--ink3` | `subtle` | #5b6474 | #9aa4b2 | note, date |
| filetto | `--line` | `line` | #e5e7eb | #2a313c | separatori **decorativi** e bordi delle schede |
| bordo dei comandi | `--lineControl` | `line-control` | **#7f8898** | **#6b7590** | bordo che fa riconoscere un campo, un menu o un gruppo di comandi |
| positivo | `--pos` | `positive` | #1c5cab | #6da7ec | entrate (sempre con il segno +) e link |
| negativo | `--neg` | `negative` | #c2410c | #f59e6b | uscite totali (cifra con contesto testuale) |
| fuoco | `--pos` | `focus` | #1c5cab | #6da7ec | anello di focus da tastiera |
| pillola | `--chip` | `chip` | #eef1f6 | #222932 | sfondo di gruppi e voci al passaggio |
| scelto | `--chipOn` / `--chipOnInk` | `chip-on` / `on-chip-on` | #0f172a / #ffffff | #f1f5f9 / #0d1117 | voce scelta, pulsante principale |
| periodo precedente | `--prev` | `prev` | **#7f8898** | #6b7590 | linea del mese prima nei grafici |

I colori dei **conti** (12) e delle **categorie** (9) sono in `src/palette.ts`, validati per il daltonismo nella tavola,
e non si cambiano qui. "Da controllare" ha un colore riservato, `#64748b`.

Coppie misurate (rapporto di contrasto WCAG):

| Coppia | Chiaro | Scuro | Requisito |
| --- | --- | --- | --- |
| testo / superficie | 17.85 | 15.79 | 4.5 |
| testo secondario / superficie | 7.58 | 10.49 | 4.5 |
| testo terziario / tela | 5.42 | 7.50 | 4.5 |
| positivo / superficie | 6.63 | 6.91 | 4.5 |
| negativo / superficie | 5.18 | 8.23 | 4.5 |
| testo sullo scelto | 17.85 | 17.27 | 4.5 |
| bordo dei comandi / superficie | 3.57 | 3.77 | 3 (non testo) |
| bordo dei comandi / tela | 3.25 | 4.12 | 3 (non testo) |
| fuoco / tela | 6.02 | 7.56 | 3 (non testo) |
| periodo precedente / superficie | 3.57 | 3.77 | 3 (oggetto grafico) |

Uno stato non dipende mai solo dal colore: gli importi hanno il segno (+ / −) e la scelta di un conto ha `aria-pressed`
e lo sfondo pieno.

## Spaziature

Scala chiusa: 4, 8, 12, 16, 20, 24, 32, 48 (Tailwind 1, 2, 3, 4, 5, 6, 8, 12).

- Dentro un gruppo (etichetta e cifra, pallino e testo): 4-8.
- Tra elementi dello stesso gruppo: 12-16.
- Tra sezioni: 24.
- Imbottitura delle schede: 20 (mai meno degli spazi che contengono); margine della pagina: 28-32 sul desktop, 16 sul telefono.
- Fratelli dello stesso tipo stanno in un contenitore flex/grid con **un solo** `gap`.

## Allineamenti

- Righe delle liste: data | descrizione e dettagli | importo allineato a destra con cifre tabulari.
- Conti nel riquadro del saldo: pallino | nome | saldo a destra, sulla stessa griglia (`10px 1fr auto`).
- Cifre di confronto (entrate, uscite, differenza) sulla stessa linea di base.

## Raggi

| Ruolo | Token | Valore | Uso |
| --- | --- | --- | --- |
| comando | `rounded-control` | 10 | pulsanti, campi, voci |
| gruppo | `rounded-group` | 12 | gruppo di pillole (con imbottitura 4: voce interna 8) |
| contenitore | `rounded-container` | 16 | schede |
| pillola | `rounded-full` | 9999 | pallini, interruttore del tema |

## Bordi e profondità

- Filetto 1 px `line` per le schede (decorativo, la scheda si riconosce dal tono della superficie).
- Bordo 1 px `line-control` dove il bordo è ciò che rende riconoscibile un comando: campi, menu, gruppi di filtri.
- Ombre solo per la manopola dell'interruttore del tema e per i suggerimenti dei grafici.

## Icone

- SVG disegnate nel progetto (marchio, sole e luna), tratto 2, 16-20 px. Nessuna seconda serie.

## Componenti

| Componente | Altezza | Imbottitura | Testo | Raggio | Note |
| --- | --- | --- | --- | --- | --- |
| pulsante | 44 | 0 18 | corpo 600 | `rounded-control` | principale `chip-on`; secondario `surface` con bordo `line-control` |
| pillola di filtro | 40 | 0 14 | corpo 600 | 8 dentro il gruppo (`rounded-lg`) | `aria-pressed`; pallino del conto 10 |
| campo e menu | 44 | 0 12 | corpo | `rounded-control` | bordo `line-control` |
| link di sezione ("Vedi tutti") | ≥ 24 di area | 4 8 | piccolo 500 | `rounded-control` | WCAG 2.5.8 |
| anello di focus | 2 px `focus` | scostamento 2 | — | segue il raggio | solo `:focus-visible` |

Area minima di un comando: 24×24 px (WCAG 2.2, 2.5.8); i comandi principali stanno a 40-44.

## Disposizione

- Barra laterale 200-260 px; contenuto con griglie `auto-fit` (minimo 380 px per le schede dei grafici).
- La Panoramica:
  - **in alto il saldo** (display) con i conti in colonna;
  - accanto, entrate, uscite e differenza del mese in **un solo** riquadro (cifre `figura`);
  - sotto, i grafici e gli ultimi movimenti.
- Punti di rottura effettivi: sotto 900 px la barra laterale non resta fissa; sotto ~700 px le griglie vanno in colonna.

## Movimento

| Ruolo | Valore |
| --- | --- |
| pressione | scala 0,97 e passo di colore `brightness(.92)` in 80 ms ease-out; ritorno 450 ms `cubic-bezier(.34,1.56,.64,1)` (lieve rimbalzo), colore 300 ms |
| voce scelta al passaggio | opacità 0,9 (la voce scelta risponde anche lei) |
| colore e sfondo | 150 ms ease |
| ingresso pagina | 450 ms cubic-bezier(.2,.7,.2,1), spostamento 18 px |
| ingresso scheda | 500 ms, stesso andamento, spostamento 10 px |
| pillola che scorre | 450 ms cubic-bezier(.2,.8,.2,1) |

Con "riduci movimento" spariscono animazioni, transizioni e la scala della pressione; restano gli stati (scelto, premuto con il passo di colore, focus), che cambiano subito.
I link dentro la finestra dell'app non si trascinano (`-webkit-user-drag: none`).

## Voce e testi

- Italiano semplice, frasi brevi. I pulsanti nominano l'azione ("Vedi tutti", "Esporta").
- Importi: `1.234,56 €`, segno tipografico − per le uscite, + per le entrate. Date: "21 ott", "26/10/2026".
- Le spiegazioni dicono solo fatti nuovi. Esempio: "I trasferimenti tra i tuoi conti non contano" si scrive **una volta**
  per riquadro, non sotto ogni cifra.

## Vietato in questo progetto

- Riquadri tutti uguali per le cifre (`slop:hero-metric`, `slop:identical-cards`): una sola cifra domina.
- Palette "AI" (viola-blu, ciano su nero), testo sfumato, vetro e neon.
- Testo che ripete l'etichetta o il titolo; introduzioni della pagina.
- Stati comunicati solo con il colore.

## Discrepanze ed eccezioni

| Regola | Dove | Motivo | Fonte |
| --- | --- | --- | --- |
| spazi 6, 10, 14, 18, 28 fuori scala | schermate non ancora convertite (Mesi, Conti e movimenti, Categorie, Impostazioni, Report) | scritti prima di DESIGN.md: si allineano quando quelle schermate passano a Tailwind | `stile.css` e stili in linea |
| grafici (`grafici.tsx`) con stili in linea | tutte le schermate con grafici | componenti SVG già approvati; si convertono a parte | tavola v19c, v19i |
| cifra 20 px al centro della torta | `grafici.tsx` | fuori scala (tra figura 22 e h2 16): deve stare nel cerchio interno con i titoli lunghi | tavola v19c |
