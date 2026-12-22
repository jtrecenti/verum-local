import { expect, it } from "vitest";
import { lerNumero, bytes, rotulo, rotuloDoGrupo, usd, valorEmTexto } from "@/lib/formato";

it("nunca mostra gasto pequeno como zero", () => {
  expect(usd(0.0004)).toBe("menos de US$\u00a00,01");
  expect(usd(null)).toBe("sem preço");
  expect(usd(1234.5)).toBe("US$\u00a01.234,50");
});
it("rótulos", () => {
  expect(rotulo("data_do_fato")).toBe("Data do fato");
  expect(rotuloDoGrupo("vitimas[1]")).toBe("Vitimas 2");
  expect(rotuloDoGrupo("")).toBe("Geral");
});
it("valores e tamanhos", () => {
  expect(valorEmTexto(["a", "b"])).toBe("a; b");
  expect(valorEmTexto(false)).toBe("Não");
  expect(valorEmTexto(1234.5)).toBe("1234,5");
  expect(bytes(1_500_000)).toBe("1,5 MB");
});

it.each([["1.000,50", 1000.5], ["50", 50], ["0,25", 0.25], ["0.25", 0.25], ["0.075", 0.075], ["12.5", 12.5], ["1.000", 1000], ["US$ 3", 3], ["cem", null], ["", null], ["1,2,3", null], ["-5", null], ["1.00,5", null]])(
  "lê o número %s", (texto, valor) => expect(lerNumero(texto)).toBe(valor));
