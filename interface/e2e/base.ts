import { type APIRequestContext, test as original, expect, type Page } from "@playwright/test";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { fileURLToPath } from "node:url";

/** Qualquer erro de JavaScript na página reprova o teste, mesmo que a tela pareça certa. */
export const test = original.extend<{ page: Page }>({
  page: async ({ page }, usar) => {
    const erros: string[] = [];
    page.on("pageerror", (e) => erros.push(e.message));
    page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|blocked by CORS policy/.test(m.text())) erros.push(m.text()); });
    await usar(page);
    expect(erros).toEqual([]);
  },
});
export { expect };

export const exemplo = (n: number) =>
  fileURLToPath(new URL(`../../servidor/verum/exemplos/processo-ficticio-0${n}${n === 4 ? "-digitalizado" : ""}.pdf`, import.meta.url));

export async function fila(api: APIRequestContext) {
  await expect.poll(async () => (await (await api.get("/api/fila")).json()).parada, { timeout: 60_000 }).toBe(true);
}

/** Tema com os cinco exemplos já extraídos. Pode ser chamado por qualquer teste. */
export async function comExemplos(api: APIRequestContext): Promise<number> {
  const { tema_id } = await (await api.post("/api/exemplos")).json();
  await api.post("/api/lotes", { data: { tema_id, provedor: "demo", modelo: "demonstracao" } });
  await fila(api);
  return tema_id;
}

export type Falso = { url: string; responder: (codigo: number, corpo: unknown) => void; pedidos: string[]; fechar: () => void };

/** Um servidor que fala a API da OpenAI, no computador, fora do contêiner: o papel do Ollama. */
export async function modeloFalso(): Promise<Falso> {
  let resposta: [number, unknown] = [200, {}];
  const pedidos: string[] = [];
  const s: Server = createServer((req, res) => {
    let corpo = "";
    req.on("data", (d) => (corpo += d)).on("end", () => {
      const [codigo, r] = req.method === "GET" ? [200, null] as const : resposta;
      if (req.method === "POST") pedidos.push(corpo);
      const dados = req.method === "GET" ? { object: "list", data: [{ id: "modelo-local", object: "model" }] }
        : codigo !== 200 ? { error: { message: String(r) } }
        : { id: "x", object: "chat.completion", created: 0, model: "modelo-local", choices: [{ index: 0, finish_reason: "stop", message: { role: "assistant", content: JSON.stringify(r) } }], usage: { prompt_tokens: 900, completion_tokens: 90, total_tokens: 990 } };
      res.writeHead(codigo, { "content-type": "application/json" }).end(JSON.stringify(dados));
    });
  });
  await new Promise<void>((ok) => s.listen(0, "0.0.0.0", ok));
  return { url: `http://host.docker.internal:${(s.address() as AddressInfo).port}/v1`, responder: (c, r) => { resposta = [c, r]; }, pedidos, fechar: () => s.close() };
}
