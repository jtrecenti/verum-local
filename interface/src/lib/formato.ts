export const usd = (v: number | null | undefined) =>
  v == null ? "sem preço" : v === 0 ? "US$\u00a00" : v < 0.01 ? "menos de US$\u00a00,01" : `US$\u00a0${v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const numero = (v: number) => v.toLocaleString("pt-BR");

export function plural(n: number, um: string, varios: string) {
  return `${numero(n)} ${n === 1 ? um : varios}`;
}

export function bytes(n: number) {
  const unidades = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1000 && i < unidades.length - 1) { n /= 1000; i++; }
  return `${n.toLocaleString("pt-BR", { maximumFractionDigits: n < 10 && i > 0 ? 1 : 0 })} ${unidades[i]}`;
}

export const dataHora = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });

export const pct = (parte: number, todo: number) => (todo ? `${Math.round((100 * parte) / todo)}%` : "—");

/** "1.000,50" vira 1000.5. Devolve null no que não é um número, para a tela poder dizer. */
export function lerNumero(texto: string): number | null {
  const t = texto.replace(/US\$|\s/g, "");
  if (/^(\d+|\d{1,3}(\.\d{3})+)(,\d+)?$/.test(t) && !/^0\.\d/.test(t)) return Number(t.replaceAll(".", "").replace(",", "."));
  return /^\d+\.\d+$/.test(t) ? Number(t) : null;
}

/** `data_do_fato` vira "Data do fato". */
export function rotulo(nome: string) {
  const s = nome.replace(/\[\]/g, "").replace(/_/g, " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** `vitimas[1]` vira "Vitimas 2". */
export function rotuloDoGrupo(grupo: string) {
  if (!grupo) return "Geral";
  return grupo.split(".").map((p) => {
    const m = p.match(/^(.*)\[(\d+)\]$/);
    return m ? `${rotulo(m[1]!)} ${Number(m[2]) + 1}` : rotulo(p);
  }).join(" › ");
}

export function valorEmTexto(v: unknown): string {
  if (v === null || v === undefined || v === "") return "";
  if (typeof v === "boolean") return v ? "Sim" : "Não";
  if (Array.isArray(v)) return v.map((x) => (typeof x === "object" ? JSON.stringify(x) : String(x))).join("; ");
  if (typeof v === "number") return v.toLocaleString("pt-BR", { useGrouping: false, maximumFractionDigits: 10 });
  return typeof v === "object" ? JSON.stringify(v) : String(v);
}
