# Inconsistências e exportação

## Regras

Uma regra procura contradições que o modelo não percebe, como uma denúncia anterior ao crime. Ela roda sobre todos os documentos extraídos, sem chamar a IA e sem custo.

![Inconsistências acusando uma contradição](../imagens/inconsistencias.png)

Clique em **Nova regra** e descreva a contradição em português. O modelo escreve o código, você testa e salva. Também dá para escrever à mão:

```python
def verificar(doc):
    processo = doc.get("processo") or {}
    dif = dias(processo.get("data_fato"), processo.get("data_denuncia"))
    if dif is not None and dif < 0:
        return f"A denúncia é {-dif} dias anterior ao crime."
```

A função recebe os dados do documento, já com as suas correções. Ela devolve um texto quando há problema e nada quando está tudo bem.

| Ajudante | Faz |
|---|---|
| `data(x)` | Lê `15/03/2021` ou `2021-03-15` como data |
| `dias(a, b)` | Dias de `a` até `b`. Negativo se `b` vem antes |
| `numero(x)` | Lê `R$ 1.234,56` como `1234.56` e `50 mil` como `50000`. Dois números no mesmo texto não viram nenhum |
| `vazio(x)` | Verdadeiro para vazio, "não consta", "sem informação" |
| `simples(x)` | Texto sem acento e em minúsculas, para comparar |

O código roda [isolado](../desenvolvimento/seguranca.md#regras-de-inconsistencia): sem acesso a arquivos, rede ou chaves.

Uma regra que falha ao rodar aparece como erro e não conta como "nenhuma contradição".

Uma acusação pode ser erro da extração ou do próprio processo. Abra o documento para decidir.

## Exportar

| Formato | Conteúdo |
|---|---|
| Excel | Aba `dados`, com uma linha por documento, e uma aba para cada lista. As abas `documentos` e `dicionario` contam o modelo, o custo e o que cada coluna quer dizer |
| CSV | As mesmas tabelas em arquivos `.csv` separados por vírgula, dentro de um `.zip`. É para R e Python. Para o Excel, use o formato Excel |
| JSON | A estrutura completa, para programas |

A coluna `documento` é o identificador do arquivo. Use-a para juntar as abas, porque dois arquivos podem ter o mesmo nome.

- Uma variável sua que também se chame `documento` ou `arquivo` leva o nome da aba na frente, como `partes.documento`.
- Duas listas com o mesmo nome levam o do bloco: `autor_advogados` e `reu_advogados`.
- O Excel aceita 32.767 caracteres por célula. O que passa disso é cortado, com um aviso na própria célula.
- Só entram os documentos extraídos com a versão escolhida do dicionário.

Os valores que você corrigiu entram no lugar dos originais. Marque **Só documentos com a revisão completa** para deixar os outros de fora.
