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
  const deFora: Esquema = {
    type: "object", title: "Raiz", description: "De outro lugar", required: ["n", "lista"],
    properties: {
      zero: { type: "integer", enum: [0, 1] as never },
      bloco__explicacao: { type: "object", description: "de um bloco", properties: { pagina: { type: "integer" } } },
      n: { type: ["integer", "null"], enum: [1, 2, null] as never, minimum: 1 },
      n__explicacao: { type: "object", description: "Texto escrito à mão", properties: { trecho: { type: "string" } } },
      idades: { type: "array", items: { type: "integer", description: "Uma idade" }, minItems: 1 },
      flags: { type: "array", items: { type: "boolean" } },
      lista: { type: "array", title: "Partes", items: { type: "object", title: "Parte", description: "Alguém", required: ["nome"], properties: { nome: { type: "string" } } } },
      bloco: { type: ["object", "null"], additionalProperties: false, properties: { a: { type: "string", format: "date" } } },
    },
  };
  it("devolve igual o que a tela não mostra", () => {
    expect(paraEsquema(paraCampos(deFora), deFora)).toEqual(deFora);
  });
  it("editar um campo não mexe nos outros nem no resto dele", () => {
    const c = paraCampos(deFora);
    expect(c.shift()!.categorias).toEqual(["0", "1"]);
    c[0] = { ...c[0]!, categorias: ["1", "2", "3 ou mais"], instrucao: "Novo" };
    c[1] = { ...c[1]!, nome: "anos" };
    const e = paraEsquema(c, deFora);
    expect(e.properties!.n).toEqual({ type: "string", enum: ["1", "2", "3 ou mais", null], minimum: 1, description: "Novo" });
    expect(e.properties!.anos).toEqual(deFora.properties!.idades);
    expect(e.properties!.lista).toEqual(deFora.properties!.lista);
  });
  it("separar uma categoria com vírgula em duas é uma mudança", () => {
    const [c] = paraCampos({ properties: { x: { type: "string", enum: ["Furto,Roubo"] } } });
    expect(paraEsquema([{ ...c!, categorias: ["Furto", "Roubo"] }]).properties!.x!.enum).toEqual(["Furto", "Roubo"]);
  });
  it("mudar o tipo não deixa resto do tipo antigo", () => {
    const [c] = paraCampos({ properties: { x: { type: "array", items: { type: "integer" }, description: "d" } } });
    expect(paraEsquema([{ ...c!, tipo: "numero" }]).properties!.x).toEqual({ type: "number", description: "d" });
  });
  it("renomear corrige a explicação padrão e a lista de obrigatórias", () => {
    const [bloco] = paraCampos(esquema);
    const filhos = bloco!.filhos.map((f) => (f.nome === "data_fato" ? { ...f, nome: "quando" } : f));
    const e = paraEsquema([{ ...bloco!, filhos }]).properties!.processo!;
    expect(e.properties!.quando__explicacao!.description).toBe("De onde saiu o valor de quando.");
    expect(paraEsquema([], deFora).required).toEqual([]);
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
