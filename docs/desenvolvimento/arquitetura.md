# Arquitetura

Um contêiner, um processo, um arquivo de banco. Quem usa é uma pessoa só, no próprio computador, e o desenho aproveita isso.

## Visão geral

```mermaid
flowchart TB
    N["Navegador<br/>React"] -->|HTTP em 127.0.0.1| G
    T["Terminal ou agente<br/>comando verum"] --> G
    subgraph C["Contêiner"]
        G["Guarda: só atende<br/>este computador"] --> A["API<br/>FastAPI"]
        A --> F["Fila<br/>threads"]
        F --> O["Leitura do PDF<br/>PDFium e Tesseract"]
        F --> M["Provedores de IA"]
        A --> R["Regras<br/>processo isolado"]
    end
    A --> B[("SQLite")]
    F --> B
    O --> P["PDFs e textos"]
    M -->|"chave da pessoa"| X["OpenAI, Anthropic, Google<br/>ou modelo local"]
    B --- D["verum-dados/"]
    P --- D
```

## Módulos do servidor

| Módulo | Cuida de |
|---|---|
| `app.py` | Ligar, desligar, recusar pedidos de fora |
| `api/` | Rotas |
| `banco.py`, `modelos.py`, `migracoes/` | SQLite, tabelas e versões do banco |
| `armazenamento.py` | Pastas e gravação segura de arquivos |
| `copias.py` | Cópias, restauração e socorro do banco |
| `chaves.py` | Chaves de API |
| `fila.py` | Leitura e extração em segundo plano |
| `texto.py` | PDF para texto |
| `extrair.py` | Uma extração, sem tocar no banco |
| `provedores/` | Um arquivo por provedor, todos com a mesma forma |
| `nucleo/` | Regras puras, sem banco nem rede |
| `regras.py` | Código das regras, em área isolada |

## Uma extração, passo a passo

```mermaid
sequenceDiagram
    actor V as Você
    participant A as API
    participant B as SQLite
    participant F as Fila
    participant M as Modelo
    V->>A: Extrair
    A->>B: grava o lote e uma tarefa por documento
    A-->>V: começou
    F->>B: pega a próxima tarefa
    F->>F: confere o teto de gasto
    F->>F: corta o texto se passar da janela
    F->>M: instruções, texto e dicionário
    M-->>F: JSON na forma do dicionário
    F->>F: converte tipos e confere cada citação
    F->>B: grava dados, custo e avisos
    loop a cada segundo
        V->>A: como está?
        A-->>V: progresso
    end
```

O dicionário nunca vai cru ao provedor. Cada um aceita uma parte diferente do JSON Schema, então `nucleo/esquema.py` gera a versão que ele entende e depois traz a resposta de volta. Se ainda assim o provedor recusar por complexidade, o dicionário é dividido e o documento é lido mais de uma vez.

## Dados

```mermaid
erDiagram
    TEMA ||--o{ DICIONARIO : "tem versões"
    TEMA ||--o{ DOCUMENTO : reúne
    TEMA ||--o{ REGRA : confere
    DICIONARIO ||--o{ LOTE : "é usado em"
    LOTE ||--o{ TAREFA : divide
    DOCUMENTO ||--o{ TAREFA : "espera em"
    DOCUMENTO ||--o{ EXTRACAO : "tem"
    DICIONARIO ||--o{ EXTRACAO : "dá forma a"
    EXTRACAO ||--o{ AVALIACAO : "é julgada por"
    DICIONARIO {
        int numero
        json esquema "nunca muda"
    }
    DOCUMENTO {
        string id "aleatório, dá nome à pasta"
        string sha256 "acusa repetido"
    }
    EXTRACAO {
        json saida "como o modelo respondeu"
        float custo_usd "nulo se o preço é desconhecido"
    }
    GASTO {
        float custo_usd "uma linha por resposta paga"
        string uso "extração ou assistente"
    }
    AVALIACAO {
        string caminho "vitimas[0].nome"
        string resultado
        json valor_corrigido
    }
```

A resposta do modelo nunca é alterada. A correção fica ao lado, e a exportação junta as duas. Assim dá para medir o acerto e refazer a conta depois.

## Interface

React com TypeScript, montada pelo Vite e servida pelo próprio FastAPI. O estado do servidor fica no React Query, que pergunta de novo enquanto há algo na fila. Não há WebSocket: uma pergunta por segundo a um servidor local não custa nada.
