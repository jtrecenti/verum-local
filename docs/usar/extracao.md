# Extração

## Enviar documentos

Arraste os PDFs para a tela **Documentos**. Para muitos arquivos, copie para `verum-dados/entrada` e clique em **Importar da pasta**. Subpastas também são lidas, e o nome delas vai na frente: `proc1/sentenca.pdf` vira `proc1 - sentenca.pdf`.

- Cada arquivo pode ter até 500 MB.
- PDF repetido no mesmo tema é recusado, mesmo com outro nome.
- PDF com senha precisa ser salvo sem ela antes.

## Ler o texto

```mermaid
flowchart LR
    P[Página do PDF] --> T{Tem texto<br/>que preste?}
    T -- Sim --> N[Usa o texto do PDF]
    T -- Não --> O["Reconhece pela imagem<br/>(Tesseract, em português)"]
    N --> M["Texto com [página N]"]
    O --> M
```

A decisão é por página: um processo com partes digitalizadas funciona. Página deitada ou de cabeça para baixo é endireitada. Tudo acontece no seu computador.

## Com ou sem OCR

Em **Configurações**, **Leitura dos documentos**, você escolhe o que o modelo recebe:

| Opção | Digitalizados | PDFs com texto |
|---|---|---|
| **Só o texto, com OCR** (padrão) | Texto reconhecido no seu computador | Texto do PDF |
| **PDF original nos digitalizados, sem OCR** | O arquivo PDF | Texto do PDF |
| **PDF original em todos** | O arquivo PDF | O arquivo PDF |

Se a digitalização é limpa, o OCR basta e custa menos. Se é ruim, mande o original. Testamos os dois modos com quatro modelos, da OpenAI, da Anthropic e do Google, em 26/12/2026:

| Documento | Com OCR | PDF original |
|---|---:|---:|
| Processo fictício impresso e digitalizado mal: torto, em baixa resolução ou deitado | 57 de 72 (79%) | 72 de 72 |
| Quatro folhas de um inquérito de 1968, com datilografia apagada, tabelas e anotações à mão | 27 de 112 (24%) | 83 de 112 (74%) |

O teste é pequeno e as folhas são difíceis. Mesmo no original, o número escrito à mão no alto da folha foi o que mais falhou. Nos modelos baratos, o original custou até três vezes mais, ainda abaixo de um centavo de dólar por documento.

O que muda com o PDF original:

- O arquivo inteiro vai ao provedor, com as imagens. O nome do arquivo não vai.
- O modelo precisa aceitar PDF, em arquivos de até 45 MB. A Anthropic aceita até 600 páginas, e o Google, até 1.000.
- Em página que é só imagem, a citação não pode ser conferida nem marcada. A revisão avisa, e você confere olhando.
- Num [servidor compatível](chaves-e-modelos.md#modelo-no-seu-computador), cada página vai como imagem, até 50 páginas. O modelo precisa enxergar imagens.
- Muitos PDFs de tribunal são digitalizados que já trazem o texto de outro programa. Eles também contam como digitalizados.

A escolha vale para as próximas extrações. O Painel compara os dois modos quando há revisão nos dois. Para testar num documento só, use `verum extrair --documento ID --envio original`.

## Extrair

**Extrair dados** pega os documentos que faltam. Para refazer alguns, marque-os antes. A janela mostra o modelo, a quantidade e o custo previsto.

O custo parte de uma estimativa para cima. Depois das primeiras extrações, ele passa a usar o que o seu dicionário gastou de verdade.

## A fila

Você pode fechar o navegador. A fila fica no banco e continua mesmo depois de desligar o computador no meio.

```mermaid
stateDiagram-v2
    state "Lendo o texto" as L
    state "Pronto para extrair" as P
    state "Na fila" as F
    state "Extraindo" as E
    state "Processado" as X
    state "Em revisão" as R
    state "Revisado" as V
    state "Com erro" as K
    [*] --> L
    L --> P
    L --> K
    P --> F
    F --> E
    E --> X
    E --> F: limite de ritmo ou queda de rede
    E --> K
    K --> F: extrair de novo
    X --> R
    R --> V
    X --> [*]: revisar é opcional
    V --> [*]
```

Quando algo dá errado, o que acontece depende do motivo:

| Motivo | O que o Verum faz |
|---|---|
| Provedor pediu para ir mais devagar, rede caiu | Espera e tenta de novo, com intervalos maiores |
| Chave recusada ou sem saldo | Para a extração inteira e avisa |
| Teto mensal atingido | Para antes do próximo documento |
| Dicionário complexo demais para o provedor | Divide o dicionário e lê o documento mais de uma vez. Se parar no meio, retoma sem pagar de novo pelas partes prontas |
| Resposta fora do formato | Tenta mais uma vez e marca o documento com erro. As duas são cobradas |
| O PDF é grande demais para ir como original | Marca o documento, antes de gastar |
| O texto lido sumiu da pasta | Lê o PDF de novo antes de extrair |
| Uma página do PDF está danificada | Lê as outras e avisa o modelo de que falta aquela |
| Erro só naquele documento | Marca o documento e segue |
