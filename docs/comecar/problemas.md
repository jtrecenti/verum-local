# Problemas comuns

Comece pelo diagnóstico, na tela **Configurações** ou no terminal:

```bash
docker compose exec verum verum diagnostico
docker compose logs --tail 50
```

## A página não abre

- `docker compose ps` precisa mostrar o serviço `verum` como `healthy`.
- Se a porta 8321 já estiver em uso, defina `VERUM_PORTA=8400` no `.env` e ligue de novo.
- Use `http://localhost`, e não o nome do computador. Outros endereços são [recusados de propósito](../desenvolvimento/seguranca.md).

## "Outro Verum já está usando a pasta"

Dois programas na mesma pasta estragariam o banco, então o segundo não liga. Feche o outro com `docker compose down` na pasta dele.

## "Seus dados vão sumir quando o contêiner for recriado"

O contêiner foi ligado sem a pasta de dados. Use o `compose.yaml` do projeto ou acrescente `-v ./verum-dados:/dados` ao `docker run`. Se já houver trabalho feito, baixe antes a cópia completa em **Configurações**.

## Não consigo abrir ou apagar os arquivos de `verum-dados`

No Linux, os arquivos ficam com o dono da pasta. Se ela nasceu do `root`, corrija e reinicie:

```bash
docker compose down
sudo chown -R "$(id -u):$(id -g)" verum-dados
docker compose up -d
```

## O texto do PDF saiu embaralhado

Alguns PDFs trazem uma camada de texto ruim. Na revisão, abra **Ver texto lido** e clique em **Ler de novo pela imagem**. Depois extraia outra vez.

## "Lido em parte"

O documento é maior que a janela do modelo, e o fim ficou de fora. É no fim que costumam estar as decisões, então não ignore. Use um modelo com janela maior.

## O modelo local dá erro ou inventa

Veja [Modelo no seu computador](../usar/chaves-e-modelos.md#modelo-no-seu-computador). O motivo mais comum é a janela pequena que o Ollama usa por padrão.

## O provedor recusou a chave

A fila para na primeira recusa, para não repetir o erro em todos os documentos. Corrija a chave em **Configurações** e clique em **Extrair dados** de novo: só entram os que faltam.
