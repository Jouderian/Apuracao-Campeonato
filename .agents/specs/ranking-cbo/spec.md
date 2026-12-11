---
description: Especificação da apuração, reposicionamento de categorias aglutinadas (ROP 32.4.1) e exportação da planilha modelo ROP 21.5.5 para envio ao Ranking Nacional da CBO.
status: ativa
---

# Especificação: Envio de Resultados para o Ranking Nacional da CBO

## O Quê
Pipeline automatizado e reutilizável (a partir de 2026, consolidando **CCO**, **CCOS** e **Eventos Municipais** do ano) que lê a apuração estadual do motor ([`scoring-engine`](../scoring-engine/spec.md)) e o enquadramento etário auditável (`Dados/<ano>/entradas/enquadramentoCBO.md`), reposiciona as categorias aglutinadas no padrão CBO, calcula a pontuação de Ranking Nacional e gera a planilha anual padronizada de cadastro CBO com a aba `descritivoEtapas` e as abas de resultado presentes no ano (`estadualFloresta`, `estadualSprint`, `municipalFloresta`, `municipalSprint`), além do resumo detalhado em `.md` (`Dados/<ano>/resultados/resultadosRankingCBO.xlsx` e `Dados/<ano>/resultados/resultadosRankingCBO.md`).

## Por Quê
As **Regras de Orientação Pedestre (ROP 2026)** determinam que as federações estaduais enviem à CBO até **20 de dezembro** os resultados dos campeonatos estaduais e municipais, por modalidade (Floresta e Sprint), com as categorias aglutinadas já reposicionadas no padrão de idade da CBO (**ROP 21.4.3**, **21.5.4**, **32.4.1** e **32.4.2**). Resultados não reposicionados são desconsiderados para o Ranking Nacional. Automatizar esse processo reduz trabalho manual, garante reprodutibilidade e preserva as restrições de LGPD da [ADR-003](../../wiki/decisions/ADR-003-sem-ano-de-nascimento-e-desempate-por-idade.md).

## Contexto 2026
- **Modalidade aplicável:** apenas **CCO (Floresta / RNO)**, pois o **CCOS 2026** foi cancelado pela FECORI em set/2026.
- **Mínimo de percursos:** o XX CCO teve 4 etapas com 1 descarte (3 etapas somadas), atendendo ao mínimo de 3 percursos no somatório final (**ROP 21.1.5** e **32.2**).
- **Eventos Municipais (EM):** não houve eventos municipais válidos em 2026 (confirmado pelo usuário em 2026-12-01).
- **Eventos de Ranking Nacional (ERN / Elite):** em conversa com a FECORI, confirmou-se que não foi identificada nenhuma etapa válida para ERN em 2026 (confirmado pelo usuário em 2026-12-01).

## Regras Normativas (ROP 2026)

1. **Prazo e Separação por Modalidade (ROP 21.1.1, 21.4.3 e 21.5.4):**
   - Envio anual até **20 de dezembro**, separado por modalidade (`CCO` para Floresta / RNO e `CCOS` para Sprint / RNS).
   - O campeonato estadual só é válido para o Ranking Nacional se houver no mínimo **3 percursos no somatório do resultado final** (**ROP 21.1.5** e **32.2**).

2. **Escopo de Categorias (ROP 21.3 e 21.5):**
   - A tabela do modelo **ROP 21.5.5** contempla exclusivamente categorias competitivas de grau **A** e **B**.
   - Categorias de grau **N** (Novatos), **Acompanhadas** (`HN1..3`, `DN1..3`) e percursos **Abertos** ficam de fora.
   - Categorias **Elite** (`H/D21E`) seguem o **Apêndice 6** da ROP (apenas eventos/etapas indicados como ERN à CBO até 20/dez do ano anterior, com fórmula N3 Sport Points) e ficam fora desta entrega.

