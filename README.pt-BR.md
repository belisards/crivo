# Crivo core

**Ferramenta local de revisão de literatura.** Interface em português e inglês,
CLI/API JSON e OpenAlex como único conector de busca incluído. Python 3.11+,
licença MIT e nenhuma dependência de execução. Repositório privado por enquanto.

```sh
python -m crivo serve
```

Abra <http://127.0.0.1:8765>. O espaço de revisão abre diretamente, sem conta ou
login. O servidor aceita apenas conexões locais. Os dados ficam em
`.workspace/crivo.sqlite`, fora do Git.

## Núcleo e aplicação são projetos separados

O núcleo inclui rodadas versionadas, critérios e consultas congeladas, método de
revisão de escopo, anotações com histórico, deduplicação reversível, proveniência,
exportação e integração com OpenAlex. A aplicação privada depende do núcleo e
cuida de autenticação, convites, página inicial, hospedagem e futuras extensões.
O núcleo não conhece nem depende da aplicação.

Use **Buscar no OpenAlex** para executar uma consulta nomeada do protocolo.
Configure `OPENALEX_API_KEY` no ambiente local para paginação. Nunca salve a chave
nos parâmetros da revisão. Não é necessário criar conta no Crivo.

```sh
python -m crivo create 'piloto' examples/openalex-protocol.json
python -m crivo search RUN openalex openalex-baseline-en
```

Substitua RUN pelo ID retornado. Limites padrão: 100 registros por página,
10 páginas e 1.000 resultados. Uma busca que ultrapassa os limites ou falha na
paginação não é importada parcialmente. As respostas originais e a proveniência
da busca concluída ficam no arquivo de exportação.

`examples/records.json` oferece dados sintéticos para testar sem acesso à rede.
A ferramenta apoia a revisão sem alegar conformidade automática com JBI ou PRISMA.

[Documentação completa](README.md) · [OpenAlex](docs/openalex.md) ·
[Arquitetura](docs/architecture.md) · [API](docs/api.md)
