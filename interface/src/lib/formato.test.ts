import { expect, it } from "vitest";
import { bytes, rotulo, rotuloDoGrupo, usd, valorEmTexto } from "@/lib/formato";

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
