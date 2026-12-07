export type Schermata = "panoramica" | "mesi" | "report" | "conti" | "categorie" | "impostazioni";

export const VOCI: { id: Schermata; nome: string }[] = [
  { id: "panoramica", nome: "Panoramica" },
  { id: "mesi", nome: "Mesi" },
  { id: "report", nome: "Report del lunedì" },
  { id: "conti", nome: "Conti e movimenti" },
  { id: "categorie", nome: "Categorie e regole" },
  { id: "impostazioni", nome: "Impostazioni" },
];
