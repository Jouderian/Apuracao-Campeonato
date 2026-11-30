# -*- coding: utf-8 -*-
"""Testes da apresentação anual (spec apresentacao-anual): estatísticas da edição, formatação e PDF."""
import dataclasses
import os
import tempfile
import unittest
from decimal import Decimal

import pymupdf as fitz

from src.analises.estatisticasEdicao import (
    ABERTO,
    ACOMPANHADAS,
    ALFA,
    BRAVO,
    ELITE,
    NOVATO,
    OUTROS,
    SEM_CLUBE,
    GrupoSexo,
    VoluntariosEtapa,
    atletasNasDuasCompeticoes,
    calcularEstatisticas,
    chaveAlfabetica,
    clubesComparados,
    compararCompeticoes,
    compararEdicoes,
    ehSemClube,
    nivelDaCategoria,
    variacaoPercentual,
)
from src.relatorios.geradorApresentacao import (
    MAX_LINHAS_CLUBES,
    MAX_LINHAS_CLUBES_COMPARADOS,
    BlocoCompeticao,
    _agruparClubesComparados,
    _gruposClubes,
    formatarDataCurta,
    formatarDecimal,
    formatarInteiro,
    formatarKm,
    gerarApresentacaoAnual,
    juntarLista,
    percentual,
)

STATUS = {"OK": 0, "NC": 1, "NP": 3, "OT": 5, "CC": 98}
CLUBES = {1: ("COFORT", "FECORI"), 2: ("COqueiro", "FECORI"), 3: ("INDIV", None), 4: ("CODAC", "FOMS")}


def registro(etapa, cbo, sexo, clubeId, categoria, status="OK"):
    return {
        "etapa": etapa, "competitionId": 9 + etapa, "cbo": cbo, "nome": f"Atleta {cbo}", "sexo": sexo,
        "clubeId": clubeId, "clubeSigla": CLUBES[clubeId][0], "categoria": categoria,
        "statusCodigo": STATUS[status], "statusSigla": status,
    }


def dadosSinteticos():
    """Duas etapas; casos: troca de nível, NP, CC, CBO provisório unificado, acompanhada e atleta sem clube."""
    registros = [
        registro(1, 100, 1, 1, "H Adulto E"),
        registro(1, 200, 2, 2, "D Adulto B"),
        registro(1, 990001, 2, 3, "D Adulto N", "NC"),
        registro(2, 100, 1, 1, "H Adulto A"),
        registro(2, 200, 2, 2, "D Adulto B", "NP"),
        registro(2, 300, 2, 1, "D Adulto N"),
        registro(2, 400, 1, 4, "HN1"),
        registro(2, 500, 0, 3, "H Vet B", "CC"),
        registro(2, 600, 1, 3, "H Vet B", "OT"),
    ]
    dados = {
        "etapas": [
            {"numeroEtapa": 2, "competitionId": 11, "data": "2026-06-28", "local": "Local 2", "clubeOrganizadorSigla": "COqueiro"},
            {"numeroEtapa": 1, "competitionId": 10, "data": "2026-05-31", "local": "Local 1", "clubeOrganizadorSigla": "COFORT"},
        ],
        "clubes": [{"clubeId": k, "sigla": s, "federacaoSigla": f} for k, (s, f) in CLUBES.items()],
        "perfisAtletas": {"100": {"clubeSigla": "COFORT"}, "300": {"clubeSigla": "COFORT"}},
        "registrosEtapas": registros,
    }
    voluntarios = {
        "voluntarios": [
            {"etapa": 1, "cbo": 100, "nome": "Atleta 100", "funcao": "voluntario"},
            {"etapa": 2, "cbo": 990001, "nome": "Atleta 300", "funcao": "voluntario"},
            {"etapa": 2, "cbo": 700, "nome": "Árbitro X", "funcao": "arbitro"},
        ],
        "arbitros": [{"etapa": 2, "cbo": 700, "nome": "Árbitro X", "funcao": "arbitro"}],
        "unificacoesCbo": [{"cboProvisorio": 990001, "cboOficial": 300, "nome": "Atleta 300", "clubeSigla": "COFORT"}],
    }
    percursos = {
        "percursos": [
            {"percursoId": 1, "competitionId": 10, "distanciaM": 5000},
            {"percursoId": 2, "competitionId": 10, "distanciaM": 3200},
            {"percursoId": 3, "competitionId": 11, "distanciaM": None},
            {"percursoId": 4, "competitionId": 11, "distanciaM": 9999},
        ],
        "categoriaPercurso": [{"percursoId": 1}, {"percursoId": 2}, {"percursoId": 3}],
    }
    parciais = {
        "percursos": [
            {"percursoId": 1, "postos": [{"codigoPosto": 31}, {"codigoPosto": 32}, {"codigoPosto": 999}]},
            {"percursoId": 2, "postos": [{"codigoPosto": 32}, {"codigoPosto": 33}, {"codigoPosto": 999}]},
        ],
    }
    return dados, voluntarios, percursos, parciais


