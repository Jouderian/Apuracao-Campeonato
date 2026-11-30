---
description: Decisão de suportar o CCOS em pasta única por ano com sufixo de competição nos arquivos, edição romana explícita em RegrasRegulamento, base SQLite multi-competição e apresentação anual única.
---

# ADR 010: Suporte ao CCOS e nomenclatura por competição

> Registrada em 2026-11-29.

## Contexto

- A visão do projeto ([`project-vision`](../../specs/project-vision/spec.md)) prevê a apuração do **CCO** e do **CCOS**, mas as convenções iniciais assumiam apenas o CCO:
  - Arquivos de entrada, extração, planilha de apuração e apresentação sem identificador de competição (`HelgaDat.mdb`, `exportadoSiteHelga.xlsx`, `etapasHelga<ano>.json`, `etapasHelgaWeb<ano>.json`, `percursosHelga<ano>.json`, `parciaisHelga<ano>.json`, `apuracaoCampeonato<ano>.xlsx`, `apresentacao<ano>.pdf`).
  - Edição em algarismo romano calculada linearmente (`ano - 2006`), incompatível com o CCOS (XI em 2023, XII em 2024, não realizado em 2025 pelo CamBOS e cancelado em 2026, XIII em 2027) e com o CCO anterior a 2022.
  - Base SQLite de análise de desempenho (`analiseCCO.sqlite`, [ADR-009](ADR-009-base-sqlite-gerada-para-analise-de-desempenho.md)) sem coluna de competição nas tabelas e chaves primárias.
  - Apresentação anual ([`apresentacao-anual`](../../specs/apresentacao-anual/spec.md)) fixa na competição `"CCO"`.
