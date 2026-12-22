import { defineConfig, devices } from "@playwright/test";

/** Navegador de verdade contra a imagem Docker de verdade, com banco vazio a cada rodada. */
const PORTA = 8397;
const url = process.env.VERUM_URL ?? `http://localhost:${PORTA}`;

export default defineConfig({
  testDir: "e2e",
  workers: 1, // um servidor só, e os testes contam uma história em ordem
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : [["list"]],
  use: { baseURL: url, locale: "pt-BR", trace: "retain-on-failure", screenshot: "only-on-failure", video: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 820 } } }],
  webServer: process.env.VERUM_URL ? undefined : {
    command: `../scripts/servidor-de-teste.sh ${PORTA}`, url: `${url}/api/saude`, timeout: 60_000,
    gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
  },
});
