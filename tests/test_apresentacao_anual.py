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
    calcularEstatisticas,
    compararEdicoes,
    ehSemClube,
    nivelDaCategoria,
    variacaoPercentual,
)
from src.relatorios.geradorApresentacao import (
    MAX_LINHAS_CLUBES,
    BlocoCompeticao,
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
        self.assertEqual(tamanho, (960.0, 540.0))
        self.assertIn("Estatísticas 2026", textos[0])
        self.assertIn("XX Campeonato Cearense de Orientação", textos[0])
        self.assertNotIn("ENCONTRO", textos[0].upper())
        tudo = "\n".join(textos)
        for trecho in ("Média de quem competiu", "Homens", "Damas", "Alfa", "Acompanhadas",
                       "2026 x 2025", "Nota de fonte.", "Atleta 300", "Muito obrigado!"):
            self.assertIn(trecho, tudo)

    def test_sem_slides_opcionais(self):
        est = calcularEstatisticas(2026, dadosSinteticos()[0])
        slides, textos, _ = self._gerar([est])
        self.assertEqual(slides, 8)
        self.assertNotIn("Evolução".upper(), "\n".join(textos))

    def test_apresentacao_unica_com_cco_e_ccos(self):
        atual = estatisticasSinteticas(2024)
        ccos = dataclasses.replace(atual, percursos=(), voluntarios=())
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "apresentacao.pdf")
            slides = gerarApresentacaoAnual(
                [atual], "XVIII", caminho,
                blocosExtras=[BlocoCompeticao("CCOS", "XII", [ccos])],
            )
            with fitz.open(caminho) as doc:
                textos = [pagina.get_text().replace("\xa0", " ") for pagina in doc]
        self.assertEqual(slides, 16)   # capa + 8 CCO + 6 CCOS + encerramento
        capa = " ".join(textos[0].split())
        self.assertIn("XVIII Campeonato Cearense de Orientação", capa)
        self.assertIn("XII Campeonato Cearense de Orientação Sprint", capa)
        tudo = "\n".join(textos)
        self.assertIn("XII CCOS EM NÚMEROS", tudo)
        self.assertIn("CCOS: ATLETAS POR PERCURSO", tudo)
        self.assertIn("das competições cearenses", textos[-1])

    def test_recusa_edicao_sem_atletas(self):
        dados = dadosSinteticos()[0]
        dados["registrosEtapas"] = [r for r in dados["registrosEtapas"] if r["statusSigla"] in ("NP", "CC")]
        with self.assertRaises(ValueError):
            self._gerar([calcularEstatisticas(2026, dados)])


if __name__ == "__main__":
    unittest.main()