- No repositório complementar [Regulamentos-de-Orientacao](https://github.com/Jouderian/Regulamentos-de-Orientacao), CCO e CCOS convivem na mesma pasta do ano (`Documentos/<ano>/`), diferenciados pelo sufixo `CCO`/`CCOS` no nome de cada arquivo, com um único manifesto `arquivosCongelados.sha256` e numeração romana explícita por edição efetivamente realizada.
- Na apuração estadual, os dados do CCO e do CCOS vêm de bancos `.mdb`/`.accdb` separados no Helga.

## Decisão

1. **Pasta única `Dados/<ano>/` com sufixo `CCO` ou `CCOS` nos arquivos por competição:**
   - `entradas/`: `HelgaDat<competicao>.mdb`/`.accdb` (bancos separados por competição, versionados conforme [ADR-012](ADR-012-versionamento-bancos-access.md)), `exportadoSiteHelga<competicao>.xlsx` (quando usada, [ADR-006](ADR-006-planilha-do-site-helga-como-fonte-complementar.md)) e `voluntarios<competicao>.md`.
   - `extraidos/`: `etapasHelga<competicao>.json`, `etapasHelgaWeb<competicao>.json`, `percursosHelga<competicao>.json` e `parciaisHelga<competicao>.json` (sem `<ano>` redundante no nome do arquivo, pois a pasta mãe já identifica o ano).
   - `resultados/`: `apuracaoCampeonato<competicao>.xlsx`, `resultadoParcial<competicao>.pdf`, `resultadoIndividual<competicao>.(md|pdf)` e `resultadoClubes<competicao>.(md|pdf)`.
   - Raiz de `Dados/<ano>/`: `logo<competicao>.*` e `apresentacao.pdf` (única no ano, sem repetir `<ano>` no nome).
2. **Manifesto SHA-256 (`Dados/arquivosCongelados.sha256`):** mantém o formato `<sha256>  <ano>/<nomeArquivo>` (ex.: `2024/HelgaDatCCO.mdb`, `2024/HelgaDatCCOS.mdb`, `2025/exportadoSiteHelgaCCO.xlsx`).
3. **Numeração romana e metadados explícitos em `RegrasRegulamento`:** a edição romana (`edicaoRomana`), o nome completo da competição e a unidade (`Etapa` no CCO, `Percurso` no CCOS) passam a ser registrados explicitamente por par `(ano, competicao)` em [`src/motorCalculo/regulamentos.py`](../../../src/motorCalculo/regulamentos.py), substituindo o cálculo linear `ano - 2006` e seguindo o critério de edições realizadas do repositório de regulamentos ([ADR-005](ADR-005-regulamento-por-ano-na-apuracao.md)).
4. **Base SQLite multi-competição ([ADR-009](ADR-009-base-sqlite-gerada-para-analise-de-desempenho.md)):** a base derivada passará a incluir a coluna `competicao` (`'CCO'` ou `'CCOS'`) em todas as tabelas, views e chaves primárias, evitando colisão de `competitionId` e `percursoId` entre os bancos separados do mesmo ano.
5. **Apresentação anual única (`Dados/<ano>/apresentacao.pdf`):** reúne as estatísticas de participação de todas as competições oficiais realizadas no ano (CCO e, quando houver, CCOS), mantendo fora a classificação de clubes.
6. **Sigilo de clubes:** a regra de sigilo do resultado de clubes do ano vigente em [`rules.md`](../../rules/rules.md) aplica-se igualmente a `resultadoClubesCCOS.*` e `apuracaoCampeonatoCCOS.xlsx`.
7. **Implantação incremental (PRs 1 a 4):**
   - **PR 1 (este documento e specs):** registra esta ADR e atualiza regras e specs ([`scoring-engine`](../../specs/scoring-engine/spec.md), [`analise-desempenho`](../../specs/analise-desempenho/spec.md), [`apresentacao-anual`](../../specs/apresentacao-anual/spec.md) e [`web-results-ingestion`](../../specs/web-results-ingestion/spec.md)).
   - **PR 2:** migra os arquivos existentes em `Dados/` e `arquivosCongelados.sha256` para o sufixo `CCO`, adiciona `--competicao` aos extratores e ajusta `verificar-projeto.py`.
   - **PR 3:** move `edicaoRomana`, metadados e flag de mínimo de voluntários para `RegrasRegulamento`, mapeia os regulamentos do CCOS (resolvendo em ADR as ambiguidades normativas de 2023/2024 e 2026/2027) e parametriza relatórios.
   - **PR 4:** atualiza a base SQLite (`competicao`) e o dicionário de dados, e unifica CCO e CCOS em `apresentacao.pdf`.

## Consequências

- **Positivas:**
  - Espelha diretamente a organização de `Documentos/<ano>/` do repositório `Regulamentos-de-Orientacao`, sem criar subpastas extras por competição.
  - Elimina colisões de nomes e IDs entre bancos separados do mesmo ano, mantendo um único manifesto `arquivosCongelados.sha256`.
  - Remove a dependência da fórmula linear de edição romana, tornando o motor fiel ao histórico real de edições realizadas.
  - Entrega ao Encontro de Orientistas uma apresentação anual única cobrindo as duas competições estaduais do ano.
- **Negativas / Atenção:**
  - A adoção do sufixo `CCO` exige uma renomeação pontual dos arquivos já versionados e das entradas correspondentes no manifesto SHA-256 (planejada para o PR 2), além da regeração da base SQLite no PR 4.
  - Pontos normativos do CCOS 2023/2024 (regra de top 3 e filiação em clubes no Art. 39, divergência entre Art. 25 e Art. 38 em 2024, e omissões sobre voluntários) exigem decisão formal registrada antes da primeira apuração do CCOS (PR 3).

## Revisão de 2026-11-29 (remoção do ano redundante em `Dados/<ano>/`)

Por decisão do apurador durante o PR 2, nenhum arquivo dentro de `Dados/<ano>/` repete o ano no nome (`etapasHelga<competicao>.json`, `etapasHelgaWeb<competicao>.json`, `percursosHelga<competicao>.json`, `parciaisHelga<competicao>.json`, `apuracaoCampeonato<competicao>.xlsx` e `apresentacao.pdf`), pois a pasta mãe já identifica o ano.
