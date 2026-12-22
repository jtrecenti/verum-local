# Plano e próximos passos

## O que orientou a primeira versão

O Verum nasceu como plataforma em nuvem, para equipes. O Verum Local reescreve a ideia para uma pessoa no próprio computador.

| Na nuvem | No Verum Local |
|---|---|
| Login, papéis e organizações | Nada disso |
| Chaves da plataforma | Chave da pessoa |
| Banco, fila e arquivos em serviços separados | Um contêiner e uma pasta |
| Cópia de segurança por conta do servidor | Cópia automática e um `.zip` para guardar fora |

```mermaid
flowchart LR
    F1["1. Armazenamento<br/>que não perde nada"] --> F2["2. Leitura e<br/>extração"]
    F2 --> F3["3. Telas"]
    F3 --> F4["4. Docker"]
    F4 --> F5["5. Testes no<br/>navegador"]
    F5 --> F6["6. Documentação"]
```

O armazenamento veio primeiro porque é o que não dá para consertar depois.

## Pronto na 0.1

- Dicionário com versões, montado à mão, por JSON ou com IA
- Leitura de PDF com texto e digitalizado
- OpenAI, Anthropic, Google e servidores compatíveis
- Custo previsto e teto mensal
- Revisão com a página ao lado e citação conferida
- Regras de conferência
- Excel, CSV e JSON
- Cópias automáticas, cópia completa e restauração
- Linha de comando e API

## Próximos passos

Em ordem de utilidade:

1. **Imagem publicada**, para instalar sem montar no computador.
2. **Extração com desconto** pelas APIs de lote dos provedores, para quem pode esperar.
3. **Word e HTML**, além de PDF.
4. **Amostra sorteada** para revisar, com margem de erro do acerto.
5. **Servidor MCP**, para agentes usarem o Verum sem passar pelo terminal.
6. **Mais de um idioma** na interface e no reconhecimento de texto.

## Fora do escopo

Várias pessoas ao mesmo tempo, acesso pela internet e sincronização. Isso pede servidor, senha e outro tipo de cuidado com os dados.
