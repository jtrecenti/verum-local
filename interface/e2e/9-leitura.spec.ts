import { comExemplos, expect, fila, modeloFalso, test } from "./base";

test("escolher o PDF original nos digitalizados e ver isso até a revisão", async ({ page, request }) => {
  const falso = await modeloFalso();
  try {
    const tema = await comExemplos(request);
    falso.responder(200, {});
    await request.put("/api/chaves/compativel", { data: { chave: "x", url: falso.url } });
    await request.patch("/api/configuracoes", { data: { provedor: "compativel", modelo: "modelo-local", envio: "texto" } });

    await page.goto("/configuracoes");
    const leitura = page.getByRole("region", { name: "Leitura dos documentos" });
    await expect(leitura.getByRole("radio", { name: /Só o texto/ })).toBeChecked();
    await leitura.getByRole("radio", { name: /nos digitalizados/ }).check();
    await expect(leitura.getByRole("status")).toContainText("Salvo");
    await page.reload();
    await expect(leitura.getByRole("radio", { name: /nos digitalizados/ })).toBeChecked();

    await page.goto(`/temas/${tema}/documentos`);
    await page.getByRole("checkbox", { name: "Marcar todos desta página" }).check();
    await page.getByRole("button", { name: /^Extrair/ }).click();
    await expect(page.getByTestId("originais")).toHaveText("1");
    await page.getByRole("dialog").getByRole("button", { name: /Extrair 5/ }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
    await fila(request);
    expect(falso.pedidos.filter((p) => p.includes("image_url"))).toHaveLength(1);

    await page.goto(`/temas/${tema}/documentos`);
    await page.getByRole("link", { name: /04-digitalizado/ }).click();
    await expect(page.getByRole("button", { name: /modelo-local · PDF original/ })).toBeVisible();
  } finally {
    await request.patch("/api/configuracoes", { data: { provedor: "demo", modelo: "demonstracao", envio: "texto" } });
    await request.delete("/api/chaves/compativel");
    falso.fechar();
  }
});
