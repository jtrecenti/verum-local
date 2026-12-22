import type { APIRequestContext, Locator, Page, Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { comExemplos, exemplo, expect, fila, test } from "./base";

// Nada do que a pessoa digitou pode se perder: nem com o servidor lento, nem com clique errado.

async function abrirRevisao(page: Page, request: APIRequestContext, n: number) {
  const tema = await comExemplos(request);
  const { itens } = await (await request.get(`/api/documentos?tema_id=${tema}&por_pagina=100`)).json();
  const doc = itens.find((d: { nome: string }) => d.nome.includes(`-0${n}`));
  await page.goto(`/temas/${tema}/revisao/${doc.id}`);
  await expect(page.getByTestId("progresso")).toBeVisible();
  return { tema, doc, itens };
}
const linha = (page: Page, caminho: string) => page.locator(`[data-caminho="${caminho}"]`);
const marcado = (l: Locator, nome: string) => expect(l.getByRole("button", { name: nome, exact: true })).toHaveAttribute("aria-pressed", "true");

test("a correção sobrevive à troca de incorreto para parcial e à tecla repetida", async ({ page, request }) => {
  await abrirRevisao(page, request, 1);
  const l = linha(page, "processo.comarca");
  await l.getByRole("button", { name: "Incorreto" }).click();
  await l.getByLabel("Valor certo").fill("Vila Nova");
  await l.getByLabel("Valor certo").press("Enter");
  await l.getByRole("button", { name: "Parcial" }).click();
  await marcado(l, "Parcial");
  await expect(l.getByLabel("Valor certo")).toHaveValue("Vila Nova");
  await l.locator("p").first().click();
  await page.keyboard.press("p");
  await page.reload();
  await marcado(l, "Parcial");
  await expect(l.getByLabel("Valor certo")).toHaveValue("Vila Nova");
});

test("servidor lento não tira o campo de correção da mão de quem digita", async ({ page, request }) => {
  await abrirRevisao(page, request, 2);
  // a releitura do primeiro clique chega com o segundo ainda sendo gravado, e não sabe dele
  const atrasar = (ms: number) => async (r: Route) => { const resposta = await r.fetch(); await new Promise((ok) => setTimeout(ok, ms)); await r.fulfill({ response: resposta }).catch(() => {}); };
  await page.route("**/revisao", atrasar(400));
  await page.route("**/avaliacoes", atrasar(1200));
  const [a, b] = [linha(page, "processo.comarca"), linha(page, "vitimas[0].nome")];
  await a.getByRole("button", { name: "Correto", exact: true }).click();
  await page.waitForRequest("**/revisao");
  await b.getByRole("button", { name: "Incorreto" }).click();
  const campo = b.getByLabel("Valor certo");
  await campo.fill("Nome cer");
  for (let i = 0; i < 10; i++) { await expect(campo).toHaveValue("Nome cer", { timeout: 50 }); await page.waitForTimeout(150); }
  await campo.pressSequentially("to");
  await campo.press("Enter");
  await expect(page.getByTestId("progresso")).toHaveText(/^2 de/);
  await page.waitForResponse("**/revisao");
  await page.unrouteAll({ behavior: "wait" });
  await page.reload();
  await expect(b.getByLabel("Valor certo")).toHaveValue("Nome certo");
});

test("correção recusada fica no campo, com o motivo ao lado", async ({ page, request }) => {
  await abrirRevisao(page, request, 5);
  const l = linha(page, "vitimas[0].idade");
  await l.getByRole("button", { name: "Incorreto" }).click();
  await l.getByLabel("Valor certo").fill("uns trinta");
  await l.getByLabel("Valor certo").press("Enter");
  await expect(l.getByRole("alert")).toContainText("Não foi gravado");
  await expect(l.getByLabel("Valor certo")).toHaveValue("uns trinta");
  await l.getByLabel("Valor certo").fill("30");
  await l.getByLabel("Valor certo").press("Enter");
  await expect(l.getByRole("alert")).toHaveCount(0);
  await page.reload();
  await expect(l.getByLabel("Valor certo")).toHaveValue("30");
});

test("segurar a tecla C não aprova o documento inteiro", async ({ page, request }) => {
  const { itens, tema } = await abrirRevisao(page, request, 4);
  await page.goto(`/temas/${tema}/revisao/${itens.find((d: { nome: string }) => d.nome.includes("-04")).id}`);
  await expect(page.getByTestId("progresso")).toHaveText(/^0 de/);
  for (let i = 0; i < 6; i++) await page.keyboard.down("c"); // do segundo em diante, o navegador diz que é repetição
  await page.keyboard.up("c");
  await expect(page.getByTestId("progresso")).toHaveText(/^1 de/);
});

test("queda do servidor não apaga a tela, e ela volta sozinha", async ({ page, request }) => {
  await abrirRevisao(page, request, 3);
  await page.route("**/api/**", (r) => r.abort());
  const l = linha(page, "processo.comarca");
  await l.getByRole("button", { name: "Parcial" }).click();
  await expect(page.getByText("O Verum não está respondendo", { exact: true })).toBeVisible();
  await expect(l.getByRole("alert")).toContainText("Não foi gravado");
  await expect(page.getByTestId("progresso")).toBeVisible();
  await page.unroute("**/api/**");
  await expect(page.getByText("O Verum não está respondendo", { exact: true })).toHaveCount(0);
});

test("sem internet, a revisão continua sendo gravada", async ({ page, request, context }) => {
  const { doc } = await abrirRevisao(page, request, 5);
  // o Chrome bloquearia até o localhost; o que interessa é o aviso de "offline" que a página recebe
  await page.evaluate(() => { Object.defineProperty(navigator, "onLine", { get: () => false }); window.dispatchEvent(new Event("offline")); });
  const l = linha(page, "processo.comarca");
  await l.getByRole("button", { name: "Parcial" }).click();
  await expect.poll(async () => {
    const r = await (await request.get(`/api/documentos/${doc.id}/revisao`)).json();
    return r.variaveis.find((v: { caminho: string }) => v.caminho === "processo.comarca").avaliacao?.resultado;
  }, { timeout: 5000 }).toBe("parcial");
  await context.setOffline(false);
});

test("correção recusada depois de sair da tela não some calada", async ({ page, request }) => {
  await abrirRevisao(page, request, 1);
  const l = linha(page, "vitimas[0].idade");
  await l.getByRole("button", { name: "Incorreto" }).click();
  await page.route("**/avaliacoes", async (r) => { await new Promise((ok) => setTimeout(ok, 800)); await r.continue(); });
  await l.getByLabel("Valor certo").fill("34 ou 35");
  await page.getByRole("link", { name: "Documentos" }).first().click();
  await expect(page.getByText("Uma avaliação não foi gravada")).toBeVisible();
  await page.getByRole("link", { name: "Voltar ao documento" }).click();
  await expect(l.getByLabel("Valor certo")).toHaveValue("34 ou 35");
  await expect(l.getByRole("alert")).toContainText("Não foi gravado");
});

test("fechar 'Montar com IA' antes da resposta não troca o dicionário", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Proposta tardia", modelo_pronto: "homicidio" } })).json();
  await page.route("**/dicionarios/gerar", async (r) => { await new Promise((ok) => setTimeout(ok, 1000)); await r.fulfill({ json: { esquema: { type: "object", properties: { intruso: { type: "string" } } } } }).catch(() => {}); });
  await page.goto(`/temas/${id}/dicionario`);
  await page.getByRole("button", { name: "Montar com IA" }).click();
  await page.getByLabel("O que você quer estudar?").fill("Sentenças de homicídio");
  await page.getByRole("button", { name: "Propor dicionário" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancelar" }).click();
  await page.locator('[value="comarca"]').fill("foro");
  await page.waitForTimeout(1500);
  await expect(page.locator('[value="foro"]')).toHaveCount(1);
  await expect(page.locator('[value="intruso"]')).toHaveCount(0);
});

test("dicionário: sair com alterações pergunta antes, excluir tem volta", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Sem perder", modelo_pronto: "homicidio" } })).json();
  await page.goto(`/temas/${id}/dicionario`);
  await expect(page.getByText(/^As variáveis que o modelo preenche.*Versão 1/)).toBeVisible();
  const comarca = page.getByRole("textbox", { name: "Nome da variável" }).and(page.locator('[value="comarca"]'));
  await page.getByRole("button", { name: "Excluir comarca" }).click();
  await expect(comarca).toHaveCount(0);
  await page.getByRole("button", { name: "Desfazer" }).click();
  await expect(comarca).toHaveCount(1);
  await expect(page.getByText("alterações não salvas")).toHaveCount(0);

  await comarca.fill("foro");
  await page.getByRole("link", { name: "Documentos" }).click();
  const d = page.getByRole("dialog", { name: "Há alterações não salvas" });
  await d.getByRole("button", { name: "Continuar editando" }).click();
  await expect(page).toHaveURL(/dicionario$/);
  await page.getByRole("button", { name: /^Versões/ }).click();
  await page.getByRole("button", { name: "Abrir no editor" }).click();
  await expect(d).toContainText("Abrir a versão 1 descarta");
  await d.getByRole("button", { name: "Continuar editando" }).click();
  await expect(page.locator('[value="foro"]')).toHaveCount(1);
  await page.getByRole("link", { name: "Documentos" }).click();
  await d.getByRole("button", { name: "Descartar" }).click();
  await expect(page).toHaveURL(/documentos$/);
});

test("dicionário: o erro escondido num bloco recolhido aparece", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Recolhido", modelo_pronto: "homicidio" } })).json();
  await page.goto(`/temas/${id}/dicionario`);
  await page.locator('[value="comarca"]').fill("");
  await page.getByRole("button", { name: "Recolher bloco processo" }).click();
  await expect(page.locator('[value="data_fato"]')).toHaveCount(0);
  await page.getByRole("button", { name: "Salvar versão" }).click();
  await expect(page.getByText("Dê um nome.")).toBeInViewport();
  await expect(page.locator('[aria-invalid="true"]')).toBeFocused();
});

