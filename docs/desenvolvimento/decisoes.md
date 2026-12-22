# Decisões

Cada decisão com o motivo e o que ficou de fora. Quase todas existem para proteger os dados.

## Armazenamento

### Pasta comum para os dados, volume só para as chaves

Volume do Docker é invisível para quem não conhece o Docker, e `docker compose down -v` o apaga. Uma pasta ao lado do projeto se vê, se copia e sobrevive a qualquer comando do Docker.

As chaves fazem o contrário. A pasta de dados é a que a pessoa copia para o pendrive ou manda para a colega, então a chave não pode estar nela.

*Ficou de fora:* volume para tudo, que é mais rápido no Mac e no Windows. A diferença não aparece neste uso.

### SQLite

Uma pessoa, um processo, um arquivo que se copia. Postgres seria outro contêiner, outra senha e outra cópia de segurança para aprender.

### Journal clássico, e não WAL

O WAL depende de memória compartilhada entre os processos que abrem o banco. O compartilhamento de pastas do Docker Desktop, no Mac e no Windows, passa por uma camada de rede que não garante isso. O [manual do SQLite](https://www.sqlite.org/wal.html) diz que o WAL não funciona em sistema de arquivos de rede.

Com `journal_mode=TRUNCATE` e `synchronous=FULL`, cada gravação chega ao disco antes de o programa seguir. Custa alguns milissegundos.

### Uma escrita por vez

Toda transação que grava começa com `BEGIN IMMEDIATE`, atrás de uma trava do processo. Sem isso, duas threads podem descobrir no meio do caminho que o banco estava ocupado.

### Um Verum por pasta

O arquivo `.trava` é travado com `flock` ao ligar. Dois processos na mesma pasta repetiriam tarefas e gastariam em dobro.

### Restauração com bilhete

Trocar o banco e os PDFs são vários passos, e a luz pode cair entre eles. Antes do primeiro, o Verum grava um bilhete dizendo para onde foi cada coisa. Se o bilhete ainda existir ao ligar, a troca é desfeita.

### Arquivo só aparece quando está inteiro

Todo arquivo é gravado com nome temporário, sincronizado com o disco e só então renomeado.

### Sem `VOLUME` no Dockerfile

Com ele, esquecer de montar a pasta criaria um volume anônimo. Tudo pareceria salvo até o contêiner ser recriado. Sem ele, o Verum percebe a falta e avisa em todas as telas.

### Processo com o dono da pasta

O contêiner começa como `root` só para acertar o dono e baixa o privilégio em seguida. Os arquivos ficam com quem ligou o Docker, que consegue abrir e apagar sem `sudo`.

### Identificador aleatório para documentos

A pasta de cada PDF leva o identificador dele. Um número em sequência seria usado de novo depois de voltar a uma cópia antiga do banco, e um documento apontaria para o PDF de outro.

## Fila

### Threads, sem Celery nem Redis

A fila fica no banco e os trabalhadores são threads do servidor. O que estava pela metade quando o computador desligou volta para a fila ao ligar.

O risco é pagar duas vezes por uma chamada interrompida. É pequeno, e a alternativa seria perder o documento em silêncio.

### Erro do provedor tem tipo

"Espere", "a chave não presta" e "este documento não dá" pedem reações diferentes. Cada provedor traduz os próprios erros para esses tipos em `provedores/base.py`.

### Livro de gastos separado

Cada resposta paga vira uma linha em `gastos`. Somar as extrações erraria para menos: resposta inválida também é cobrada, e excluir um documento não devolve o dinheiro. Voltar a uma cópia antiga leva junto os gastos atuais.

## Extração

### Saída estruturada do provedor

A forma da resposta é garantida pela API, e não pedida por escrito. Só quando o provedor recusa o dicionário é que ele vai como texto.

### Citação conferida por código

O modelo pode inventar uma frase que parece do documento. Uma busca simples no texto resolve o que nenhum pedido ao modelo resolve.

### Corte sempre declarado

Se o documento não cabe, a tela e a planilha dizem quanto entrou. Sentenças e laudos costumam estar no fim, que é a parte cortada.

### Custo desconhecido não é zero

Sem preço, o custo aparece como desconhecido. Zero faria o teto de gasto parecer que funciona.

## Acesso

### Sem login

O programa atende só o próprio computador. Uma senha protegeria de quem já está com o computador na mão, que também alcança a pasta. O que protege de verdade está em [Segurança](seguranca.md).

### Um tema no lugar de organizações

Não há usuários, papéis nem organizações. O tema separa um projeto do outro. Quem precisa de equipe trabalhando junto precisa de um servidor, que é outro produto.
