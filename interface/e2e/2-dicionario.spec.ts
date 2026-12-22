import { expect, test } from "./base";

test("montar o dicionário à mão, versionar e comparar", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /^(Novo tema|Criar um tema)$/ }).click();
  await page.getByLabel("Nome", { exact: true }).fill("Sentenças de saúde");
  await page.getByRole("button", { name: "Criar tema" }).click();
  await expect(page.getByRole("heading", { name: "O que você quer saber de cada documento?" })).toBeVisible();

  await page.getByRole("button", { name: "Montar à mão" }).click();
  await page.getByRole("button", { name: "Salvar versão" }).click();
  await expect(page.getByText("Dê um nome.")).toBeVisible();

  await page.getByLabel("Nome da variável").fill("Data da Decisão");
  await expect(page.getByLabel("Nome da variável")).toHaveValue("data_da_decisao");
  await page.getByLabel("Instrução para o modelo").fill("Data em que o juiz decidiu.");
  await page.getByLabel(/Pedir a página e o trecho/).check();
  await page.getByRole("button", { name: "Variável" }).click();
  const nova = page.getByLabel("Nome da variável").last();
  await nova.fill("resultado");
  await page.getByLabel("Tipo de resultado").selectOption("categoria");
  await page.getByLabel("Categorias").fill("Procedente\nImprocedente");
  await page.getByRole("button", { name: "Salvar versão" }).click();
  await page.getByLabel("O que mudou?").fill("primeira");
  await page.getByRole("button", { name: "Salvar", exact: true }).click();
  await expect(page.getByText("Versão 1 · 2 variáveis")).toBeVisible();

  await page.reload();
  await page.getByRole("button", { name: "Abrir resultado" }).click();
  await page.getByLabel("Categorias").fill("Procedente\nImprocedente\nSem informação");
  await expect(page.getByText("alterações não salvas")).toBeVisible();
  await page.getByRole("button", { name: "Salvar versão" }).click();
  await page.getByRole("button", { name: "Salvar", exact: true }).click();
  await expect(page.getByText("Versão 2 · 2 variáveis")).toBeVisible();

  await page.getByRole("button", { name: "Versões (2)" }).click();
  await page.getByRole("button", { name: "O que mudou" }).click();
  await expect(page.getByRole("dialog").getByText("dados_gerais.resultado")).toBeVisible();
  await page.getByRole("button", { name: "Ativar" }).click();
  await expect(page.getByRole("dialog").getByRole("listitem").filter({ hasText: "Versão 1" })).toContainText("ativa");
});

test("colar um dicionário de fora", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Novo tema" }).click();
  await page.getByLabel("Nome", { exact: true }).fill("Importado");
  await page.getByRole("button", { name: "Criar tema" }).click();
  await page.getByRole("button", { name: "JSON" }).click();
  const editor = page.getByLabel("JSON do dicionário");
  await editor.fill("{ isto não é json");
  await page.getByRole("button", { name: "Usar este dicionário" }).click();
  await expect(page.getByText("Não é um JSON válido")).toBeVisible();
  await editor.fill(JSON.stringify({ type: "object", properties: { "Nome Ruim": { type: "string" } } }));
  await page.getByRole("button", { name: "Usar este dicionário" }).click();
  await expect(page.getByText("nome inválido")).toBeVisible();
  await editor.fill(JSON.stringify({ type: "object", properties: { partes: { type: "array", items: { type: "object", properties: { nome: { type: "string" }, idade: { type: ["integer", "null"] } } } } } }));
  await page.getByRole("button", { name: "Usar este dicionário" }).click();
  await expect(page.getByLabel("Nome da lista")).toHaveValue("partes");
  await expect(page.getByLabel("Tipo de idade")).toHaveValue("inteiro");
});
