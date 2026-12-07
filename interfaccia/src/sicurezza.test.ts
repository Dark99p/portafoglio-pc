import { expect, test } from "vitest";
import { requisitiMancanti, valutaPassword } from "./sicurezza";

test("barra di sicurezza come nella tavola", () => {
  expect(valutaPassword("abcd1234").etichetta).toBe("Molto debole");
  expect(valutaPassword("12345678").etichetta).toBe("Molto debole");
  expect(valutaPassword("Casa#2026").etichetta).toBe("Discreta");
  expect(valutaPassword("Mare-Blu-2026!").etichetta).toBe("Buona");
  expect(valutaPassword("Tr0mbone!Viola#Sole").etichetta).toBe("Forte");
});

test("requisiti uguali a quelli del motore", () => {
  expect(requisitiMancanti("Casa#2026xyz")).toEqual([]);
  expect(requisitiMancanti("abcd1234efgh")).toEqual(["Almeno un simbolo"]);
  expect(requisitiMancanti("abc")).toEqual(["Almeno 12 caratteri", "Almeno un numero", "Almeno un simbolo"]);
  expect(requisitiMancanti("Casa#2026xy")).toEqual(["Almeno 12 caratteri"]);
});