def estatisticasSinteticas(ano=2026):
    return calcularEstatisticas(ano, *dadosSinteticos())


class TestNiveisEClubes(unittest.TestCase):
    def test_nivel_pela_letra_final_da_categoria(self):
        self.assertEqual(nivelDaCategoria("H Adulto E"), ELITE)
        self.assertEqual(nivelDaCategoria("D Sênior A"), ALFA)
        self.assertEqual(nivelDaCategoria("D65B"), BRAVO)
        self.assertEqual(nivelDaCategoria("H85N"), NOVATO)
        self.assertEqual(nivelDaCategoria("DN2"), ACOMPANHADAS)
        self.assertEqual(nivelDaCategoria("Aberto Curto"), ABERTO)
        self.assertEqual(nivelDaCategoria("H21"), OUTROS)

    def test_sem_clube(self):
        for sigla in ("INDIV", "Individual", "INDIVIDUAL", "", None):
            self.assertTrue(ehSemClube(sigla), sigla)
        self.assertFalse(ehSemClube("COFORT"))


class TestEstatisticas(unittest.TestCase):
    def setUp(self):
        self.est = estatisticasSinteticas()

    def test_inscritos_e_quem_competiu_por_etapa(self):
        self.assertEqual([(e.numero, e.inscritos, e.competiram) for e in self.est.etapas], [(1, 3, 3), (2, 6, 4)])
        self.assertEqual((self.est.inscricoes, self.est.participacoes), (9, 7))

    def test_arbitro_e_dados_da_etapa(self):
        primeira, segunda = self.est.etapas
        self.assertEqual((primeira.data, primeira.local, primeira.organizador, primeira.arbitro),
                         ("2026-05-31", "Local 1", "COFORT", None))
        self.assertEqual(segunda.arbitro, "Árbitro X")

    def test_arbitro_do_evento_vale_para_todos_os_percursos_sem_arbitro_proprio(self):
        dados, voluntarios, *_ = dadosSinteticos()
        voluntarios = {**voluntarios, "arbitros": [], "arbitroEvento": {"cbo": 7327, "nome": "Lucas Lima Correia"}}
        est = calcularEstatisticas(2024, dados, voluntarios)
        self.assertEqual([e.arbitro for e in est.etapas], ["Lucas Lima Correia"] * 2)
        # O árbitro da etapa, quando há, prevalece sobre o do evento.
        voluntarios["arbitros"] = [{"etapa": 2, "cbo": 700, "nome": "Árbitro X", "funcao": "arbitro"}]
        est = calcularEstatisticas(2024, dados, voluntarios)
        self.assertEqual([e.arbitro for e in est.etapas], ["Lucas Lima Correia", "Árbitro X"])

    def test_atletas_distintos_com_unificacao_de_cbo_e_sem_np_ou_cc(self):
        # 100, 200, 300 (inclui o provisório 990001) e os competidores 400 e 600; o 500 teve a inscrição cancelada.
        self.assertEqual(self.est.atletas, 5)
        self.assertEqual(self.est.categorias, 6)

    def test_clube_e_sexo_pelo_ultimo_registro(self):
        clubes = {c.nome: (c.homens, c.damas, c.semSexo) for c in self.est.clubes}
        self.assertEqual(clubes, {"COFORT": (1, 1, 0), "COqueiro": (0, 1, 0), "CODAC": (1, 0, 0), SEM_CLUBE: (1, 0, 0)})
        self.assertEqual([c.nome for c in self.est.clubes], ["COFORT", "CODAC", "COqueiro", SEM_CLUBE])
        self.assertEqual((self.est.clubesComAtletas, self.est.atletasSemClube), (3, 1))
        self.assertEqual((self.est.homens, self.est.damas, self.est.semSexo), (3, 2, 0))

    def test_federacoes_com_fecori_primeiro(self):
        self.assertEqual(self.est.federacoes, ("FECORI", "FOMS"))

    def test_nivel_da_ultima_categoria(self):
        niveis = {g.nome: (g.homens, g.damas) for g in self.est.niveis}
        # 100 trocou de Elite para Alfa; 600 (H Vet B) é Bravo, como 200.
        self.assertEqual(niveis, {ALFA: (1, 0), BRAVO: (1, 1), NOVATO: (0, 1), ACOMPANHADAS: (1, 0)})
        self.assertEqual([g.nome for g in self.est.niveis], [ALFA, BRAVO, NOVATO, ACOMPANHADAS])

    def test_frequencia(self):
        self.assertEqual(self.est.frequencia, ((1, 3), (2, 2)))
        self.assertEqual(self.est.atletasTodasEtapas, 2)

    def test_media_por_etapa_com_metade_para_cima(self):
        self.assertEqual(self.est.mediaPorEtapa, Decimal("4"))
        quatroEtapas = self.est.etapas * 2
        self.assertEqual(dataclasses.replace(self.est, etapas=quatroEtapas, participacoes=5).mediaPorEtapa,
                         Decimal("1"))
        self.assertEqual(dataclasses.replace(self.est, etapas=quatroEtapas, participacoes=6).mediaPorEtapa,
                         Decimal("2"))

    def test_percursos_e_postos_por_etapa(self):
        primeira, segunda = self.est.percursos
        self.assertEqual((primeira.quantidade, primeira.metrosSomados, primeira.maiorMetros, primeira.postos),
                         (2, 8200, 5000, 3))
        self.assertEqual((segunda.quantidade, segunda.metrosSomados, segunda.postos), (1, 0, None))

    def test_sem_percursos_nem_voluntarios(self):
        dados = dadosSinteticos()[0]
        est = calcularEstatisticas(2026, dados)
        self.assertEqual((est.percursos, est.voluntarios, est.totalVoluntarios), ((), (), 0))

    def test_voluntarios_sem_os_arbitros(self):
        self.assertEqual([(v.numero, v.nomes) for v in self.est.voluntarios],
                         [(1, ("Atleta 100",)), (2, ("Atleta 300",))])
        self.assertEqual((self.est.totalVoluntarios, self.est.convocacoes), (2, 2))
        self.assertEqual(self.est.voluntariosPorClube, (("COFORT", 2),))

    def test_voluntarios_em_ordem_alfabetica_e_marca_de_quem_atuou_em_varias_etapas(self):
        dados, *_ = dadosSinteticos()
        voluntarios = {
            "voluntarios": [
                {"etapa": 1, "cbo": 11, "nome": "Zélia", "funcao": "voluntario"},
                {"etapa": 1, "cbo": 12, "nome": "Áida", "funcao": "voluntario"},
                {"etapa": 1, "cbo": 13, "nome": "beto", "funcao": "voluntario"},
                {"etapa": 2, "cbo": 990009, "nome": "Beto Silva", "funcao": "voluntario"},   # CBO provisório do 13
                {"etapa": 2, "cbo": 14, "nome": "Carla", "funcao": "voluntario"},
            ],
            "unificacoesCbo": [{"cboProvisorio": 990009, "cboOficial": 13, "nome": "Beto Silva"}],
        }
        est = calcularEstatisticas(2026, dados, voluntarios)
        primeira, segunda = est.voluntarios
        self.assertEqual(primeira.nomes, ("Áida", "beto", "Zélia"))
        self.assertEqual(primeira.emVariasEtapas, frozenset({"beto"}))
        self.assertEqual(segunda.nomes, ("Beto Silva", "Carla"))
        self.assertEqual(segunda.emVariasEtapas, frozenset({"Beto Silva"}))
        self.assertEqual(est.totalVoluntarios, 4)   # a mesma pessoa conta uma vez

    def test_chave_alfabetica_ignora_acento_e_caixa(self):
        nomes = ["Zélia", "áida", "Ângela", "Beto", "ana"]
        self.assertEqual(sorted(nomes, key=chaveAlfabetica), ["áida", "ana", "Ângela", "Beto", "Zélia"])


