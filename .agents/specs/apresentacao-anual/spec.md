---
description: Apresentação anual em PDF com as estatísticas de participação do CCO (etapas, clubes, níveis, percursos, voluntários e comparativo de três anos), gerada dos JSON higienizados a cada ano importado.
status: ativa
---

# Especificação: Apresentação Anual do CCO

## O Quê
Um entregável por edição: `Dados/<ano>/apresentacao<ano>.pdf`, uma apresentação 16:9 com as estatísticas de participação do Campeonato Cearense de Orientação (CCO), no roteiro usado pela FECORI no Encontro de Orientistas do Ceará (apresentação de 2017). É gerada por um comando, sempre que o ano é importado ou reapurado:

```bash
python src/gerarApresentacao.py --ano 2026
```

## Por Quê
A apresentação passou a ser feita a cada apuração (pedido do apurador em 2026-11-28). Montada à mão, ela repete o trabalho todo ano e corre o risco de divergir dos dados. Gerada dos mesmos JSON da apuração, sai igual em qualquer ano e pode ser refeita a qualquer momento.

## Princípios
1. **Informativa, fora da apuração:** nada desta spec altera pontuação, descarte, desempate ou clubes ([`scoring-engine`](../scoring-engine/spec.md)).
2. **Sem a classificação de clubes:** a apresentação mostra só a participação (atletas por clube). A classificação do ano vigente depende de autorização da FECORI para divulgação ([`rules.md`](../../rules/rules.md), sigilo do resultado de clubes).
3. **Dado esportivo vem dos dados:** nenhum número é estimado. Dado ausente (por exemplo, percursos de uma etapa sem banco) aparece como ausente.
4. **Mesmas fontes da apuração:** `carregarDadosDoAno` (banco mais a planilha do site do Helga, [ADR-006](../../wiki/decisions/ADR-006-planilha-do-site-helga-como-fonte-complementar.md)), com validação e conferência de hash; `percursosHelga<ano>.json` e `parciaisHelga<ano>.json` quando existem; `voluntariosCCO.md`.
5. **Camadas:** os números saem de funções puras em `src/analises/estatisticasEdicao.py`; o desenho do PDF fica em `src/relatorios/geradorApresentacao.py`, com o PyMuPDF já usado nos demais PDFs (sem dependência nova).

## Definições
| Termo | Regra |
| :--- | :--- |
| Inscrição | Todo registro da etapa no Helga. |
| Participação efetiva (competiu) | Registro com status diferente de NP (não compareceu) e CC (inscrição cancelada), os dois status sem participação do motor de cálculo. |
| Atleta | CBO distinto com ao menos uma participação efetiva, depois das unificações de CBO do `voluntariosCCO.md`. |
| Clube e sexo do atleta | Os do registro da última etapa em que competiu. Siglas `INDIV`, `Individual` e semelhantes contam como "Sem clube". |
| Nível | Letra final da categoria: E = Elite, A = Alfa, B = Bravo, N = Novato (nomes indicados pelo apurador em 2026-11-28). Acompanhadas (`HN1` a `HN3`, `DN1` a `DN3`) e Aberto ficam em grupos próprios. Vale a última categoria em que o atleta competiu. |
| Média por etapa | Participações efetivas ÷ número de etapas, arredondada para o inteiro (zero casas decimais), com a metade para cima (ajuste pedido pelo apurador em 2026-11-28). |
| Percursos | Os vinculados a categorias competitivas em `percursosHelga<ano>.json`; distância do Helga (`distanciaM`). Postos: códigos distintos dos percursos da etapa em `parciaisHelga<ano>.json`, sem a chegada (999). |

## Slides
1. Capa: logo da FECORI, título "Estatísticas <ano>", nome da edição do campeonato e logo da edição.
2. Calendário: data, local, clube organizador e árbitro de cada etapa.
3. Números da edição: atletas, inscrições, participações, categorias, clubes e federações.
4. Atletas por etapa: inscritos e quem competiu, com a linha da média por etapa.
5. Atletas por clube: gráfico de pizza com a fatia de cada clube e tabela de homens, damas e total por clube.
6. Atletas por nível (Elite, Alfa, Bravo, Novato e Acompanhadas), homens e damas.
7. Frequência: quantos atletas correram 1, 2, ... N etapas.
8. Percursos por etapa (só com `percursosHelga<ano>.json`).
9. Evolução dos últimos três anos (os que tiverem dados), com a variação do último ano.
10. Voluntários por etapa (só com `voluntariosCCO.md`).
11. Encerramento, com a logo da FECORI (e não a da edição, pois a apresentação também cobrirá o CCOS; decisão do apurador em 2026-11-28).

## Fora de Escopo
- Classificação e pontos de clubes ou de atletas.
- Recortes por idade ou qualquer dado pessoal além de nome e clube, já presentes nos JSON.
- Itens da apresentação de 2017 sem fonte no repositório: hectares mapeados, mapas impressos, fotos, premiação, calendário do ano seguinte e eleição.

## Critérios de Aceitação
- [x] `python src/gerarApresentacao.py --ano 2026` gera `Dados/2026/apresentacao2026.pdf` com os 11 slides.
- [x] Comparativo de 2026 com 2025 (banco mais planilha do site) e 2024.
- [x] Testes sintéticos das definições (participação, unificação de CBO, sem clube, níveis, média, frequência, comparativo) e da geração do PDF (`tests/test_apresentacao_anual.py`).