3. **Elegibilidade do Atleta (ROP 21.1.4 e Art. 39, § 1º estadual):**
   - Pontuam no Ranking Nacional apenas atletas **filiados à CBO** (`clubeFiliadoCBO == True` e `cbo < 100000`, após as unificações de `voluntarios<competicao>.md`) e classificados com pontuação positiva no resultado estadual válido (`categoriaValidaFinal == True` e `pontuacaoTotal > 0`).
   - A exigência de metade das etapas para premiação estadual (Art. 39, § 1º do Regulamento Cearense 2026) **não** impede o envio da pontuação do atleta para o Ranking Nacional da CBO.
   - Quando a lista oficial exportada do SISCBO (`--planilha-cbo`) é consultada no pré-preenchimento, atletas ausentes dela, sem situação `Ativa`, ou com código provisório (`>= 100000`) sem número CBO oficial (`< 100000`) na lista são marcados como `EXCLUIDO_NAO_FILIADO` (**ROP 21.1.4**) e ficam fora da listagem oficial do Ranking CBO. Caso um código provisório possua CBO oficial ativo na lista por nome, fica sinalizado como `PENDENTE_SISCBO` até confirmação/unificação.

4. **Validação de Faixa Etária (ROP 2.2, 2.3 e 2.11):**
   - Conforme **ROP 2.11**, o atleta que competir em categoria fora dos limites de idade permitidos pelas regras **2.2** e **2.3** tem seus pontos desconsiderados para o Ranking CBO (`EXCLUIDO_ROP_2_11`).

5. **Reposicionamento de Categorias Aglutinadas (ROP 2.1.4, 32.4.1 e 32.4.2):**
   - Categorias de mapeamento direto convertem para o padrão CBO mantendo o grau (`A` ou `B`):
     - `H/D Adulto A|B` → `H/D21A|B`
     - `H/D Junior A|B` → `H/D20A|B`
     - `H/D Infant B` → `H/D12B`
     - VIP sem aglutinação (`H/D65..95 A|B`) → mantém o mesmo código (`H65A`, `D65B`, `D80B`, etc.).
   - Categorias aglutinadas multi-faixa (`Juven` → 14/16/18; `Master` → 35/40; `Sênior` → 45/50; `Vet` → 55/60) são divididas nas categorias padrão CBO conforme o enquadramento registrado em `enquadramentoCBO.md`.
   - Dentro de cada categoria padrão CBO resultante, preserva-se a **ordem relativa** da classificação final estadual (com os critérios de desempate do estadual; empates que persistam seguem a **ROP 19.6**, deixando desocupada a colocação seguinte).
   - **Critério na ROP 2.2/2.3 vs. 32.4.1:** quando a faixa natural do atleta estiver fora da categoria aglutinada disputada (permitido pelas regras **2.2** e **2.3**), o enquadramento utiliza a **faixa padrão CBO mais próxima da idade atual dentre as faixas válidas da categoria aglutinada** ([ADR-013](../../wiki/decisions/ADR-013-enquadramento-cbo-sem-ano-de-nascimento.md)). Casos ainda dependentes de decisão formal da federação podem ser marcados como `PENDENTE_FECORI`.

6. **Pontuação Estadual Enviada à CBO (ROP 21.5.1):**
   - Sobre a colocação final **reposicionada** em cada categoria padrão CBO, aplica-se a tabela:
     - 1º ao 26º colocados: `40, 37, 35, 33, 32, 31, 30, 29, 28, 27, 26, 25, 24, 23, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11`.
     - 27º colocado em diante (classificado): `10` pontos.

7. **Eventos Municipais — EM (ROP 21.4.1, 21.4.3 e 21.5.5):**
   - O motor suporta entrada opcional de participações em Eventos Municipais válidos (`5` pontos por etapa, até `4` etapas, máximo de `20` pontos por atleta em categorias A/B).
   - Quando não houver eventos municipais válidos no ano (caso de 2026), as colunas `EM 1ª..4ª etapa` e `EM TOTAL` são preenchidas com `0`.