class TestComparativo(unittest.TestCase):
    def test_indicadores_em_ordem_dos_anos(self):
        atual = estatisticasSinteticas(2026)
        anterior = dataclasses.replace(atual, ano=2025, participacoes=10)
        indicadores = {i.nome: i.valores for i in compararEdicoes([anterior, atual])}
        self.assertEqual(indicadores["Participações efetivas"], (Decimal(10), Decimal(7)))
        self.assertEqual(indicadores["Média de atletas por etapa"], (Decimal("5"), Decimal("4")))
        self.assertEqual(indicadores["Atletas que competiram"], (Decimal(5), Decimal(5)))

    def test_variacao_percentual(self):
        self.assertEqual(variacaoPercentual(Decimal(200), Decimal(180)), Decimal(-10))
        self.assertEqual(variacaoPercentual(Decimal(8), Decimal(9)), Decimal(13))   # 12,5% sobe
        self.assertEqual(variacaoPercentual(Decimal(3), Decimal(4)), Decimal(33))
        self.assertIsNone(variacaoPercentual(Decimal(0), Decimal(4)))


class TestFormatacao(unittest.TestCase):
    def test_numeros_e_datas(self):
        self.assertEqual(formatarInteiro(1234), "1.234")
        self.assertEqual(formatarDecimal(Decimal("124.0")), "124")
        self.assertEqual(formatarDecimal(Decimal("138.8")), "138,8")
        self.assertEqual(formatarKm(294400), "294,4")
        self.assertEqual(formatarKm(6050), "6,1")
        self.assertEqual(formatarDataCurta("2026-05-31"), "31/mai")
        self.assertEqual(formatarDataCurta("31/05/2026"), "31/05/2026")
        self.assertEqual(percentual(1, 8), 13)
        self.assertEqual(percentual(1, 0), 0)
        self.assertEqual(juntarLista(["1ª", "3ª"]), "1ª e 3ª")
        self.assertEqual(juntarLista(["A", "B", "C"]), "A, B e C")

    def test_clubes_demais_viram_outros(self):
        clubes = tuple(GrupoSexo(f"C{i:02d}", 20 - i, 0, 0) for i in range(15)) + (GrupoSexo(SEM_CLUBE, 1, 1, 0),)
        est = dataclasses.replace(estatisticasSinteticas(), clubes=clubes)
        grupos = _gruposClubes(est)
        self.assertEqual(len(grupos), MAX_LINHAS_CLUBES)
        self.assertEqual(grupos[-2][0].nome, "Outros 5 clubes")
        self.assertEqual(grupos[-2][0].total, sum(20 - i for i in range(10, 15)))
        self.assertEqual(grupos[-1][0].nome, SEM_CLUBE)