test("clicar fora de um formulário não o fecha", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Fora" } })).json();
  await page.goto(`/temas/${id}/regras`);
  await page.getByRole("button", { name: "Nova regra" }).click();
  await page.getByLabel("Nome", { exact: true }).fill("Minha regra");
  await page.mouse.click(5, 400);
  await expect(page.getByLabel("Nome", { exact: true })).toHaveValue("Minha regra");
});

test("teto e preço aceitam número brasileiro e recusam o que não entendem", async ({ page, request }) => {
  await page.goto("/configuracoes");
  const teto = page.getByLabel("Teto mensal (US$)");
  const salvar = page.getByRole("button", { name: "Salvar limites" });
  await teto.fill("1.000,50"); await salvar.click();
  await expect(page.getByLabel("Limites").getByText("Salvo")).toBeVisible();
  expect((await (await request.get("/api/configuracoes")).json()).preferencias.teto_mensal_usd).toBe(1000.5);
  await teto.fill("cem");
  await expect(page.getByLabel("Limites").getByText("Salvo")).toHaveCount(0);
  await salvar.click();
  await expect(page.getByText("Não entendi o teto.")).toBeVisible();
  await teto.fill("0"); await salvar.click();
  await expect(page.getByLabel("Limites").getByText("Salvo")).toBeVisible();
});

