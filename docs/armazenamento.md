# Armazenamento

Tudo o que você faz fica numa pasta comum do seu computador, `verum-dados`, ao lado do `compose.yaml`. O contêiner é só o programa. Ele pode ser apagado e recriado à vontade.

```mermaid
flowchart LR
    subgraph PC["Seu computador"]
        subgraph D["Pasta verum-dados"]
            B[("verum.db<br/>dicionários, extrações,<br/>revisões, fila")]
            P["documentos/<br/>PDFs e textos"]
            C["copias/<br/>cópias do banco"]
            L["lixeira/<br/>excluídos, 30 dias"]
            E["entrada/<br/>PDFs para importar"]
        end
        subgraph V["Volume verum-chaves"]
            K["chaves de API"]
        end
        subgraph X["Contêiner (descartável)"]
            S["Verum"]
        end
    end
    S <--> D
    S <--> V
```

## O que apaga e o que não apaga

| O que você faz | Dados | Chaves |
|---|---|---|
| `docker compose down`, `restart`, `up --build` | Ficam | Ficam |
| Atualizar o Verum | Ficam, com cópia antes se o banco mudar | Ficam |
| Desligar o computador no meio de uma extração | Ficam, e a fila continua | Ficam |
| `docker system prune --volumes`, "Clean / Purge data" do Docker Desktop | Ficam | Podem sumir |
| `docker compose down -v` | Ficam | **Somem** |
| Apagar a pasta `verum-dados` ou o clone inteiro | **Somem** | Ficam |

Chave perdida se cola de novo. Por isso os dados estão na pasta e só as chaves no volume.

!!! danger "A pasta de dados mora dentro do clone"
    Antes de apagar a pasta `verum-local`, mova `verum-dados` ou baixe a cópia completa. `git clean -fdx` também apagaria seus dados. Para deixar os dados longe do código, defina `VERUM_PASTA` no `.env`.

## Cópias de segurança

### Automáticas, do banco

Uma por dia, se algo mudou. Ficam as 14 últimas. Outra é feita antes de cada atualização do banco e antes de voltar a uma cópia, e essas não são recicladas.

Elas guardam dicionários, extrações e revisões, sem os PDFs. Para voltar a uma delas: **Configurações**, **Armazenamento**, **Voltar a esta**.

!!! warning "Ficam no mesmo disco"
    Elas protegem de erro seu e de banco corrompido. Não protegem de disco queimado ou computador perdido. Para isso, use a cópia completa.

### Completa

**Baixar cópia completa** gera um `.zip` com o banco, os PDFs e os textos, sem as chaves de API. Guarde fora do computador.

```bash
docker compose exec -T verum verum copia /dados/copias/minha-copia.zip
```

Com o Verum desligado, copiar a pasta `verum-dados` inteira também funciona.

!!! note "A cópia não é criptografada"
    Ela contém os documentos. Trate o `.zip` com o mesmo cuidado que os originais.

### Restaurar

Em **Restaurar de um arquivo**, escolha o `.zip`. O Verum confere cada arquivo antes de tocar em qualquer coisa. Se a cópia estiver danificada, nada muda.

```mermaid
sequenceDiagram
    actor V as Você
    participant S as Verum
    participant D as verum-dados
    V->>S: envia a cópia .zip
    S->>D: abre numa pasta temporária
    S->>S: confere a soma de cada arquivo e o banco
    alt Algo não confere
        S-->>V: recusa, e nada muda
    else Tudo certo
        S->>S: espera o que está gravando terminar
        S->>D: guarda os dados atuais em copias/antes-de-restaurar-…
        S->>D: põe a cópia no lugar
        S-->>V: pronto
    end
```

Os dados que estavam lá vão para `copias/antes-de-restaurar-…`. As extrações que estavam na fila da cópia não recomeçam sozinhas, para não gastar sem você pedir. O gasto do mês continua valendo.

A pasta `antes-de-restaurar-…` tem os PDFs e ocupa espaço: apague quando tiver certeza de que não precisa dela.

## Mudar de computador

1. No antigo, baixe a cópia completa.
2. No novo, [instale o Verum](comecar/instalar.md) e restaure a cópia.
3. Guarde as chaves de API de novo.

## Nuvem e rede

!!! danger "Não ligue o Verum numa pasta do Dropbox, OneDrive ou Google Drive"
    O sincronizador copia o banco no meio de uma gravação e pode estragá-lo. Guarde a **cópia completa** na nuvem, não a pasta em uso.

Pasta de rede (NFS, SMB) também não é segura para um banco SQLite. O diagnóstico avisa quando detecta uma.

Só um Verum por vez usa a pasta. O segundo se recusa a ligar.

## O que o Verum faz para não perder nada

- Um arquivo só aparece com o nome final quando está inteiro no disco. Falta de luz não deixa PDF pela metade.
- Se a luz cair no meio de uma restauração, ela é desfeita ao ligar, e tudo volta a ser como era antes.
- Ao ligar, o banco é conferido. Se estiver corrompido ou tiver sumido, a última cópia boa entra no lugar, o arquivo ruim é guardado e um aviso aparece na tela.
- Cada cópia automática é conferida antes de entrar na lista. Um banco com defeito não empurra as cópias boas para fora.
- Documento excluído fica 30 dias em `lixeira`. Voltar a uma cópia do banco traz o PDF junto, da lixeira ou de `copias/antes-de-restaurar-…`.
- Dados gravados por uma versão mais nova do programa não são abertos por uma antiga.
- Sem pasta montada em `/dados`, um aviso vermelho aparece em todas as telas.

Cada uma dessas promessas tem um [teste automático](desenvolvimento/testes.md), e as principais são testadas com o Docker de verdade. Os motivos estão em [Decisões](desenvolvimento/decisoes.md).
