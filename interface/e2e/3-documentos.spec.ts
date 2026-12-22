import { readFileSync } from "node:fs";
import { basename } from "node:path";
import { expect, exemplo, fila, test } from "./base";

test("enviar, recusar, repetir, buscar e excluir", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Envios", modelo_pronto: "homicidio" } })).json();
  await page.goto(`/temas/${id}/documentos`);
  const enviar = page.getByLabel("Escolher PDFs");
  await enviar.setInputFiles([...[1, 2, 4].map((n) => ({ name: basename(exemplo(n)), mimeType: "application/pdf", buffer: readFileSync(exemplo(n)) })), { name: "planilha.pdf", mimeType: "application/pdf", buffer: Buffer.from("não sou um pdf") }]);
  await expect(page.getByText("3 documentos incluídos")).toBeVisible();
  await expect(page.getByText("planilha.pdf: O arquivo não é um PDF.")).toBeVisible();
  await enviar.setInputFiles(exemplo(1));
  await expect(page.getByText(/já está no tema/)).toBeVisible();
  await fila(request);

  await page.getByLabel("Buscar pelo nome").fill("ficticio-02");
  await expect(page.getByRole("row")).toHaveCount(2);
  await page.getByLabel("Marcar processo-ficticio-02.pdf").check();
  await page.getByRole("button", { name: "Excluir (1)" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Excluir" }).click();
  await expect(page.getByText("Nenhum documento com este filtro.")).toBeVisible();
  await page.getByLabel("Buscar pelo nome").fill("");
  await expect(page.getByRole("row")).toHaveCount(3);
});

test("arrastar e soltar", async ({ page, request }) => {
  const { id } = await (await request.post("/api/temas", { data: { nome: "Arrastar" } })).json();
  await page.goto(`/temas/${id}/documentos`);
  await expect(page.getByText("Solte os PDFs aqui")).toBeVisible();
  const dados = await page.evaluateHandle((b64) => {
    const dt = new DataTransfer();
    dt.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], "arrastado.pdf", { type: "application/pdf" }));
    return dt;
  }, readFileSync(exemplo(5)).toString("base64"));
  await page.getByText("Solte os PDFs aqui").dispatchEvent("drop", { dataTransfer: dados });
  await expect(page.getByText("arrastado.pdf")).toBeVisible();
  // sem dicionário, a tela diz o que falta em vez de falhar calada
  await page.getByRole("button", { name: "Extrair dados" }).click();
  await expect(page.getByRole("dialog").getByText(/ainda não tem dicionário|Escolha/)).toBeVisible();
});
