import { createServer } from "node:http";
import { comExemplos, expect, test } from "./base";
import { PASSEIOS } from "../src/lib/passeio";

test("o tutorial de cada tela destaca uma parte por vez", async ({ page, request }) => {
  const t = await comExemplos(request);
  const telas = { painel: `/temas/${t}`, dicionario: `/temas/${t}/dicionario`, documentos: `/temas/${t}/documentos`, revisao: `/temas/${t}/revisao`, regras: `/temas/${t}/regras`, exportar: `/temas/${t}/exportar`, configuracoes: "/configuracoes", ajuda: "/ajuda" };
  for (const [nome, rota] of Object.entries(telas)) await test.step(nome, async () => {
    await page.goto(rota);
    await page.waitForLoadState("networkidle");
    const botao = page.getByRole("button", { name: "Tutorial desta tela" });
    await botao.click();
    const d = page.getByTestId("passeio");
    const passos = PASSEIOS[nome]!;
    for (const [i, p] of passos.entries()) {
      await expect(d.getByRole("heading", { name: p.titulo, exact: true })).toBeVisible();
      await expect(d.getByText(`${i + 1} de ${passos.length}`)).toBeVisible(); // com os exemplos, nenhum passo some
      const [luz, alvo] = [page.getByTestId("passeio-luz"), page.locator(`[data-passeio="${p.alvo}"]`)];
      // a luz está em cima do alvo, e o cartão inteiro na tela
      await expect.poll(async () => {
        const [a, b] = [(await luz.boundingBox())!, (await alvo.boundingBox())!];
        return Math.abs(a.x + 6 - Math.max(b.x, 10)) < 3 && Math.abs(a.y + 6 - Math.max(b.y, 10)) < 3;
      }, { message: `${nome}: ${p.titulo}` }).toBe(true);
      await expect(d.getByRole("button", { name: /Próximo|Concluir/ })).toBeInViewport({ ratio: 1 });
      await d.getByRole("button", { name: /Próximo|Concluir/ }).click();
    }
    await expect(d).toHaveCount(0);
    await expect(botao).toBeFocused();
  });
});

test("o tutorial funciona pelo teclado e não mexe na tela de trás", async ({ page, request }) => {
  const t = await comExemplos(request);
  await page.goto(`/temas/${t}/revisao`);
  const antes = await page.getByTestId("progresso").innerText(); // outro teste pode ter revisado parte
  await page.getByRole("button", { name: "Tutorial desta tela" }).click();
  const d = page.getByTestId("passeio");
  await page.keyboard.press("c"); // na revisão, C aprova
  await page.keyboard.press("ArrowRight");
  await expect(d.getByText("2 de 6")).toBeVisible();
  await page.keyboard.press("ArrowLeft");
  await expect(d.getByText("1 de 6")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(d).toHaveCount(0);
  await expect(page.getByTestId("progresso")).toHaveText(antes);
  await page.reload();
  await expect(page.getByTestId("progresso")).toHaveText(antes);
});

test("o tutorial cabe no celular", async ({ page, request }) => {
  const t = await comExemplos(request);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/temas/${t}/documentos`);
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", { name: "Tutorial desta tela" }).click();
  for (let i = 0; i < 5; i++) {
    const b = page.getByTestId("passeio").getByRole("button", { name: /Próximo|Concluir/ });
    await expect(b).toBeInViewport({ ratio: 1 });
    await b.click();
  }
  await expect(page.getByTestId("passeio")).toHaveCount(0);
});

test("modelo novo aparece com o preço, sem ninguém digitar", async ({ page }) => {
  const s = createServer((_q, r) => r.end(JSON.stringify({ google: { models: { "gemini-novinho": { cost: { input: 1.5, output: 7.5 }, limit: { context: 1_000_000, output: 60_000 } } } }, openai: { models: {} }, anthropic: { models: {} } })));
  await new Promise<void>((ok) => s.listen(8395, "0.0.0.0", ok)); // endereço dado em servidor-de-teste.sh
  try {
    await page.goto("/configuracoes");
    const gemini = page.locator('[data-provedor="gemini"]');
    await gemini.getByRole("button", { name: "Configurar" }).click();
    await gemini.getByLabel("Chave de API").fill("mentira-0123456789-ABCD");
    await gemini.getByRole("button", { name: "Guardar e testar" }).click();
    await expect(gemini.getByText("Chave terminada em ABCD")).toBeVisible();
    await page.getByLabel("Provedor").selectOption("gemini");
    const campo = page.getByLabel("Modelo", { exact: true });
    await campo.fill("");
    await campo.pressSequentially("gemini novinho"); // com espaço, como se fala
    await expect(campo).toHaveValue("gemini-novinho");
    await expect(page.getByText("US$ 1,50 de entrada e US$ 7,50 de saída")).toBeVisible();
    await expect(page.getByText("tabela pública models.dev")).toBeVisible();
    await gemini.getByRole("button", { name: "Apagar" }).click();
    await expect(gemini.getByText("Sem chave")).toBeVisible();
  } finally { s.close(); }
});
