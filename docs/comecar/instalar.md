# Instalar

Você precisa do Docker. Nada mais: Python, Node e Tesseract já vêm na imagem.

=== "Windows"

    1. Instale o [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) e abra o programa.
    2. Abra o PowerShell na pasta onde quer guardar o Verum.

=== "macOS"

    1. Instale o [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/) e abra o programa.
    2. Abra o Terminal na pasta onde quer guardar o Verum.

=== "Linux"

    1. Instale o [Docker Engine](https://docs.docker.com/engine/install/) com o plugin Compose.
    2. Para não precisar de `sudo`, [inclua seu usuário no grupo `docker`](https://docs.docker.com/engine/install/linux-postinstall/).

Depois:

```bash
git clone https://github.com/jtrecenti/verum-local.git
cd verum-local
docker compose up -d --build
```

A primeira vez baixa e monta a imagem, o que leva alguns minutos. Quando terminar, abra <http://localhost:8321>.

!!! note "Enquanto o repositório for privado"
    O `git clone` pede acesso. Com o [GitHub CLI](https://cli.github.com/), use `gh repo clone jtrecenti/verum-local`.

## Conferir

```bash
docker compose exec verum verum diagnostico
```

Cada linha começa com `[ ok ]`, `[aviso]` ou `[erro ]`. Sem chave de IA aparece um aviso, e isso é normal.

## Ligar e desligar

| Para | Comando |
|---|---|
| Ligar | `docker compose up -d` |
| Desligar | `docker compose down` |
| Ver as mensagens | `docker compose logs -f` |
| Atualizar | `git pull && docker compose up -d --build` |

Nenhum deles apaga seus dados. Eles ficam em `verum-dados`, fora do contêiner. Antes de uma atualização que muda o banco, o Verum faz uma cópia sozinho.

O Verum volta sozinho quando o computador reinicia, desde que o Docker abra junto. Para isso não acontecer, use `docker compose down`.

## Outra porta ou outra pasta

Copie `.env.example` para `.env` e edite:

```ini
VERUM_PORTA=8400
VERUM_PASTA=/caminho/para/meus-dados
```

No Linux, crie a pasta antes de ligar. Se o Docker a criar, ela nasce do `root`.

## Desinstalar

!!! danger "Isto apaga as chaves guardadas"
    `docker compose down -v --rmi local` remove o contêiner, a imagem e as chaves de API. A pasta `verum-dados` continua lá: apague só quando tiver certeza.
