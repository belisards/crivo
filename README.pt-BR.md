# Colmeia

Um espaço modular de revisão de literatura para pessoas e agentes de IA.
Código aberto, licença MIT, interface em português e inglês. Baseado no fluxo
de revisão de escopo de Adriano Belisario.

## Começar localmente

Requer Python 3.11 ou superior. Não há dependências de execução.

```sh
python -m colmeia serve
```

Abra <http://127.0.0.1:8765> e entre no espaço de trabalho. Crie uma rodada,
defina pergunta, critérios, consultas e versão. Importe uma lista JSON de artigos.
`examples/records.json` contém apenas dados sintéticos para demonstração.
Os dados locais ficam em `.workspace/colmeia.sqlite`.

## Recursos

- Rodadas nomeadas com parâmetros congelados e versionados.
- Método de revisão de escopo com avançar, incerto, contexto e excluir.
- Anotações, evidências e histórico de decisões preservado.
- Deduplicação conservadora e reversível, com proveniência das fontes.
- CLI e API JSON para agentes; extensões para métodos, buscas e autenticação.
- Contas por convite, sessões individuais e revogação de acesso.

O projeto público contém o código, não as bases ou contas da instância privada.
Na instância hospedada, todas as pessoas convidadas compartilham os dados do
mesmo espaço. Apenas a administração pode emitir convites e revogar acessos.
Convites normais expiram em 72 horas e podem ser usados uma única vez.
Não há cadastro público nem envio automático de convites por e-mail.

- [Página inicial](https://colmeia.omeu.website)
- [Espaço privado](https://colmeia.omeu.website/app)
- [Código-fonte](https://github.com/belisards/colmeia)
- [Documentação técnica e instalação](README.md)
- [Hospedagem e administração](docs/deployment.md)

A ferramenta apoia a revisão, sem alegar conformidade automática com JBI ou
PRISMA. Incerteza não equivale a exclusão; avançar não é inclusão definitiva.
