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

A decisão é por página: um processo com partes digitalizadas funciona. Tudo acontece no seu computador.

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
| O texto lido sumiu da pasta | Lê o PDF de novo antes de extrair |
| Uma página do PDF está danificada | Lê as outras e avisa o modelo de que falta aquela |
| Erro só naquele documento | Marca o documento e segue |
