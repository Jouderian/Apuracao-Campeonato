---
description: Decisões e interpretações normativas para mapear os regulamentos do CCOS (2023, 2024 e 2027) no motor de cálculo, seguindo estritamente o texto de cada edição.
---

# ADR 011: Regras do CCOS no motor de cálculo (2023, 2024 e 2027)

> Registrada em 2026-11-29. Complementa a [ADR-005](ADR-005-regulamento-por-ano-na-apuracao.md) e a [ADR-010](ADR-010-suporte-ao-ccos-e-nomenclatura-por-competicao.md).

## Contexto

Para suportar a apuração do **Campeonato Cearense de Orientação Sprint (CCOS)** nas edições de 2023 (XI CCOS), 2024 (XII CCOS) e 2027 (XIII CCOS, em elaboração no repositório [Regulamentos-de-Orientacao](https://github.com/Jouderian/Regulamentos-de-Orientacao)), os regulamentos apresentam diferenças estruturais em relação ao CCO:

1. **Clubes no CCOS 2023 e 2024 (Art. 39):** o texto determina que *"a classificação por clube se dará pelo somatório dos pontos conquistados em cada percurso conforme Art. 37 deste regulamento"*, sem mencionar limite de 3 atletas por categoria. Já no regulamento unificado de 2026/2027 (Art. 35), o limite de 3 atletas filiados à CBO aplica-se a ambas as competições.
2. **Voluntários no CCOS:** em 2023 e 2024 (Art. 21 e Art. 37, §§ 3º–5º), não há exigência de mínimo de percursos para o voluntário receber a média (a exigência de metade dos percursos no Art. 41, § 1º trata apenas da premiação final). Em 2027 (Art. 33, § 2º), a média do CCOS é calculada com base nos outros percursos do mesmo evento, sem o mínimo do § 1º (exclusivo do CCO).
3. **Desempate individual no CCOS 2024:** o mesmo regulamento traz dois dispositivos conflitantes — Art. 25, Parágrafo Único (`1ºs lugares → último percurso → empate definitivo`) na seção de cronometragem/percurso, e Art. 38, Parágrafo Único (`1ºs lugares → último confronto direto → maior idade`) no capítulo específico *12. Da Apuração e Classificação do Campeonato*.
4. **Desempate individual no CCOS 2027:** no texto unificado de 2027 (ainda `em-elaboracao`), o § 2º (`último percurso → anteriores → maior idade`) está subordinado ao Art. 34, cujo *caput* é marcado como *Exclusivo do CCO*.

## Decisão

Seguindo a diretriz de **fidelidade estrita ao texto do regulamento** (sem impor limites não previstos na norma):

1. **Sem limite de atletas por categoria para clubes no CCOS 2023 e 2024:** `RegrasRegulamento` recebe `limiteAtletasPorCategoriaClube: int | None = 3`, definido como `None` em `REGRAS_CCOS_2023` e `REGRAS_CCOS_2024` (somam todos os atletas filiados à FECORI, Art. 6º c/c Art. 40) e `3` no CCO e no CCOS 2027 (Art. 35, filiados à CBO).
2. **Voluntários no CCOS sem trava de metade das etapas:** `RegrasRegulamento` recebe `voluntarioExigeMinimoMetade: bool = True`, definido como `False` para o CCOS (2023, 2024 e 2027). Para 2023 e 2024, adota-se o divisor `todasAsOutras` com arredondamento a 2 casas (mesma interpretação do CCO 2024/2025 na ADR-005); para 2027, adota-se `inscritas` (Art. 33, § 2º). A elegibilidade à premiação final continua exigindo metade dos percursos (`minimoMetadeArredondaPara="cima"` em 2023/2024 e `"baixo"` em 2027).
3. **Desempate individual no CCOS 2024:** adota-se o **Art. 38, Parágrafo Único** (`primeirosLugares` + último confronto direto, com maior idade sinalizada pela [ADR-003](ADR-003-sem-ano-de-nascimento-e-desempate-por-idade.md)), por estar no capítulo específico da classificação final do campeonato e manter coerência com o CCOS 2023 e o CCO 2024.
4. **Desempate individual no CCOS 2027:** enquanto o texto de 2027 estiver em elaboração, adota-se `ultimoPercurso` (critério do Art. 34, § 2º, que já usa a expressão *"último percurso"*), recomendando-se ajustar a redação no repositório de regulamentos antes da publicação para tirar o § 2º da marcação *Exclusivo do CCO*.
5. **Sem descarte no CCOS:** `etapasRealizadasParaDescarte = None` em 2023, 2024 e 2027.

## Consequências

- **Positivas:** o cálculo de clubes de 2023 e 2024 respeita exatamente a ausência de teto no Art. 39; voluntários do CCOS não ficam zerados pela trava de metade do CCO; nenhuma regra é herdada sem amparo no texto do ano.
- **Negativas / Atenção:** se a FECORI alterar o texto de 2027 antes da publicação ou decidir pelo Art. 25 em 2024, basta atualizar os respectivos campos em `src/motorCalculo/regulamentos.py`.
