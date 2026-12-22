# Dicionário

O dicionário diz o que extrair. Cada variável tem um nome, um tipo e uma instrução, que é o texto que o modelo lê.

![Editor do dicionário](../imagens/dicionario.png)

## Tipos

| Na tela | Para | Exemplo |
|---|---|---|
| Texto | Nomes, datas, trechos | `15/03/2021` |
| Categoria | Resposta de uma lista fechada | `Procedente`, `Improcedente` |
| Várias categorias | Mais de uma resposta de uma lista fechada | `Dano moral`, `Dano material` |
| Número inteiro | Idades e contagens | `14` |
| Número com decimais | Valores em reais | `1234.56` |
| Sim ou não | Presença ou ausência | `true` |
| Lista de textos | Vários valores soltos | nomes de medicamentos |

As variáveis ficam em blocos, como `processo` ou `julgamento`. Use **Lista (repete)** quando o bloco aparece várias vezes: um processo com três réus vira três linhas na aba de réus.

## Escrever boas instruções

- **Diga como decidir**, e não só o que é. "Data em que o crime aconteceu. Se houver mais de uma, a mais antiga" funciona melhor que "Data do fato".
- **Dê uma saída.** Inclua "Sem informação" nas categorias. Sem isso, o modelo é forçado a escolher uma das outras.
- **Feche as categorias.** "Procedente, Parcialmente procedente, Improcedente" dá para contar. Texto livre, não.
- **Uma pergunta por variável.** "Pena e regime" são duas.

## Pedir a página e o trecho

Marque **Pedir a página e o trecho de onde saiu** nas variáveis importantes. Na revisão, clicar nelas leva à página com o trecho marcado. Custa um pouco mais, porque o modelo escreve mais.

O Verum procura o trecho no documento. Se ele não existir, ou estiver em outra página, a variável aparece com **Citação não confere**.

## Versões

Salvar cria uma versão nova. Nenhuma é alterada depois, então sempre dá para saber qual dicionário gerou cada dado. Em **Versões** você compara duas e volta para uma anterior.

Sair da tela com alterações não salvas pede confirmação. Uma variável excluída por engano volta com **Desfazer**, enquanto você não fizer outra mudança.

## JSON

Por baixo, o dicionário é um [JSON Schema](https://json-schema.org/) comum. Dá para editar no botão **JSON**, pela [linha de comando](../referencia/cli.md) ou pela [API](../referencia/api.md).

```json
{
  "type": "object",
  "properties": {
    "decisao": {
      "type": "object",
      "title": "Decisão",
      "description": "Dados do julgamento.",
      "properties": {
        "resultado": {
          "type": "string",
          "title": "Resultado",
          "description": "Resultado do pedido principal.",
          "enum": ["Procedente", "Parcialmente procedente", "Improcedente", "Sem informação"]
        },
        "resultado__explicacao": {
          "type": "object",
          "description": "De onde saiu o valor de resultado.",
          "properties": {
            "pagina": { "type": "integer", "description": "Número do marcador [página N]." },
            "trecho": { "type": "string", "description": "Frase copiada literalmente do documento." }
          }
        }
      }
    },
    "partes": {
      "type": "array",
      "title": "Partes",
      "items": {
        "type": "object",
        "properties": {
          "nome": { "type": "string", "description": "Nome completo." },
          "polo": { "type": "string", "enum": ["Autor", "Réu", "Outro"] }
        }
      }
    }
  }
}
```

- Os nomes usam letras minúsculas, números e `_`, começando por letra.
- `title` é o nome que aparece na tela. `description` é a instrução.
- O sufixo `__explicacao` pede a página e o trecho.
- O que a tela não mostra, como `format` ou `minItems`, é mantido.
- Os níveis de aninhamento vão até seis.
