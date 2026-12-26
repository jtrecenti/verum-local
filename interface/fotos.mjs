// Refaz as imagens da documentação. Use um Verum descartável, sem chave de verdade:
//   scripts/servidor-de-teste.sh 8396 &   e depois   (cd interface && npm run fotos)
import { chromium } from "@playwright/test";

const base = process.env.VERUM_URL ?? "http://localhost:8396";
const destino = new URL("../docs/imagens/", import.meta.url).pathname;
const api = async (metodo, caminho, corpo) => {
  const r = await fetch(`${base}/api${caminho}`, { method: metodo, headers: { "content-type": "application/json" }, body: corpo && JSON.stringify(corpo) });
  if (!r.ok) throw new Error(`${caminho}: ${await r.text()}`);
  return r.json().catch(() => null);
};
const parada = async () => { while (!(await api("GET", "/fila")).parada) await new Promise((ok) => setTimeout(ok, 300)); };

const { tema_id: t } = await api("POST", "/exemplos");
await api("POST", "/lotes", { tema_id: t, provedor: "demo", modelo: "demonstracao" });
await parada();
const { itens } = await api("GET", `/documentos?tema_id=${t}`);
const doc = (n) => itens.find((d) => d.nome.includes(`-0${n}`));
for (const n of [1, 2, 4]) {
  const x = doc(n).extracao.id;
  if (n === 2) await api("PUT", `/extracoes/${x}/avaliacoes`, [{ caminho: "acusados[0].relacao_com_vitima", resultado: "parcial", valor_corrigido: "ex-marido", tem_correcao: true }]);
  if (n !== 4) await api("PUT", `/extracoes/${x}/avaliacoes`, [{ caminho: "processo.comarca", resultado: n === 1 ? "parcial" : "incorreto" }]);
  await api("POST", `/extracoes/${x}/aprovar-restantes`);
}

const navegador = await chromium.launch();
const p = await navegador.newPage({ viewport: { width: 1366, height: 820 }, deviceScaleFactor: 1.5, locale: "pt-BR" });
const foto = async (nome, caminho, antes) => {
  await p.goto(base + caminho); await p.waitForLoadState("networkidle");
  await antes?.(); await p.waitForTimeout(400);
  await p.screenshot({ path: `${destino}${nome}.png` });
};
await foto("painel", `/temas/${t}`);
await foto("documentos", `/temas/${t}/documentos`);
await foto("dicionario", `/temas/${t}/dicionario`, () => p.getByRole("button", { name: /^Abrir/ }).nth(1).click());
await foto("revisao", `/temas/${t}/revisao/${doc(3).id}`, () => p.getByText("Desclassificação", { exact: true }).click());
await foto("inconsistencias", `/temas/${t}/regras`);
await foto("configuracoes", "/configuracoes");
await foto("armazenamento", "/configuracoes", () => p.getByRole("region", { name: "Armazenamento" }).scrollIntoViewIfNeeded());
await foto("tutorial", `/temas/${t}/documentos`, async () => { await p.getByRole("button", { name: "Tutorial desta tela" }).click(); for (let i = 0; i < 2; i++) await p.getByRole("button", { name: "Próximo" }).click(); });
await navegador.close();
