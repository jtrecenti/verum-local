# Segurança

Não há senha. O que protege é o Verum só falar com o seu computador, e mais nada.

## Quem pode falar com ele

```mermaid
flowchart LR
    R["Outro computador<br/>da rede"] -- barrado pelo<br/>127.0.0.1 --x V
    S["Site aberto no<br/>seu navegador"] -- barrado por<br/>Origin e Host --x V
    E["Você, em<br/>localhost:8321"] --> V["Verum"]
```

| Ameaça | Proteção |
|---|---|
| Alguém na mesma rede | A porta é publicada só em `127.0.0.1` |
| Site malicioso mandando pedidos para `localhost` | Pedidos com `Origin` ou `Sec-Fetch-Site` de fora são recusados |
| Site que aponta o próprio domínio para `127.0.0.1` | O `Host` precisa ser `localhost` |
| Script injetado por um documento | Política de conteúdo sem script de fora, e nada do documento vira HTML. A exceção é `/api/docs`, que carrega o Swagger da internet e não mostra documentos |
| PDF que cria fórmula na planilha | Texto que parece fórmula sai como texto. No CSV, com um apóstrofo na frente |

O que isso **não** protege: outro programa ou outra pessoa com acesso ao seu computador. Use a senha do sistema e o disco criptografado.

## Abrir para a rede

Não abra. Sem senha, qualquer um na rede leria e apagaria tudo.

Para usar de outro computador seu, faça um túnel e continue acessando por `localhost`:

```bash
ssh -L 8321:127.0.0.1:8321 voce@computador-do-verum
```

`VERUM_HOSTS` existe para quem põe um proxy com autenticação na frente e sabe o que está fazendo.

## Chaves de API

- Ficam num volume separado, em arquivo que só o dono lê.
- Nunca voltam pela API. A tela recebe os quatro últimos caracteres.
- São apagadas das mensagens de erro antes de chegar ao registro ou à tela.
- Não entram nas cópias de segurança.
- Não são criptografadas em disco. A senha para abri-las teria de ficar ao lado.

## Regras de inconsistência

O código de uma regra pode ter sido escrito por um modelo ou vindo de outra pessoa. Há duas barreiras:

1. **Lista do que pode.** O código só passa se cada construção, função e método estiver na lista permitida. `import`, nomes com `__` e acesso a arquivos são recusados.
2. **Processo separado.** Roda sem variáveis de ambiente, com teto de tempo e de memória e sem poder abrir nenhum arquivo ou conexão.

## Texto do documento

Um PDF pode trazer ordens escondidas para o modelo. O texto vai marcado como dado, a resposta só pode ter a forma do dicionário e o modelo não tem ferramenta nenhuma. O pior caso é um valor errado, que a revisão existe para pegar.

## Avisar sobre uma falha

Veja [SECURITY.md](https://github.com/jtrecenti/verum-local/blob/main/SECURITY.md).
