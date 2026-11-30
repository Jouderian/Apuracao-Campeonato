---
description: Apresentação anual única em PDF com as estatísticas de participação das competições do ano (CCO e CCOS), gerada dos JSON higienizados a cada ano importado.
status: ativa
---

# Especificação: Apresentação Anual das Competições (CCO e CCOS)

## O Quê
Um entregável anual único por edição: `Dados/<ano>/apresentacao.pdf`, uma apresentação 16:9 em **1920 × 1080** (Full HD; decisão do apurador em 2026-11-29, pois 960 × 540 estava fora do padrão) com as estatísticas de participação das competições oficiais realizadas no ano (**CCO** e, quando houver, **CCOS**), no roteiro usado pela FECORI no Encontro de Orientistas do Ceará (apresentação de 2017; decisão do apurador registrada na [ADR-010](../../wiki/decisions/ADR-010-suporte-ao-ccos-e-nomenclatura-por-competicao.md)). É gerada por um comando, sempre que o ano é importado ou reapurado:

```bash
python src/gerarApresentacao.py --ano 2026
```

## Por Quê
A apresentação passou a ser feita a cada apuração (pedido do apurador em 2026-11-28), reunindo CCO e CCOS em um único deck por ano (decisão de 2026-11-29). Montada à mão, ela repete o trabalho todo ano e corre o risco de divergir dos dados. Gerada dos mesmos JSON da apuração, sai igual em qualquer ano e pode ser refeita a qualquer momento.

## Princípios
1. **Informativa, fora da apuração:** nada desta spec altera pontuação, descarte, desempate ou clubes ([`scoring-engine`](../scoring-engine/spec.md)).
2. **Sem a classificação de clubes:** a apresentação mostra só a participação (atletas por clube). A classificação do ano vigente depende de autorização da FECORI para divulgação ([`rules.md`](../../rules/rules.md), sigilo do resultado de clubes).
3. **Dado esportivo vem dos dados:** nenhum número é estimado. Dado ausente (por exemplo, percursos de uma etapa sem banco, ou CCOS não realizado no ano) aparece como ausente ou é omitido sem preencher por estimativa.
4. **Mesmas fontes da apuração:** para cada competição realizada no ano (`CCO` e `CCOS`), lê `carregarDadosDoAno` (banco mais a planilha do site do Helga, [ADR-006](../../wiki/decisions/ADR-006-planilha-do-site-helga-como-fonte-complementar.md)), com validação e conferência de hash; `percursosHelga<competicao>.json` e `parciaisHelga<competicao>.json` quando existem; e `voluntarios<competicao>.md` (com [ADR-010](../../wiki/decisions/ADR-010-suporte-ao-ccos-e-nomenclatura-por-competicao.md)).
5. **Camadas:** os números saem de funções puras em `src/analises/estatisticasEdicao.py`; o desenho do PDF fica em `src/relatorios/geradorApresentacao.py`, com o PyMuPDF já usado nos demais PDFs (sem dependência nova). O desenho usa uma grade interna de 960 × 540 e cada página é ampliada para 1920 × 1080 ao gravar (vetorial: texto selecionável e sem perda de qualidade).

6. **Dois formatos, escolhidos pelo ano:** o roteiro comparativo só vale em ano com CCOS (dados extraídos e atletas que competiram). Ano sem CCOS usa o formato de uma competição (CCO), sem panorama, sem faixas de cor por competição e com o rodapé e o encerramento só do CCO. O gerador decide sozinho a cada execução; um ano pode ter CCOS e o seguinte não.

## Definições
| Termo | Regra |
| :--- | :--- |
| Inscrição | Todo registro da etapa no Helga. |
| Participação efetiva (competiu) | Registro com status diferente de NP (não compareceu) e CC (inscrição cancelada), os dois status sem participação do motor de cálculo. |
| Atleta | CBO distinto com ao menos uma participação efetiva, depois das unificações de CBO do `voluntarios<competicao>.md`. |
| Clube e sexo do atleta | Os do registro da última etapa em que competiu. Siglas `INDIV`, `Individual` e semelhantes contam como "Sem clube". |
| Nível | Letra final da categoria: E = Elite, A = Alfa, B = Bravo, N = Novato (nomes indicados pelo apurador em 2026-11-28). Acompanhadas (`HN1` a `HN3`, `DN1` a `DN3`) e Aberto ficam em grupos próprios. Vale a última categoria em que o atleta competiu. |
| Média por etapa | Participações efetivas ÷ número de etapas, arredondada para o inteiro (zero casas decimais), com a metade para cima (ajuste pedido pelo apurador em 2026-11-28). |
| Ordem dos voluntários | Alfabética por etapa, sem distinguir maiúsculas nem acentos (Áida antes de Ana). |
| Voluntário em mais de uma etapa | Mesma pessoa (CBO, depois das unificações de `voluntarios<competicao>.md`) convocada em duas ou mais etapas ou percursos; o nome sai em negrito em todas elas, mesmo escrito de forma diferente entre as etapas. O slide traz a nota "Em negrito, quem atuou em mais de uma etapa." quando há alguém assim. Os árbitros convocados não entram. |
| Árbitro | O da etapa, na tabela de árbitros de `voluntarios<competicao>.md`. Onde não há tabela (CCOS), vale o árbitro do evento, da linha `> **Árbitro do evento:** <CBO> — <nome> (QA/FECORI <n>), <clube>.`, para todos os percursos. Ele aparece só no calendário: não entra nos voluntários, não compete e não afeta a apuração. |
| Atleta nas duas competições | Atleta (mesma chave de CBO, depois das unificações de cada `voluntarios<competicao>.md`) presente nos atletas do CCO e do CCOS do ano. |
| Participações por atleta | Participações efetivas ÷ atletas, com uma casa decimal. |
| % de damas | Damas ÷ atletas com sexo informado (homens + damas), inteiro com a metade para cima. |
| Percursos | Os vinculados a categorias competitivas em `percursosHelga<competicao>.json`; distância do Helga (`distanciaM`). Postos: códigos distintos dos percursos da etapa/percurso em `parciaisHelga<competicao>.json`, sem a chegada (999). |

