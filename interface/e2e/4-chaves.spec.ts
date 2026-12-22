import { readFileSync } from "node:fs";
import { exemplo, expect, type Falso, fila, modeloFalso, test } from "./base";

let falso: Falso;
test.beforeAll(async () => { falso = await modeloFalso(); });
test.afterAll(() => falso.fechar());

test("a chave digitada não aparece em lugar nenhum", async ({ page, request }) => {
  await page.goto("/configuracoes");
  const openai = page.locator('[data-provedor="openai"]');
  await openai.getByRole("button", { name: "Configurar" }).click();
  await openai.getByLabel("Chave de API").fill("sk-mentira-0123456789-WXYZ");
  await openai.getByRole("button", { name: "Guardar e testar" }).click();
  await expect(openai.getByText("Chave terminada em WXYZ")).toBeVisible();
  await expect(openai.getByText(/recusou a chave|Não consegui falar/)).toBeVisible({ timeout: 40_000 });
  expect(await page.content()).not.toContain("sk-mentira");
  expect(await (await request.get("/api/configuracoes")).text()).not.toContain("sk-mentira");
  await openai.getByRole("button", { name: "Apagar" }).click();
  await expect(openai.getByText("Sem chave")).toBeVisible();
});

test("modelo na própria máquina, do endereço ao dado extraído", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Local" } })).json();
  await request.post(`/api/temas/${id}/dicionarios`, { data: { esquema: { type: "object", properties: { caso: { type: "object", properties: { cidade: { type: "string", title: "Cidade" }, anos: { type: "integer" } } } } } } });
  await request.post("/api/documentos", { multipart: { tema_id: id, arquivos: { name: "a.pdf", mimeType: "application/pdf", buffer: readFileSync(exemplo(1)) } } });
  await fila(request);

  await page.goto("/configuracoes");
  const local = page.locator('[data-provedor="compativel"]');
  await local.getByRole("button", { name: "Configurar" }).click();
  await local.getByLabel("Endereço").fill(falso.url);
  await local.getByRole("button", { name: "Guardar e testar" }).click();
  await expect(local.getByText("1 modelo disponível")).toBeVisible();
  await page.getByLabel("Provedor").selectOption("compativel");
  await page.getByLabel("Modelo", { exact: true }).fill("modelo-local");
  await page.getByRole("button", { name: "Salvar modelo" }).click();
  await expect(page.getByText("Salvo", { exact: true })).toBeVisible();

  await test.step("erro do provedor chega à tela em português", async () => {
    falso.responder(401, "bad key");
    await page.goto(`/temas/${id}/documentos`);
    await page.getByRole("button", { name: "Extrair dados" }).click();
    await expect(page.getByRole("dialog").getByText("Não sei o preço deste modelo")).toBeVisible();
    await page.getByRole("button", { name: "Extrair 1 documento" }).click();
    await expect(page.getByText(/recusou a chave de API/)).toBeVisible();
    await expect(page.getByText("Com erro", { exact: true })).toBeVisible();
  });

  await test.step("depois de arrumar, funciona", async () => {
    falso.responder(200, { caso: { cidade: "Serra Clara", anos: "14 anos" } });
    await page.getByRole("button", { name: "Extrair dados" }).click();
    await page.getByRole("button", { name: "Extrair 1 documento" }).click();
    await expect(page.getByText("Falta revisar", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "a.pdf" }).click();
    await expect(page.locator('[data-caminho="caso.cidade"]')).toContainText("Serra Clara");
    await expect(page.locator('[data-caminho="caso.anos"]')).toContainText("14");
    expect(falso.pedidos.at(-1)).toContain("Anselmo Rocha Prado");
  });
});