8. **Totais e Posição no Ranking Estadual (ROP 21.5.5):**
   - `Pontos Enviados a CBO` = `Pontos Class. Estadual` + `EM TOTAL`.
   - `Posição Ranking Estadual` é atribuída por ordem decrescente de `Pontos Enviados a CBO` dentro de cada categoria padrão CBO (usando a colocação estadual reposicionada como desempate em caso de igualdade).

## Formato de Entrada: `Dados/<ano>/entradas/enquadramentoCBO.md`

Conforme a [ADR-013](../../wiki/decisions/ADR-013-enquadramento-cbo-sem-ano-de-nascimento.md), nenhum arquivo versionado pode conter `anoNascimento` ou data de nascimento. O enquadramento etário é unificado por ano em `enquadramentoCBO.md` (atendendo `CCO`, `CCOS` e eventuais outros eventos da temporada) e registrado em Markdown auditável:

- **Tabela principal:** `| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |`
- **Valores permitidos para `Status`:**
  - `OK`: categoria padrão CBO validada para inclusão no envio.
  - `PENDENTE_SISCBO`: dado faltante no Helga ou CBO provisório aguardando consulta no SISCBO.
  - `PENDENTE_FECORI`: definição normativa pendente pela FECORI (ex.: ROP 2.3 vs. 32.4.1).
  - `EXCLUIDO_ROP_2_11`: excluído por competir fora dos limites de idade (**ROP 2.11**).
  - `EXCLUIDO_NAO_FILIADO`: excluído por não constar com filiação oficial ativa (`< 100000`) na lista do SISCBO (**ROP 21.1.4**).
- **Seção opcional de ajustes manuais:** `## Ajustes de Enquadramento CBO` listando `| CBO | Categoria Estadual | Categoria CBO | Motivo / Decisão |` para adequações formais ou correções de enquadramento (ex.: reposicionamento em categoria aglutinada). Ao regenerar com `--gerar-enquadramento`, os ajustes são preservados e aplicados automaticamente na tabela principal (`Status = OK` e `Observação` com o motivo registrado); na leitura, prevalecem sobre a linha correspondente da tabela principal.
- **Seção opcional de municipais:** `## Eventos Municipais Válidos (ROP 21.4)` listando `| CBO | Categoria CBO | Etapa 1 | Etapa 2 | Etapa 3 | Etapa 4 |` (formato legado padrão, assumindo modalidade `FLORESTA`) ou com colunas opcionais identificadas pelo cabeçalho (`Modalidade` em `FLORESTA`/`SPRINT`, `Atleta`, `Clube`, `Categoria Regional`) — ausente ou vazia quando não houver EM válidos no ano.
- **Seção opcional de etapas municipais:** `## Etapas de Eventos Municipais (ROP 21.4)` listando `| Modalidade | Etapa | Data | Local | Descrição | Clube Organizador |` para detalhar na aba `descritivoEtapas` os eventos municipais válidos do ano (validada sem colunas proibidas LGPD e sem duplicidade por `(Modalidade, Etapa)`).
- **Pré-preenchedor local (SISCBO Excel / Windows ODBC):** lê o ano de nascimento e a situação de filiação da planilha oficial exportada do SISCBO (`--planilha-cbo`, fonte primária) ou `YearOfBirth` do `HelgaDat<competicao>.mdb` apenas em memória para derivar a `Categoria CBO`, marcar `EXCLUIDO_NAO_FILIADO` quando ausente/sem filiação oficial ativa no SISCBO, sinalizar alertas etários e gerar/atualizar o Markdown preservando os ajustes manuais e sem nunca gravar ano/data de nascimento ou outros dados pessoais.

## Formato de Saída: Planilha Anual Padronizada CBO e Resumo Detalhado