## Slides
O roteiro depende de o ano ter uma ou duas competições com dados extraídos.

### Ano só com CCO
1. Capa: logo da FECORI, título "Estatísticas <ano>", edição e logo do CCO.
2. Calendário (data, local, clube organizador e árbitro de cada etapa), números da edição, atletas por etapa (com linha da média), atletas por clube, atletas por nível, frequência, percursos por etapa (quando houver `percursosHelgaCCO.json`), evolução dos últimos três anos e voluntários por etapa (quando houver `voluntariosCCO.md`).
3. Encerramento com a logo da FECORI.

### Ano com CCO e CCOS (roteiro comparativo)
O CCO (etapas) e o CCOS (percursos de um fim de semana) têm tamanhos diferentes. Por isso, onde o dado é comparável, os dois aparecem **no mesmo slide**, lado a lado, com as mesmas cores, escala e definições; só o que é próprio de cada competição fica em slides separados (decisão do apurador em 2026-11-29: a apresentação pode crescer, mas deve deixar os dados comparáveis).

1. Capa: logo da FECORI, título "Estatísticas <ano>" e as duas edições com suas logos.
2. **Panorama do ano:** tabela `Indicador | CCO | CCOS` (etapas ou percursos, atletas, homens, damas, % de damas, inscrições, participações efetivas, participações por atleta, média por etapa/percurso, atletas em todas as etapas/percursos e % deles, clubes com atletas, voluntários) e o número de atletas que correram as duas competições.
3. **Calendário do ano:** uma tabela única em ordem cronológica, com a coluna "Competição".
4. **Atletas por etapa/percurso:** dois painéis na mesma escala vertical (inscritos e competiram, linha da média de cada um).
5. **Atletas por clube:** uma tabela com colunas CCO e CCOS (homens, damas e total) e barras proporcionais (no máximo 11 linhas de clubes); clubes ordenados pelo total das duas competições, "Outros" e "Sem clube" ao final.
6. **Atletas por nível:** barras lado a lado em % dos atletas de cada competição (os totais diferem), com as contagens abaixo do rótulo.
7. **Frequência:** dois painéis em % dos atletas de cada competição (quantas etapas ou percursos cada atleta correu).
8. **Percursos** de cada competição (quando houver `percursosHelga<competicao>.json`): um slide por competição, pois distância e postos dependem do evento.
9. **Evolução** dos últimos três anos de cada competição, um slide por competição com pelo menos duas edições (hoje só o CCO).
10. **Voluntários** de cada competição (quando houver `voluntarios<competicao>.md`): um slide por competição, com os nomes de cada etapa ou percurso **em ordem alfabética** e, **em negrito**, quem atuou em mais de uma etapa ou percurso (mesma regra no roteiro de uma competição só; decisão do apurador em 2026-11-29).
11. Encerramento único, com a logo da FECORI (e não a da edição, pois a apresentação cobre ambas as competições; decisão do apurador em 2026-11-28 e 2026-11-29).

## Fora de Escopo
- Classificação e pontos de clubes ou de atletas.
- Recortes por idade ou qualquer dado pessoal além de nome e clube, já presentes nos JSON.
- Itens da apresentação de 2017 sem fonte no repositório: hectares mapeados, mapas impressos, fotos, premiação, calendário do ano seguinte e eleição.

## Critérios de Aceitação
- [x] `python src/gerarApresentacao.py --ano 2026` gera `Dados/2026/apresentacao.pdf` com os 11 slides.
- [x] Comparativo de 2026 com 2025 (banco mais planilha do site) e 2024.
- [x] Testes sintéticos das definições (participação, unificação de CBO, sem clube, níveis, média, frequência, comparativo) e da geração do PDF (`tests/test_apresentacao_anual.py`).
- [x] Leitura multi-competição (`CCO` e `CCOS`) em `gerarApresentacao.py` e geração do bloco CCOS na apresentação única anual ([ADR-010](../../wiki/decisions/ADR-010-suporte-ao-ccos-e-nomenclatura-por-competicao.md)).
- [x] Roteiro comparativo (CCO e CCOS lado a lado) nos anos com as duas competições; anos só com CCO mantêm o roteiro anterior (2025 e 2026 sem mudança). Em 2024: 12 slides.
- [x] Páginas do PDF em 1920 × 1080 (testado em `tests/test_apresentacao_anual.py`) e apresentações de 2024 a 2026 regeradas nesse tamanho.
- [x] Voluntários em ordem alfabética e em negrito quando atuaram em mais de uma etapa, com testes das estatísticas e do PDF.
- [x] Calendário do CCOS com o árbitro do evento lido do `voluntariosCCOS.md` (leitor `arbitroEvento`, com teste).
- [x] Testes do panorama, do cálculo de atletas nas duas competições, do agrupamento de clubes e do PDF comparativo.
