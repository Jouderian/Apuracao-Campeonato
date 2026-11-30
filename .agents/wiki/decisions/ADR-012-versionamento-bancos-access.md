---
description: Decisão de remover .mdb e .accdb do .gitignore e versionar os bancos HelgaDat no repositório, pois não contêm dados pessoais sensíveis.
---

# ADR 012: Versionamento dos Bancos Access (`HelgaDat`)

> Registrada em 2026-11-29. Atualiza o item 3 da [ADR-001](ADR-001-arquitetura-python-e-extracao-access.md) e o item 2a da [ADR-010](ADR-010-suporte-ao-ccos-e-nomenclatura-por-competicao.md).

## Contexto
- A [ADR-001](ADR-001-arquitetura-python-e-extracao-access.md) bloqueou arquivos `.mdb` e `.accdb` no `.gitignore` por precaução de LGPD, assumindo que os bancos brutos pudessem conter CPF, RG, endereço, telefone ou e-mail de atletas.
- Em análise de todos os arquivos `HelgaDat` fornecidos pela FECORI, constatou-se que nenhum deles contém informações pessoais sensíveis: trazem exclusivamente dados da competição em si e informações já públicas a respeito dos atletas.

## Decisão
1. **Remoção do `.gitignore`:** as extensões `*.mdb` e `*.accdb` são removidas do [`.gitignore`](../../../.gitignore), permanecendo apenas os arquivos de *lock* temporários (`*.ldb` e `*.laccdb`).
2. **Versionamento em `Dados/<ano>/entradas/`:** os bancos `HelgaDat<competicao>.mdb`/`.accdb` passam a ser versionados junto com as demais entradas da competição (`exportadoSiteHelga<competicao>.xlsx` e `voluntarios<competicao>.md`).
3. **Preservação do restante da arquitetura:** permanecem inalterados o congelamento por SHA-256 em [`Dados/arquivosCongelados.sha256`](../../../Dados/arquivosCongelados.sha256), a extração para JSON em `Dados/<ano>/extraidos/` (para que o motor e o CI em Linux continuem independentes de driver ODBC) e a recusa de `anoNascimento` nos JSONs ([ADR-003](ADR-003-sem-ano-de-nascimento-e-desempate-por-idade.md)).

## Consequências
- **Positivas:** o repositório passa a guardar a fonte primária completa de cada competição, dispensando cópia manual entre máquinas ou *worktrees* e permitindo auditoria direta dos bancos Access.
- **Atenção:** caso um banco futuro passe a incluir dados pessoais sensíveis, deverá ser higienizado antes de ser versionado.