test("regra com erro não vira 'nenhuma contradição'", async ({ page, request }) => {
  const tema = await comExemplos(request);
  for (const r of await (await request.get(`/api/temas/${tema}/regras`)).json()) await request.put(`/api/regras/${r.id}`, { data: { ...r, ativa: false } });
  const nova = await (await request.post(`/api/temas/${tema}/regras`, { data: { nome: "Quebrada", descricao: "", codigo: "def verificar(doc):\n    return doc['nao_existe']['x']", ativa: true } })).json();
  await page.goto(`/temas/${tema}/regras`);
  await expect(page.getByText("1 regra não rodou")).toBeVisible();
  await expect(page.getByText("Nenhuma contradição")).toHaveCount(0);
  await request.delete(`/api/regras/${nova.id}`);
  for (const r of await (await request.get(`/api/temas/${tema}/regras`)).json()) await request.put(`/api/regras/${r.id}`, { data: { ...r, ativa: true } });
});

test("documentos marcados em várias páginas, e a última página que esvazia", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Muitos" } })).json();
  const pdf = readFileSync(exemplo(1));
  for (let i = 1; i <= 52; i++) {
    const r = await request.post("/api/documentos", { multipart: { tema_id: String(id), arquivos: { name: `d${String(i).padStart(2, "0")}.pdf`, mimeType: "application/pdf", buffer: Buffer.concat([pdf, Buffer.from(`\n%${i}\n`)]) } } });
    expect(r.ok()).toBe(true);
  }
  await fila(request);
  await page.goto(`/temas/${id}/documentos`);
  await expect(page.getByText("Página 1 de 2")).toBeVisible();
  await page.getByRole("checkbox", { name: /^Marcar d/ }).first().check();
  await page.getByRole("button", { name: "Próxima" }).click();
  await expect(page.getByRole("row")).toHaveCount(3);
  await page.getByLabel("Marcar todos desta página").check();
  await page.getByRole("button", { name: "Excluir (3)" }).click();
  await expect(page.getByRole("dialog")).toContainText("Excluir 3 documentos?");
  await page.getByRole("dialog").getByRole("button", { name: "Excluir" }).click();
  await expect(page.getByRole("row")).toHaveCount(50); // 49 e o cabeçalho, já na primeira página
  await page.goto("/temas/99999/documentos");
  await expect(page.getByText("Este tema não existe")).toBeVisible();
});