- **Planilha Excel anual única (`Dados/<ano>/resultados/resultadosRankingCBO.xlsx`):**
  - Reúne todas as competições válidas do ano em abas dedicadas apenas à entrega (sem as abas auxiliares `cadastroRankingCBO`, `detalheROP2155` e `auditoriaPendencias`, cujo conteúdo detalhado permanece no resumo `.md`).
  - Primeira aba `descritivoEtapas`: apresenta o descritivo cronológico das etapas/percursos que compõem todas as abas de resultado presentes na planilha:
    - Linha 1 (`A1:F1` mesclado): `Descritivo das Etapas — Ranking CBO {ano}` (com o sufixo ` — RASCUNHO (NÃO OFICIAL)` no modo rascunho ou com pendências abertas; sem o sufixo em `--oficial` aprovado).
    - Linha 2 (`A2:F2` mesclado): subtítulo com ano, abas incluídas e resumo de etapas/percursos/descarte das competições presentes.
    - Linha 4 (cabeçalho) e linhas 5+: `Aba / Competição`, `Etapa`, `Data` (formato `DD/MM/AAAA`), `Local`, `Descrição`, `Clube Organizador`.
    - Notas finais abaixo da tabela indicando as abas incluídas e as abas omitidas por ausência de competições/eventos válidos no ano.
  - Abas de resultado (omitidas quando não houver competição/dados válidos no ano; em 2026 gera apenas `estadualFloresta`):
    1. `estadualFloresta` (Campeonato Estadual de Floresta — CCO)
    2. `estadualSprint` (Campeonato Estadual de Sprint — CCOS)
    3. `municipalFloresta` (Eventos Municipais de Floresta)
    4. `municipalSprint` (Eventos Municipais de Sprint)
  - Layout uniforme de cada aba de resultado presente:
    - Linha 1 (`B1:F1` mesclado): `Planilha para Cadastro de Resultado Ranking\n{rotuloModalidade}` (`Estadual Floresta`, `Estadual Sprint`, `Municipal Floresta` ou `Municipal Sprint`), com a logo da **FECORI** em `A1` (`5,35 cm x 1,2 cm`, esquerda) e a logo da **CBO** em `G1` (`68 x 68 px`, direita).
    - Linha 2 (`B2:F2` mesclado): título da competição (ex.: `XX Campeonato Cearense de Orientação`).
    - Linha 3 (`A3:G3`): exatamente 7 colunas na ordem `Class.`, `CBO`, `Atleta`, `Clube`, `Categoria\nRegional`, `Categoria\nNacional`, `Pontos\nRanking` (sem a coluna `Federação`).
    - Linhas 4+: tabela contínua ordenada por `Categoria Nacional` (`chaveOrdenacaoCategoriaCBO`) e `Class.` crescente (`1, 2, 3...`). Nas abas estaduais (`estadualFloresta` / `estadualSprint`), `Class.` corresponde à colocação estadual reposicionada (**ROP 32.4.1** e **19.6**) e `Pontos Ranking` à pontuação estadual enviada à CBO (**ROP 21.5.1**, tabela `40..11/10`). Nas abas municipais (`municipalFloresta` / `municipalSprint`), `Pontos Ranking` corresponde à pontuação de Eventos Municipais válidos (**ROP 21.4.1**, `5` pontos por etapa, teto `20`) e `Class.` à classificação por pontuação municipal dentro da categoria (**ROP 19.6**).
  - Todas as abas são geradas com as linhas de grade ocultas (`showGridLines = False`).
  - Todas as células textuais vindas de fontes externas passam por sanitização contra injeção de fórmulas (`sanitizarCelulaExcel`, conforme [`code-standards.md`](../../rules/code-standards.md)).
- **Resumo Markdown anual único (`Dados/<ano>/resultados/resultadosRankingCBO.md`):** espelho legível com a seção `## Descritivo das Etapas`, uma seção por aba presente no ano com a tabela de 7 colunas (`Class. | CBO | Atleta | Clube | Categoria Regional | Categoria Nacional | Pontos Ranking`), o sub-bloco de detalhamento por etapa (**ROP 21.5.5**) para cada competição estadual e a seção `## Auditoria e Pendências`.
- **Modos de execução da CLI (`src/gerarRankingCBO.py`):**
  - `--competicao` aceita `TODAS` (padrão, consolidando `CCO` e `CCOS` com dados extraídos no ano), `CCO` ou `CCOS`.
  - Padrão (rascunho): gera a planilha e o Markdown sinalizando todas as pendências no terminal e na seção `## Auditoria e Pendências` do Markdown, mantendo ` — RASCUNHO (NÃO OFICIAL)` em `descritivoEtapas!A1` e no título do Markdown.
  - `--oficial`: **recusa** a geração se não houver nenhuma aba válida, se houver qualquer atleta elegível A/B com status `PENDENTE_SISCBO` ou `PENDENTE_FECORI`, se alguma competição estadual incluída tiver menos de 3 percursos no somatório final (**ROP 21.1.5**) ou se faltar `enquadramentoCBO.md`; quando aprovado sem pendências, gera `descritivoEtapas!A1` e o Markdown sem o sufixo ` — RASCUNHO (NÃO OFICIAL)`.

