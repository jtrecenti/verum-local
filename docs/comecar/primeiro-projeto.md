# Primeiro projeto

O vídeo mostra o caminho inteiro, com os mesmos exemplos do passo a passo abaixo.

<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/8JDAx_NTG1o" title="Verum AI em dois minutos" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe></div>

## Com os exemplos, sem gastar nada

1. Abra <http://localhost:8321> e clique em **Carregar exemplos**.
2. Quando os cinco documentos estiverem **Prontos para extrair**, clique em **Extrair dados** e confirme. Eles passam a **Processado**: os dados já podem ser exportados.
3. Clique em um documento para revisar.
4. Abra **Inconsistências**. Uma regra acusa um documento em que a denúncia é anterior ao crime.
5. Em **Exportar**, baixe a planilha.

O botão **?**, no canto inferior direito, abre um tutorial da tela em que você está.

![Tutorial da tela Documentos, com uma parte em destaque](../imagens/tutorial.png)

!!! warning "A demonstração não é IA"
    O modelo `demonstracao` é um programa simples que só entende esses exemplos. Ele serve para conhecer as telas, não para avaliar qualidade.

## Com os seus documentos

### 1. Guarde uma chave

Em **Configurações**, escolha um provedor, cole a chave e clique em **Guardar e testar**. Depois escolha o **modelo padrão**. A página [Chaves, modelos e custo](../usar/chaves-e-modelos.md) ajuda a decidir.

### 2. Crie um tema

Um tema reúne documentos do mesmo tipo e o dicionário para lê-los. "Acórdãos sobre planos de saúde" é um bom tema. "Documentos do escritório" é amplo demais.

### 3. Monte o dicionário

Você pode descrever o que quer e deixar a IA propor, montar à mão ou colar um JSON. Comece com poucas variáveis, umas cinco a dez.

### 4. Teste com poucos documentos

Envie de cinco a dez PDFs, extraia e revise todos. O **Painel** mostra quais variáveis mais erram. São as instruções a melhorar.

### 5. Rode o resto

```mermaid
flowchart TD
    A[Dicionário] --> B[Extrair 5 a 10 documentos]
    B --> C[Revisar todos]
    C --> D{O acerto serve<br/>para a sua pesquisa?}
    D -- Não --> E[Melhorar as instruções<br/>das variáveis que erram]
    E --> B
    D -- Sim --> F[Enviar o resto e extrair]
    F --> G[Revisar uma amostra ou tudo]
    G --> H[Exportar]
```

Cada mudança no dicionário cria uma versão. As extrações antigas ficam guardadas, e o que você já revisou é aproveitado na extração nova quando dá para comparar.
