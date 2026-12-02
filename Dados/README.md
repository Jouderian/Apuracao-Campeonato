# Dados das Competições por Ano

Cada subpasta `<ano>/` é dividida em três áreas para não misturar fontes humanas/brutas, extrações técnicas e relatórios finais, usando o sufixo da competição (`<competicao>` = `CCO` ou `CCOS`):

- `entradas/`: contém **apenas** o banco bruto do software de apuração (`HelgaDat<competicao>.mdb`/`.accdb`, ignorado pelo Git por LGPD), a planilha exportada do site de resultados do Helga quando uma etapa/percurso não tem banco utilizável (`exportadoSiteHelga<competicao>.xlsx`, versionada e congelada por SHA-256) e o documento Markdown humano de voluntários e penalidades (`voluntarios<competicao>.md`).
- `extraidos/`: armazena os arquivos `.json` higienizados extraídos automaticamente dos bancos Access (`etapasHelga<competicao>.json`, mais `etapasHelgaWeb<competicao>.json`, `percursosHelga<competicao>.json` e `parciaisHelga<competicao>.json`).
- `resultados/`: armazena os relatórios finais de classificação individual e por clubes gerados pelo motor de cálculo (`resultadoParcial<competicao>.pdf`, `resultadoIndividual<competicao>.(md|pdf)`, `resultadoClubes<competicao>.(md|pdf)` e `apuracaoCampeonato<competicao>.xlsx`).

Na raiz de `<ano>/` ficam a logo de cada edição (`logo<competicao>.*`) e a apresentação anual única com as estatísticas de participação (`apresentacao.pdf`), gerada por `python src/gerarApresentacao.py --ano <ano>` ([spec](../.agents/specs/apresentacao-anual/spec.md)).

Na pasta `brasoes/` na raiz de `Dados/` ficam as logos da FECORI (`FECORI.png`) e da CBO (`CBO.png`), além do brasão de cada clube (nomeado pela sigla em camelCase), usados nos PDFs finais e planilhas.

Os hashes SHA-256 dos bancos `.mdb`/`.accdb` originais ficam registrados em [`arquivosCongelados.sha256`](arquivosCongelados.sha256).
