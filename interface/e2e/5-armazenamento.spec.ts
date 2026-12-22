import { comExemplos, expect, test } from "./base";

test("baixar a cópia, perder tudo e restaurar", async ({ page, request }) => {
  const tema = await comExemplos(request);
  const retrato = async () => (await request.get(`/api/documentos?tema_id=${tema}&por_pagina=100`)).json();
  const antes = await retrato();
  expect(antes.total).toBe(5);

  await page.goto("/configuracoes");
  const baixado = page.waitForEvent("download");
  await page.getByRole("link", { name: "Baixar cópia completa" }).click();
  const zip = await (await baixado).path();

  await page.getByRole("listitem").filter({ has: page.getByLabel("Nome do tema Exemplo: homicídios fictícios") }).getByRole("button", { name: "Excluir" }).click();
  await expect(page.getByRole("button", { name: "Excluir tema" })).toBeDisabled();
  await page.getByLabel(/Para confirmar/).fill("Exemplo: homicídios fictícios");
  await page.getByRole("button", { name: "Excluir tema" }).click();
  await expect(page.getByLabel("Nome do tema Exemplo: homicídios fictícios")).toHaveCount(0);

  await page.getByLabel("Restaurar de um arquivo").setInputFiles({ name: "foto.zip", mimeType: "application/zip", buffer: Buffer.from("não é zip") });
  await page.getByRole("button", { name: "Trocar os dados" }).click();
  await expect(page.getByText("não é uma cópia de segurança do Verum")).toBeVisible();

  await page.getByLabel("Restaurar de um arquivo").setInputFiles(zip);
  await page.getByRole("button", { name: "Trocar os dados" }).click();
  await expect(page.getByText("Cópia restaurada")).toBeVisible();
  await expect(page.getByLabel("Nome do tema Exemplo: homicídios fictícios")).toBeVisible();
  expect(await retrato()).toEqual(antes);
});