## Arquitetura Prevista (Clean Architecture)

Seguindo [`code-standards.md`](../../rules/code-standards.md):
- `src/extracaoAccess/enquadramentoCBO.py`: leitor/validador puro do Markdown `enquadramentoCBO.md` (incluindo municipais por modalidade e etapas municipais) e pré-preenchedor opcional via planilha SISCBO (`--planilha-cbo`) ou ODBC (somente derivação da categoria CBO em memória, sem exportar ano de nascimento).
- `src/motorCalculo/rankingCBO.py`: funções puras e determinísticas para filtragem A/B, reposicionamento (ROP 32.4.1), tabela de pontuação CBO (ROP 21.5.1), cômputo de EM (ROP 21.4.1), ranqueamento final e consolidação anual por abas (`consolidarRankingAnualCBO`), sem acesso a banco ou disco.
- `src/relatorios/geradorExcelRankingCBO.py`: formatação da planilha anual `.xlsx` (`descritivoEtapas` + abas presentes de `estadualFloresta`, `estadualSprint`, `municipalFloresta`, `municipalSprint`) com `sanitizarCelulaExcel` e geração do resumo `.md` com memória ROP 21.5.5 e auditoria.
- `src/gerarRankingCBO.py`: ponto de entrada CLI (`--ano`, `--competicao` [padrão `TODAS`], `--oficial`, `--gerar-enquadramento`, `--planilha-cbo`, `--sem-odbc`).
- `tests/test_ranking_cbo.py`: testes unitários e de integração (incluindo propriedades de sanitização e recusa de dados pessoais).

## Fora de Escopo
- Cálculo N3 Sport Points de categorias Elite (`H/D21E`, **Apêndice 6** da ROP) — não houve etapa válida para ERN em 2026 (confirmado com a FECORI em 2026-12-01).
- Alteração de pontuação, descarte, desempate ou classificação de clubes do campeonato estadual ([`scoring-engine`](../scoring-engine/spec.md)).
- Exportação automática para o portal da CBO (o envio continua sob responsabilidade da FECORI até 20/dez).

## Critérios de Aceitação
- [x] `ADR-013` registrada e referenciada nos índices.
- [x] Leitor e pré-preenchedor de `enquadramentoCBO.md` em `src/extracaoAccess/enquadramentoCBO.py`, recusando qualquer campo de ano/data de nascimento ([ADR-003](../../wiki/decisions/ADR-003-sem-ano-de-nascimento-e-desempate-por-idade.md)).
- [x] Motor puro em `src/motorCalculo/rankingCBO.py` cobrindo filtro A/B, filiação CBO, ROP 2.11, desaglutinação (ROP 32.4.1), tabela 40..11/10 (ROP 21.5.1), empates (ROP 19.6) e Eventos Municipais (ROP 21.4.1).
- [x] Exportação Excel no modelo ROP 21.5.5 e resumo Markdown em `src/relatorios/geradorExcelRankingCBO.py` com sanitização de células.
- [x] CLI `src/gerarRankingCBO.py` validando mínimo de 3 percursos (ROP 21.1.5) e bloqueando `--oficial` quando houver pendências abertas.
- [x] Cobertura completa de testes em `tests/test_ranking_cbo.py` e aprovação integral de `python .agents/scripts/verificar-projeto.py`.
