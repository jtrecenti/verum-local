import { describe, expect, it } from "vitest";
import { lugarDoCartao, PASSEIOS, passeioDe } from "./passeio";

const tela = { w: 1366, h: 820 }, cartao = { w: 360, h: 200 };
const cobre = (a: { x: number; y: number; w: number; h: number }, p: { x: number; y: number }) =>
  p.x < a.x + a.w && p.x + cartao.w > a.x && p.y < a.y + a.h && p.y + cartao.h > a.y;

describe("tutorial", () => {
  it("cada endereço abre o tutorial da sua tela", () => {
    expect(passeioDe("/")).toBe("inicio");
    expect(passeioDe("/temas/3")).toBe("painel");
    expect(passeioDe("/temas/3/revisao/abc")).toBe("revisao");
    expect(passeioDe("/configuracoes")).toBe("configuracoes");
    for (const nada of ["/inicio", "/nao-existe", "/temas/3/constructor", "/toString"]) expect(passeioDe(nada)).toBeNull();
  });

  it("o cartão não cobre o que está em destaque e fica dentro da tela", () => {
    for (const a of [{ x: 0, y: 0, w: 200, h: 40 }, { x: 1300, y: 770, w: 40, h: 40 }, { x: 240, y: 10, w: 1100, h: 560 }, { x: 260, y: 60, w: 520, h: 740 }, { x: 800, y: 60, w: 540, h: 740 }]) {
      const p = lugarDoCartao(a, cartao, tela);
      expect(cobre(a, p), JSON.stringify(a)).toBe(false);
      expect(p.x >= 0 && p.y >= 0 && p.x + cartao.w <= tela.w && p.y + cartao.h <= tela.h).toBe(true);
    }
  });

  it("alvo do tamanho da tela: o cartão continua visível", () => {
    const p = lugarDoCartao({ x: 0, y: 0, w: 1366, h: 820 }, cartao, tela);
    expect(p.y + cartao.h).toBeLessThanOrEqual(tela.h);
  });

  it("todo passo tem texto curto", () => {
    for (const passos of Object.values(PASSEIOS)) for (const p of passos) expect(p.titulo && p.texto.length <= 190, p.titulo).toBeTruthy();
  });
});