class TestComparacaoEntreCompeticoes(unittest.TestCase):
    def setUp(self):
        self.cco = estatisticasSinteticas(2024)
        # CCOS sintético: só os atletas 100 e 400 (ambos do CCO) e um atleta que só correu o CCOS.
        dados, *_ = dadosSinteticos()
        dados["registrosEtapas"] = [
            registro(1, 100, 1, 1, "H Adulto E"),
            registro(1, 400, 1, 4, "HN1"),
            registro(1, 800, 2, 3, "D Adulto N"),
        ]
        dados["etapas"] = [dados["etapas"][1]]
        self.ccos = calcularEstatisticas(2024, dados)

    def test_chaves_dos_atletas(self):
        self.assertEqual(len(self.cco.chavesAtletas), self.cco.atletas)
        self.assertEqual(300 in self.cco.chavesAtletas, True)   # CBO provisório unificado

    def test_atletas_nas_duas_competicoes(self):
        self.assertEqual(atletasNasDuasCompeticoes(self.cco, self.ccos), 2)
        self.assertEqual(atletasNasDuasCompeticoes(self.ccos, self.cco), 2)

    def test_percentual_de_damas_e_participacoes_por_atleta(self):
        self.assertEqual((self.cco.homens, self.cco.damas, self.cco.percentualDamas), (3, 2, 40))
        self.assertEqual(self.cco.participacoesPorAtleta, Decimal("1.4"))
        self.assertEqual(self.ccos.percentualDamas, 33)
        self.assertEqual(self.ccos.participacoesPorAtleta, Decimal("1.0"))

    def test_indicadores_do_panorama_na_ordem_cco_ccos(self):
        indicadores = {i.nome: i.valores for i in compararCompeticoes(self.cco, self.ccos)}
        self.assertEqual(indicadores["Atletas que competiram"], (Decimal(5), Decimal(3)))
        self.assertEqual(indicadores["Etapas ou percursos"], (Decimal(2), Decimal(1)))
        self.assertEqual(indicadores["Damas (% dos atletas)"], (Decimal(40), Decimal(33)))
        self.assertEqual(indicadores["Voluntários"][1], Decimal(0))

    def test_clubes_lado_a_lado_com_zero_onde_nao_houve_atleta(self):
        pares = {a.nome: (a.total, b.total) for a, b in clubesComparados(self.cco, self.ccos)}
        self.assertEqual(pares["COFORT"], (2, 1))
        self.assertEqual(pares["CODAC"], (1, 1))
        self.assertEqual(pares[SEM_CLUBE], (1, 1))
        ordem = [a.nome for a, _ in clubesComparados(self.cco, self.ccos)]
        self.assertEqual(ordem[0], "COFORT")
        self.assertEqual(ordem[-1], SEM_CLUBE)

    def test_clube_so_de_uma_competicao_aparece_zerado_na_outra(self):
        a = dataclasses.replace(self.cco, clubes=(GrupoSexo("AAA", 2, 0, 0),))
        b = dataclasses.replace(self.ccos, clubes=(GrupoSexo("BBB", 0, 1, 0),))
        pares = {x.nome: (x.total, y.total) for x, y in clubesComparados(a, b)}
        self.assertEqual(pares, {"AAA": (2, 0), "BBB": (0, 1)})

    def test_clubes_demais_viram_outros_e_sem_clube_fica_por_ultimo(self):
        pares = tuple((GrupoSexo(f"C{i:02d}", 20 - i, 0, 0), GrupoSexo(f"C{i:02d}", 1, 0, 0)) for i in range(15))
        pares += ((GrupoSexo(SEM_CLUBE, 4, 0, 0), GrupoSexo(SEM_CLUBE, 0, 0, 0)),)
        linhas = _agruparClubesComparados(pares)
        self.assertEqual(len(linhas), MAX_LINHAS_CLUBES_COMPARADOS)
        self.assertEqual(linhas[-1][0], SEM_CLUBE)
        nome, ga, gb = linhas[-2]
        self.assertEqual(nome, "Outros 6 clubes")
        self.assertEqual((ga.total, gb.total), (sum(20 - i for i in range(9, 15)), 6))
        self.assertEqual(sum(g.total for _, g, _ in linhas), sum(g.total for g, _ in pares))


