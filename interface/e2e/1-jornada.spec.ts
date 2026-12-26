import { readFile } from "node:fs/promises";
import { expect, test } from "./base";

// A primeira vez de alguém, do zero à planilha, sem chave nenhuma.
test("da primeira abertura à planilha", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "De PDF a planilha, no seu computador" })).toBeVisible();

  await test.step("o tutorial da tela inicial", async () => {
    await page.getByRole("button", { name: "Tutorial desta tela" }).click();
    const d = page.getByTestId("passeio");
    await expect(d.getByRole("heading", { name: "Boas-vindas ao Verum AI" })).toBeVisible();
    for (let i = 1; i < 5; i++) { await d.getByRole("button", { name: "Próximo" }).click(); await expect(d.getByText(`${i + 1} de 5`)).toBeVisible(); await expect(page.getByTestId("passeio-luz")).toBeVisible(); }
    await d.getByRole("button", { name: "Concluir" }).click();
    await expect(d).toHaveCount(0);
  });
  await page.getByRole("button", { name: "Carregar exemplos" }).click();

  await test.step("extrair", async () => {
    await expect(page.getByRole("row", { name: /processo-ficticio-04-digitalizado.*digitalizado/ })).toBeVisible();
    await expect(page.getByText("Pronto para extrair", { exact: true })).toHaveCount(5, { timeout: 40_000 });
    await page.getByRole("button", { name: "Extrair dados" }).click();
    const d = page.getByRole("dialog");
    await expect(d.getByText("Não é IA")).toBeVisible();
    await expect(d.getByTestId("custo")).toHaveText("US$ 0");
    await d.getByRole("button", { name: "Extrair 5 documentos" }).click();
    await expect(page.getByText("Processado", { exact: true })).toHaveCount(5);
  });

  await test.step("revisar com a página ao lado", async () => {
    await page.getByRole("link", { name: "processo-ficticio-03.pdf" }).click();
    await expect(page.getByRole("img", { name: "Página 1 do documento" })).toBeVisible();
    await page.getByText("25/07/2022", { exact: true }).click();
    const marca = page.getByTestId("trecho-marcado");
    await expect(marca).toBeVisible();
    const [m, img] = [(await marca.boundingBox())!, (await page.getByRole("img", { name: "Página 1 do documento" }).boundingBox())!];
    expect(m.y).toBeGreaterThan(img.y);
    expect(m.y).toBeLessThan(img.y + img.height / 2);

    // a decisão está na página 3: clicar nela leva até lá
    await page.getByText("Desclassificação", { exact: true }).click();
    await expect(page.getByRole("spinbutton", { name: "Número da página" })).toHaveValue("3");

    const comarca = page.locator('[data-caminho="processo.comarca"]');
    await comarca.getByRole("button", { name: "Incorreto" }).click();
    await comarca.getByLabel("Valor certo").fill("Serra Escura");
    await comarca.getByLabel("Valor certo").press("Enter");
    await expect(page.getByTestId("progresso")).toHaveText("1 de 24 revisadas");

    // teclado: C aprova e anda
    await page.locator('[data-caminho="vitimas[0].nome"] p').first().click();
    await page.keyboard.press("c");
    await page.keyboard.press("c");
    await expect(page.getByTestId("progresso")).toHaveText("3 de 24 revisadas");
    await expect(page.locator('[data-caminho="vitimas[0].sexo"]').getByRole("button", { name: "Correto", exact: true })).toHaveAttribute("aria-pressed", "true");

    await page.getByRole("button", { name: "Aprovar as que faltam" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Aprovar" }).click();
    await expect(page.getByTestId("progresso")).toHaveText("24 de 24 revisadas");
  });

  await test.step("sobrevive a recarregar", async () => {
    await page.reload();
    await expect(page.getByTestId("progresso")).toHaveText("24 de 24 revisadas");
    await expect(page.locator('[data-caminho="processo.comarca"]').getByLabel("Valor certo")).toHaveValue("Serra Escura");
  });

  await test.step("painel", async () => {
    await page.getByRole("link", { name: "Painel" }).click();
    await expect(page.getByText("96%")).toBeVisible(); // 23 de 24
    await expect(page.getByRole("row", { name: /^Comarca Processo/ })).toContainText("0% de 1");
  });

  await test.step("a regra acha a contradição plantada no exemplo", async () => {
    await page.getByRole("link", { name: "Inconsistências" }).click();
    await expect(page.getByText("1 possível contradição em 5 documentos")).toBeVisible();
    await expect(page.getByText("A denúncia não pode ser anterior ao crime. Diferença de 104 dias.")).toBeVisible();
  });

  await test.step("exportar", async () => {
    await page.getByRole("link", { name: "Exportar" }).click();
    let baixado = page.waitForEvent("download");
    await page.getByRole("button", { name: "Baixar arquivo" }).click();
    const xlsx = await baixado;
    expect(xlsx.suggestedFilename()).toMatch(/^verum-exemplo-homicidios-ficticios-.*\.xlsx$/);
    expect((await readFile(await xlsx.path())).subarray(0, 2).toString()).toBe("PK");

    await page.getByRole("radio", { name: /JSON/ }).check();
    await page.getByLabel("Só documentos com a revisão completa").check();
    baixado = page.waitForEvent("download");
    await page.getByRole("button", { name: "Baixar arquivo" }).click();
    const dados = JSON.parse(await readFile(await (await baixado).path(), "utf8"));
    expect(dados.documentos).toHaveLength(1);
    expect(dados.documentos[0].saida.processo.comarca).toBe("Serra Escura");
  });
});
