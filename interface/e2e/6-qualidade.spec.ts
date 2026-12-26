import AxeBuilder from "@axe-core/playwright";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { comExemplos, expect, test } from "./base";

const TELAS = (t: number) => [`/temas/${t}`, `/temas/${t}/dicionario`, `/temas/${t}/documentos`, `/temas/${t}/revisao`, `/temas/${t}/regras`, `/temas/${t}/exportar`, "/configuracoes", "/ajuda"];

test("acessibilidade de todas as telas (WCAG 2.1 AA)", async ({ page, request }) => {
  const tema = await comExemplos(request);
  for (const tela of TELAS(tema)) {
    await page.goto(tela);
    await page.waitForLoadState("networkidle");
    const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect.soft(violations.map((v) => `${tela} ${v.id}: ${v.nodes[0]?.target} ${v.nodes[0]?.failureSummary}`)).toEqual([]);
    await page.getByRole("button", { name: "Tutorial desta tela" }).click();
    await page.waitForTimeout(300);
    const aberto = await new AxeBuilder({ page }).include('[data-testid="passeio"]').withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect.soft(aberto.violations.map((v) => `tutorial em ${tela} ${v.id}: ${v.nodes[0]?.failureSummary}`)).toEqual([]);
  }
});

test("cabe no celular", async ({ page, request }) => {
  const tema = await comExemplos(request);
  await page.setViewportSize({ width: 390, height: 844 });
  for (const tela of TELAS(tema)) {
    await page.goto(tela);
    await page.waitForLoadState("networkidle");
    expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), tela).toBeLessThanOrEqual(0);
  }
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("link", { name: "Documentos" }).click();
  await expect(page.getByRole("heading", { name: "Documentos" })).toBeVisible();
});

test("outro site aberto no navegador não alcança o Verum", async ({ page, request, baseURL }) => {
  const antes = (await (await request.get("/api/temas")).json()).length;
  const s = createServer((_q, r) => r.writeHead(200, { "content-type": "text/html" }).end("<h1>site malvado</h1>"));
  await new Promise<void>((ok) => s.listen(0, "127.0.0.1", ok));
  await page.goto(`http://127.0.0.1:${(s.address() as AddressInfo).port}/`);
  const r = await page.evaluate(async (alvo) => {
    const tentar = async (o: RequestInit) => { try { const x = await fetch(`${alvo}/api/temas`, o); return x.type === "opaque" ? "opaco" : String(x.status); } catch { return "barrado"; } };
    return [await tentar({}), await tentar({ method: "POST", mode: "no-cors", headers: { "content-type": "text/plain" }, body: '{"nome":"invadido"}' })];
  }, baseURL!);
  s.close();
  expect(r[0]).toBe("barrado");
  expect((await (await request.get("/api/temas")).json()).length).toBe(antes);
});
