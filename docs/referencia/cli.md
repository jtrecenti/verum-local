# Linha de comando

O comando `verum` faz pelo terminal o que as telas fazem. Ele conversa com o servidor ligado.

```bash
docker compose exec -T verum verum COMANDO
```

O `-T` é para usar em scripts e com `<`, `>` ou `|`. Para facilitar:

```bash
alias verum='docker compose exec -T verum verum'
```

No PowerShell, use esta função no lugar do `alias`. Ele não tem `<`, e o `>` dele pode estragar planilhas: grave em `/dados` em vez de usar `-`.

```powershell
function verum { docker compose exec -T verum verum @args }
verum exportar --tema 1 --formato xlsx --saida /dados/dados.xlsx   # aparece em verum-dados
```

## Comandos

| Comando | Faz |
|---|---|
| `diagnostico` | Confere armazenamento, banco, OCR e chave |
| `exemplos` | Carrega os documentos fictícios |
| `temas` | Lista os temas |
| `temas --criar NOME [--modelo-pronto homicidio\|decisao]` | Cria um tema |
| `dicionario --tema T` | Mostra o dicionário ativo, em JSON |
| `dicionario --tema T --gravar ARQ [--nota TEXTO]` | Grava uma versão nova. `-` lê da entrada padrão |
| `importar --tema T [ARQ...]` | Inclui PDFs. Sem arquivos, pega os de `verum-dados/entrada` |
| `extrair --tema T --estimar` | Mostra o custo previsto, sem gastar |
| `extrair --tema T [--esperar]` | Extrai os que faltam |
| `extrair ... --documento ID` | Só estes. Pode repetir |
| `extrair ... --todos` | Refaz também os já extraídos |
| `extrair ... --provedor P --modelo M` | Usa outro modelo só desta vez |
| `extrair ... --envio texto\|digitalizados\|original` | O que o modelo recebe, [só desta vez](../usar/extracao.md#com-ou-sem-ocr) |
| `esperar [--limite SEGUNDOS]` | Espera a fila esvaziar |
| `exportar --tema T --formato xlsx\|csv\|json --saida ARQ` | Exporta. `-` escreve na saída padrão |
| `exportar ... --so-revisados` | Só os documentos com a revisão completa |
| `chave PROVEDOR [--url URL]` | Guarda uma chave, lida da entrada padrão, e testa |
| `modelo PROVEDOR MODELO` | Escolhe o modelo padrão |
| `copia ARQ` | Baixa a cópia completa |
| `restaurar ARQ --sim` | Troca todos os dados pelos da cópia |

- `--tema` aceita o número ou o nome. É dispensável quando só há um tema.
- `--json` põe só JSON na saída padrão. Os erros vão para a saída de erro.
- O código de saída é `0` quando deu certo, `1` quando algo deu errado, mesmo que só em parte, e `2` quando o comando foi escrito errado.
- Quando parte deu certo, como 1 PDF recusado entre 10, o resultado sai na saída padrão e o problema na saída de erro.
- `esperar` devolve `0` quando a fila para. PDFs que não puderam ser lidos aparecem em `documentos_com_erro`.
- `exportar` usa a versão ativa do dicionário. Documento extraído só com outra versão fica de fora, com um aviso e a conta em `de_outra_versao`. Refaça com `extrair --todos`.

!!! note "Caminhos de arquivo"
    O comando roda dentro do contêiner, que só enxerga `/dados`. Use `/dados/arquivo.xlsx`, que aparece em `verum-dados/arquivo.xlsx`, ou `--saida -` com `>`.

## Do começo ao fim

```bash
cp ~/acordaos/*.pdf verum-dados/entrada/
verum temas --criar "Acórdãos" --modelo-pronto decisao
verum importar --tema "Acórdãos"
verum esperar
verum extrair --tema "Acórdãos" --estimar
verum extrair --tema "Acórdãos" --esperar
verum exportar --tema "Acórdãos" --formato xlsx --saida - > acordaos.xlsx
```
