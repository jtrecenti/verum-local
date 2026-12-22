import { describe, expect, it } from "vitest";
import type { Esquema } from "@/lib/api";
import { contar, mover, nomeValido, paraCampos, paraEsquema, problemas } from "@/lib/dicionario";

const esquema: Esquema = {
  type: "object",
  properties: {
    processo: {
      type: "object", description: "Dados gerais",
      properties: {
        data_fato: { type: "string", description: "Quando" },
        data_fato__explicacao: {
          type: "object", description: "De onde saiu o valor de data_fato.",
          properties: {
            pagina: { type: "integer", description: "Número do marcador [página N]." },
            trecho: { type: "string", description: "Frase copiada literalmente do documento." },
          },
        },
        crime: { type: "string", enum: ["A", "B"] },
        provas: { type: "array", items: { type: "string", enum: ["X", "Y"] } },
        nomes: { type: "array", items: { type: "string" } },
        valor: { type: "number" }, anos: { type: "integer" }, reu_preso: { type: "boolean" },
        com_extra: { type: "string", title: "Mantém", format: "x" },
      },
    },
    vitimas: { type: "array", description: "Uma por vítima", items: { type: "object", properties: { nome: { type: "string" } } } },
  },
};

describe("dicionário", () => {
  it("vai e volta sem perder nada", () => {
    expect(paraEsquema(paraCampos(esquema))).toEqual(esquema);
  });
  it("aceita tipos com null, de esquemas de fora", () => {
    expect(paraCampos({ properties: { a: { type: ["integer", "null"] } } })[0]!.tipo).toBe("inteiro");
  });
  it("conta só as variáveis de ponta", () => expect(contar(paraCampos(esquema))).toBe(9));
  it.each([["Data do Fato", "data_do_fato"], ["1ª Decisão", "decisao"], ["réu/ré", "reu_re"]])("nome %s", (a, b) => expect(nomeValido(a)).toBe(b));
  it("aponta nome repetido, vazio e categoria sem opção", () => {
    const c = paraCampos({ properties: { a: { type: "string", enum: [] }, b: { type: "object", properties: {} }, c: { type: "string" } } });
    expect([...problemas([...c, { ...c[2]!, uid: "z" }]).values()].sort()).toEqual(
      ["Inclua ao menos uma categoria.", "Inclua ao menos uma variável.", "Nome repetido.", "Nome repetido."]);
  });
  it("move dentro do próprio bloco", () => {
    const c = paraCampos(esquema);
    const nova = mover(c, c[0]!.filhos[1]!.uid, -1);
    expect(nova[0]!.filhos.slice(0, 2).map((x) => x.nome)).toEqual(["crime", "data_fato"]);
  });
});