class TestPdfApresentacao(unittest.TestCase):
    def _gerar(self, edicoes):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "apresentacao.pdf")
            slides = gerarApresentacaoAnual(edicoes, "XX", caminho, notasComparativo=["Nota de fonte."])
            with fitz.open(caminho) as doc:
                # Algumas fontes extraem o espaço como espaço não separável.
                textos = [pagina.get_text().replace("\xa0", " ") for pagina in doc]
                tamanho = (doc[0].rect.width, doc[0].rect.height)
        return slides, textos, tamanho

    def test_onze_slides_com_comparativo_percursos_e_voluntarios(self):
        atual = estatisticasSinteticas(2026)
        slides, textos, tamanho = self._gerar([dataclasses.replace(atual, ano=2025), atual])
        self.assertEqual((slides, len(textos)), (11, 11))
        self.assertEqual(tamanho, (1920.0, 1080.0))
        self.assertIn("Estatísticas 2026", textos[0])
        self.assertIn("XX Campeonato Cearense de Orientação", textos[0])
        self.assertNotIn("ENCONTRO", textos[0].upper())
        tudo = "\n".join(textos)
        for trecho in ("Média de quem competiu", "Homens", "Damas", "Alfa", "Acompanhadas",
                       "2026 x 2025", "Nota de fonte.", "Atleta 300", "Muito obrigado!"):
            self.assertIn(trecho, tudo)

    def test_voluntarios_de_varias_etapas_em_negrito(self):
        atual = estatisticasSinteticas(2026)
        voluntarios = (
            VoluntariosEtapa(1, ("Ana Lima", "Beto Souza"), frozenset({"Beto Souza"})),
            VoluntariosEtapa(2, ("Beto Souza", "Carla Dias"), frozenset({"Beto Souza"})),
        )
        est = dataclasses.replace(atual, voluntarios=voluntarios, totalVoluntarios=3)
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "apresentacao.pdf")
            gerarApresentacaoAnual([est], "XX", caminho)
            with fitz.open(caminho) as doc:
                spans = [sp for pagina in doc for bloco in pagina.get_text("dict")["blocks"]
                         for linha in bloco.get("lines", []) for sp in linha["spans"]]
                texto = "\n".join(pagina.get_text() for pagina in doc).replace("\xa0", " ")
        negrito = {sp["text"].replace("\xa0", " ").strip(" ,") for sp in spans if sp["flags"] & 16}
        normal = {sp["text"].replace("\xa0", " ").strip(" ,") for sp in spans if not sp["flags"] & 16}
        self.assertIn("Beto Souza", negrito)
        self.assertNotIn("Beto Souza", normal)
        self.assertTrue({"Ana Lima", "Carla Dias"} <= normal)
        self.assertNotIn("Ana Lima", negrito)
        self.assertIn("Em negrito, quem atuou em mais de uma etapa.", texto)

    def test_sem_slides_opcionais(self):
        est = calcularEstatisticas(2026, dadosSinteticos()[0])
        slides, textos, _ = self._gerar([est])
        self.assertEqual(slides, 8)
        self.assertNotIn("Evolução".upper(), "\n".join(textos))

    def _gerarComparativo(self, atual, ccos, extras=None):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "apresentacao.pdf")
            blocos = extras if extras is not None else [BlocoCompeticao("CCOS", "XII", [ccos])]
            slides = gerarApresentacaoAnual([atual], "XVIII", caminho, blocosExtras=blocos)
            with fitz.open(caminho) as doc:
                textos = [pagina.get_text().replace("\xa0", " ") for pagina in doc]
        return slides, textos

    def test_apresentacao_comparativa_com_cco_e_ccos(self):
        atual = estatisticasSinteticas(2024)
        ccos = dataclasses.replace(atual, percursos=(), voluntarios=())
        slides, textos = self._gerarComparativo(atual, ccos)
        # capa, 6 slides comparativos, percursos e voluntários do CCO e encerramento
        self.assertEqual((slides, len(textos)), (10, 10))
        capa = " ".join(textos[0].split())
        self.assertIn("XVIII Campeonato Cearense de Orientação", capa)
        self.assertIn("XII Campeonato Cearense de Orientação Sprint", capa)
        tudo = "\n".join(textos)
        # Os títulos pequenos (eyebrow) saem em maiúsculas.
        for trecho in ("PANORAMA 2024", "CCO e CCOS em números", "Participações por atleta", "Damas (% dos atletas)",
                       "CALENDÁRIO 2024", "Competição", "A presença nas duas competições, na mesma escala",
                       "Competiram no CCOS", "ATLETAS POR CLUBE", "ATLETAS POR NÍVEL DE DIFICULDADE",
                       "FREQUÊNCIA", "CCO: OS PERCURSOS", "CCO: A EQUIPE DE VOLUNTÁRIOS"):
            self.assertIn(trecho, tudo, trecho)
        self.assertNotIn("CCOS: OS PERCURSOS", tudo)
        self.assertIn("das competições cearenses", textos[-1])

    def test_comparativo_traz_percursos_e_voluntarios_das_duas(self):
        atual = estatisticasSinteticas(2024)
        _, textos = self._gerarComparativo(atual, dataclasses.replace(atual))
        tudo = "\n".join(textos)
        self.assertEqual(len(textos), 12)
        self.assertIn("CCOS: OS PERCURSOS", tudo)
        self.assertIn("CCOS: A EQUIPE DE VOLUNTÁRIOS", tudo)

    def test_comparativo_recusa_mais_de_uma_competicao_extra(self):
        atual = estatisticasSinteticas(2024)
        extras = [BlocoCompeticao("CCOS", "XII", [atual]), BlocoCompeticao("CCOX", "I", [atual])]
        with self.assertRaises(ValueError):
            self._gerarComparativo(atual, atual, extras)

    def test_extra_sem_atletas_mantem_o_roteiro_de_uma_competicao(self):
        atual = estatisticasSinteticas(2026)
        vazio = dataclasses.replace(atual, etapas=(), atletas=0)
        slides, textos = self._gerarComparativo(atual, vazio)
        self.assertEqual(slides, 10)   # sem evolução: uma só edição
        self.assertNotIn("PANORAMA", "\n".join(textos))

    def test_recusa_edicao_sem_atletas(self):
        dados = dadosSinteticos()[0]
        dados["registrosEtapas"] = [r for r in dados["registrosEtapas"] if r["statusSigla"] in ("NP", "CC")]
        with self.assertRaises(ValueError):
            self._gerar([calcularEstatisticas(2026, dados)])


if __name__ == "__main__":
    unittest.main()
