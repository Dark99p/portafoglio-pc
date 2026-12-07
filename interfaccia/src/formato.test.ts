import { expect, test } from "vitest";
import { dataBreve, euro, nomeMese, nomeNegozio } from "./formato";

test("euro dai centesimi, all'italiana", () => {
  expect(euro(-123456)).toBe("−1.234,56 €");
  expect(euro(164301)).toBe("1.643,01 €");
  expect(euro(5)).toBe("0,05 €");
  expect(euro(99000, true)).toBe("+990,00 €");
  expect(euro(0, true)).toBe("0,00 €");
});

test("mesi e date", () => {
  expect(nomeMese("2026-10")).toBe("Ottobre 2026");
  expect(dataBreve("2026-10-22")).toBe("22 ott");
});

test("nome del negozio ripulito", () => {
  expect(nomeNegozio("PAGAMENTO POS ESSELUNGA; MILANO")).toBe("Esselunga");
  expect(nomeNegozio("ADDEBITO DIRETTO ENEL ENERGIA")).toBe("Enel Energia");
  expect(nomeNegozio("BONIFICO AFFITTO 10/2026")).toBe("Affitto");
  expect(nomeNegozio("POS 4821 TABACCHI 23")).toBe("Tabacchi");
  expect(nomeNegozio("Amazon")).toBe("Amazon");
  expect(nomeNegozio("PAYPAL *VINTED")).toBe("Vinted");
});
