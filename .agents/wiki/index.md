---
description: Índice da base de conhecimento do projeto — decisões arquiteturais (ADRs) e páginas técnicas.
---

# Base de Conhecimento

Última atualização: 2026-12-01

Índice das páginas da wiki. As decisões formais ficam em `decisions/` como ADRs; specs, planos e workflows continuam sendo a fonte de verdade de cada iniciativa.

## Decisões Arquiteturais (ADRs)

| ADR | Assunto | Resumo |
| :--- | :--- | :--- |
| [ADR-001](decisions/ADR-001-arquitetura-python-e-extracao-access.md) | Arquitetura Python e Extração Higienizada do Access | Uso de Python 3.12+, separação entre leitura ODBC do Access (`.mdb`/`.accdb`) e motor de cálculo puro, com proteção LGPD e hash SHA-256 |
| [ADR-002](decisions/ADR-002-licenciamento-polyform-noncommercial-e-relacao-com-o-regulamento.md) | Licenciamento PolyForm Noncommercial | Código sob PolyForm Noncommercial 1.0.0; regras esportivas permanecem das entidades e da CC BY 4.0 do repositório de regulamentos; licenças independentes |
| [ADR-003](decisions/ADR-003-sem-ano-de-nascimento-e-desempate-por-idade.md) | Sem ano de nascimento e desempate por idade | O ano de nascimento deixa de ser extraído e versionado (LGPD); o empate que dependeria da idade é sinalizado como não resolvido até o regulamento propor outro critério |
| [ADR-004](decisions/ADR-004-endurecimento-de-seguranca-e-cadeia-de-suprimentos.md) | Endurecimento de segurança e cadeia de suprimentos | Extração sem injeção no PowerShell, validação das entradas, `mypy`/`ruff`/`bandit` no CI, dependências com hash, Actions fixadas por SHA e revisão recorrente |
| [ADR-005](decisions/ADR-005-regulamento-por-ano-na-apuracao.md) | Regulamento por ano na apuração | Cada edição é apurada pelo regulamento do seu ano, com regras registradas por ano e competição; ano sem regras é recusado; interpretações adotadas onde o regulamento de 2025 é omisso |
| [ADR-006](decisions/ADR-006-planilha-do-site-helga-como-fonte-complementar.md) | Planilha do site do Helga como fonte complementar | Etapas com banco perdido ou sem resultados usam a planilha exportada do site (lista de partida e resultado), congelada por SHA-256 e conferida automaticamente |
| [ADR-007](decisions/ADR-007-resultado-oficial-publicado-prevalece.md) | O resultado oficial publicado prevalece (substituída) | Substituída pela ADR-008 |
| [ADR-008](decisions/ADR-008-regulamento-prevalece-sobre-o-publicado.md) | O regulamento prevalece sobre o publicado | A apuração segue estritamente o regulamento do ano, a pedido da FECORI; resultados publicados não vinculam; ícone do campeão é medalha; interpretações em ADR |
| [ADR-009](decisions/ADR-009-base-sqlite-gerada-para-analise-de-desempenho.md) | Base SQLite gerada para a análise de desempenho | JSON continuam a fonte oficial; base SQLite derivada (ignorada pelo Git), consultada só para leitura por script, com dicionário de dados em Markdown; sem dependência nova |
| [ADR-010](decisions/ADR-010-suporte-ao-ccos-e-nomenclatura-por-competicao.md) | Suporte ao CCOS e nomenclatura por competição | Sufixo `CCO`/`CCOS` em `Dados/<ano>/`, edição romana e terminologia em `RegrasRegulamento`, base SQLite multi-competição e apresentação anual única |
| [ADR-011](decisions/ADR-011-regras-do-ccos-no-motor-de-calculo.md) | Regras do CCOS no motor de cálculo | Sem teto de 3 atletas em clubes de 2023/2024, voluntários do CCOS sem mínimo de metade e desempates de 2024 e 2027 |
| [ADR-012](decisions/ADR-012-versionamento-bancos-access.md) | Versionamento dos bancos Access (`HelgaDat`) | Remoção de `.mdb` e `.accdb` do `.gitignore` após confirmação de ausência de dados sensíveis; bancos passam a ser versionados em `Dados/<ano>/entradas/` |
| [ADR-013](decisions/ADR-013-enquadramento-cbo-sem-ano-de-nascimento.md) | Enquadramento etário CBO sem ano de nascimento | Tabela Markdown auditável (`enquadramentoCBO<competicao>.md`) apenas com categoria CBO derivada, preservando a ADR-003 e sinalizando pendências da FECORI/SISCBO |

## Páginas Técnicas

| Página | Resumo |
| :--- | :--- |
| [Esquema do Banco Access](schema-access.md) | Mapeamento das tabelas, colunas e códigos de status do arquivo `.mdb`/`.accdb` do software de apuração |
| [Dicionário de dados da análise de desempenho](dicionario-dados-analise.md) | Tabelas, colunas, unidades, regras de leitura e consultas de exemplo da base SQLite de análise de desempenho |

## Onde mais procurar

| Assunto | Local |
| :--- | :--- |
| Visão, atores e restrições do projeto | [`specs/project-vision/spec.md`](../specs/project-vision/spec.md) |
| Specs e a situação de cada uma | [`specs/index.md`](../specs/index.md) |
| Regras gerais e convenções de Git | [`rules/rules.md`](../rules/rules.md) |
| Padrões de código e arquitetura limpa | [`rules/code-standards.md`](../rules/code-standards.md) |
| Como atualizar o repositório remoto | [`workflows/atualizar-repositorio.md`](../workflows/atualizar-repositorio.md) |
| Como importar uma etapa e calcular resultados | [`workflows/apurar-etapa.md`](../workflows/apurar-etapa.md) |
| Como gerir *issues* | [`workflows/gestao-issues.md`](../workflows/gestao-issues.md) |
| Como revisar a segurança de forma recorrente | [`workflows/revisao-seguranca.md`](../workflows/revisao-seguranca.md) |

