# Crivo

**Da pergunta de pesquisa a uma revisão que você consegue acompanhar.**

Encontre artigos, organize as evidências e registre por que cada estudo entra
ou sai da sua revisão. O Crivo roda no seu computador, com busca no OpenAlex e
um fluxo de revisão de escopo. Trabalhe em português ou inglês, por conta própria
ou com a ajuda de um agente de IA.

[Read in English](README.md)

## Comece com este prompt

Abra este projeto no seu agente de programação com IA, substitua **[SEU TEMA]**
e cole:

```text
Me ajude a começar uma revisão de escopo sobre [SEU TEMA] usando o Crivo.
Faça as perguntas essenciais para definir o escopo e me ajude a formular
uma pergunta de pesquisa, critérios de inclusão/exclusão e uma consulta
no OpenAlex. Crie uma rodada piloto nomeada e abra o espaço local para
que eu confira essas escolhas antes da busca. Explique cada etapa em
linguagem simples.
```

Seu tema pode ser, por exemplo, *como estudantes universitários usam IA generativa
na escrita*, *calor urbano e saúde pública* ou *exposição política em plataformas
de vídeo*. Você pode começar com uma ideia inicial e refiná-la com seu agente.

**Use o agente de sua preferência.** O Crivo oferece ferramentas estruturadas e
um registro do trabalho; ele não inclui um modelo de IA nem exige uma assinatura
de modelo. A interface também funciona sem agente. Se você usar um serviço de IA
externo, o material compartilhado com ele segue a política de dados desse serviço.

## Um caminho mais claro pela literatura

| O que você quer fazer | Como o Crivo ajuda |
|---|---|
| Transformar um tema em uma revisão viável | Reúna pergunta, critérios e consulta em uma rodada nomeada. |
| Encontrar um conjunto inicial de artigos | Busque no OpenAlex ou importe registros que você já tem. |
| Gastar menos tempo com duplicatas | Confira correspondências e vincule duplicatas de forma reversível. |
| Ler e decidir com contexto | Registre decisões, notas, trechos de evidência e incertezas. |
| Mudar de ideia sem perder o trabalho | Preserve decisões anteriores e crie novas versões do protocolo. |
| Explicar como chegou aos resultados | Exporte registros, proveniência das fontes e histórico de decisões. |

O primeiro objetivo é um **piloto pequeno que você consiga conferir**, não uma
revisão pronta. Teste a consulta, leia alguns registros e refine o escopo em uma
nova rodada quando necessário. O Crivo mantém essas versões separadas.

## Prefere começar por conta própria?

Na pasta do projeto, com Python 3.11 ou superior instalado:

```sh
python -m crivo serve
```

Abra **<http://127.0.0.1:8765>**. Ao executar a partir desta pasta, você não precisa
de conta no Crivo, etapa de instalação ou pacotes adicionais de execução.

1. **Crie uma rodada.** Escolha um nome e descreva sua pergunta e seus critérios.
2. **Traga os artigos.** Use Buscar no OpenAlex ou importe um arquivo JSON.
3. **Faça a triagem.** Confira duplicatas, leia os registros e salve suas avaliações.

Quer experimentar antes de fazer uma busca real? Crie uma rodada e importe
[`examples/records.json`](examples/records.json). São seis registros **fictícios**,
incluindo uma duplicata, para explorar o fluxo sem uma chave de API.

O editor de protocolo usa JSON. Seu agente pode ajudar a preenchê-lo; o
[protocolo de exemplo](examples/openalex-protocol.json) também serve de ponto de
partida. Seus dados ficam em `.workspace/crivo.sqlite`, fora do Git. O servidor
aceita apenas conexões locais. Ao executar uma busca, a consulta é enviada ao OpenAlex.

## Busca no OpenAlex

Configure `OPENALEX_API_KEY` no ambiente local para paginação. Nunca coloque a
chave no protocolo, em um prompt ou no repositório. Use **Buscar no OpenAlex**
para executar uma consulta nomeada da rodada. Limites padrão: 100 registros por
página, 10 páginas e 1.000 resultados. Uma busca incompleta não é importada como
se estivesse concluída. [Detalhes do conector](docs/openalex.md).

## Um núcleo local, uma aplicação separada

Este é o núcleo com licença MIT; o acesso ao repositório continua privado por
enquanto. Contas, convites e hospedagem pertencem à aplicação desenvolvida
separadamente. O núcleo oferece o fluxo de revisão, OpenAlex, CLI/API e extensões.

A ferramenta apoia seu julgamento, sem alegar conformidade automática com JBI
ou PRISMA. Incerteza não equivale a exclusão; avançar para o texto completo não
é inclusão definitiva. As anotações usam trechos e referências de página, sem
visualizador de PDF embutido.

[Documentação técnica e comandos](README.md#openalex) ·
[Arquitetura](docs/architecture.md) · [API](docs/api.md)
