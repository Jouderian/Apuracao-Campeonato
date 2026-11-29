# -*- coding: utf-8 -*-
"""Testes das regras do CCOS (2023, 2024 e 2027) e da parametrização dos relatórios (ADR-010 e ADR-011)."""
from decimal import Decimal
import os
import tempfile
import unittest

import pymupdf as fitz
from openpyxl import load_workbook

from src.apurarCampeonato import obterEdicaoRomana
from src.motorCalculo.pontuacao import STATUS_OK, apurarCampeonatoCCO
from src.motorCalculo.regulamentos import (
    REGRAS_CCOS_2023,
    REGRAS_CCOS_2024,
    REGRAS_CCOS_2027,
    obterRegras,
)
from src.relatorios.geradorExcelPdf import gerarPdfResultadoParcialAtletas, gerarPlanilhaExcelApuracao
from src.relatorios.geradorMarkdown import gerarRelatorioClubesMarkdown, gerarRelatorioIndividualMarkdown
from src.relatorios.geradorPdfClubesFinal import gerarPdfResultadoClubes
from src.relatorios.geradorPdfIndividualFinal import gerarPdfResultadoIndividualFinal

CATEGORIA = "H Adulto A"


def _regCcos(
    percurso: int,
    cbo: int,
    nome: str,
    segundos: int,
    *,
    clubeId: int = 1,
    clubeSigla: str = "AAA",
) -> dict:
    return {
        "competitionId": 100 + percurso, "runnerPk": cbo * 10 + percurso, "cbo": cbo, "nome": nome, "sexo": 1,
        "clubeId": clubeId, "clubeSigla": clubeSigla, "clubeNome": f"Clube {clubeSigla}",
        "clubeFiliadoCBO": True, "categoriaId": 1, "categoria": CATEGORIA,
        "statusCodigo": STATUS_OK, "statusSigla": "OK", "classifyYN": True,
        "tempo": f"00:{segundos // 60:02d}:{segundos % 60:02d}", "tempoSegundos": segundos,
        "tempoMs": 0, "etapa": percurso,
    }


def _dadosCcos(
    percursos: tuple[int, ...],
    registros: list[dict],
    voluntarios: list[dict] | None = None,
    *,
    federacao: str = "FECORI",
) -> tuple[dict, dict]:
    dadosHelga = {
        "fonte": "HelgaDatCCOS.mdb",
        "sha256Fonte": "0" * 64,
        "etapas": [
            {
                "numeroEtapa": n, "competitionId": 100 + n, "descricao": f"{n}º Percurso CCOS",
                "data": "2024-09-21", "local": "Fortaleza", "clubeOrganizadorSigla": "FECORI",
            }
            for n in percursos
        ],
        "clubes": [
            {"clubeId": 1, "sigla": "AAA", "nome": "Clube A", "filiadoCBO": True, "federacaoSigla": federacao},
            {"clubeId": 2, "sigla": "BBB", "nome": "Clube B", "filiadoCBO": True, "federacaoSigla": "FOMS"},
        ],
        "perfisAtletas": {},
        "registrosEtapas": registros,
    }
    return dadosHelga, {"voluntarios": voluntarios or [], "penalidadesArt23": []}


class TestRegrasCCOS(unittest.TestCase):
    def test_edicoes_romanas_e_metadados_ccos(self):
        self.assertIs(obterRegras(2023, "CCOS"), REGRAS_CCOS_2023)
        self.assertIs(obterRegras(2024, "ccos"), REGRAS_CCOS_2024)
        self.assertIs(obterRegras(2027, "CCOS"), REGRAS_CCOS_2027)
        self.assertEqual(obterEdicaoRomana(2023, "CCOS"), "XI")
        self.assertEqual(obterEdicaoRomana(2024, "CCOS"), "XII")
        self.assertEqual(obterEdicaoRomana(2027, "CCOS"), "XIII")
        self.assertEqual(REGRAS_CCOS_2024.unidadeSingular, "Percurso")
        self.assertEqual(REGRAS_CCOS_2024.nomeCompeticao, "Campeonato Cearense de Orientação Sprint")

    def test_ccos_nao_aplica_descarte_mesmo_com_quatro_percursos(self):
        registros = [
            _regCcos(1, 1, "Ana", 100),
            _regCcos(2, 1, "Ana", 100),
            _regCcos(3, 1, "Ana", 100),
            _regCcos(4, 1, "Ana", 200),  # 37 pontos, sem descarte
        ]
        for regras in (REGRAS_CCOS_2023, REGRAS_CCOS_2024, REGRAS_CCOS_2027):
            res = apurarCampeonatoCCO(*_dadosCcos((1, 2, 3, 4), registros), regras)
            ficha = res["fichasPorCategoria"][CATEGORIA][0]
            self.assertFalse(res["descarteAplicado"])
            self.assertIsNone(ficha.etapaDescartada)
            self.assertEqual(ficha.pontuacaoTotal, Decimal("160.00"))  # 40*4

    def test_voluntario_ccos_recebe_media_sem_exigir_metade_dos_percursos(self):
        # 4 percursos: atleta correu apenas o 1º (40 pts) e foi voluntário no 2º (menos da metade).
        registros = [
            _regCcos(1, 1, "Ana", 100),
            _regCcos(2, 2, "Beto", 100),
            _regCcos(3, 2, "Beto", 100),
            _regCcos(4, 2, "Beto", 100),
        ]
        vol = [{"etapa": 2, "cbo": 1, "nome": "Ana", "funcao": "voluntario"}]

        # 2024 (todasAsOutras = 3 outros percursos -> 40/3 = 13,33)
        res2024 = apurarCampeonatoCCO(*_dadosCcos((1, 2, 3, 4), registros, vol), REGRAS_CCOS_2024)
        ficha2024 = {f.cbo: f for f in res2024["fichasPorCategoria"][CATEGORIA]}[1]
        self.assertEqual(ficha2024.etapas[2].pontosFinais, Decimal("13.33"))
        self.assertTrue(ficha2024.etapas[2].direitoMediaVoluntario)

        # 2027 (inscritas = apenas 1º percurso -> 40/1 = 40,00)
        res2027 = apurarCampeonatoCCO(*_dadosCcos((1, 2, 3, 4), registros, vol), REGRAS_CCOS_2027)
        ficha2027 = {f.cbo: f for f in res2027["fichasPorCategoria"][CATEGORIA]}[1]
        self.assertEqual(ficha2027.etapas[2].pontosFinais, Decimal("40.00"))

    def test_clubes_ccos_2023_e_2024_somam_todos_atletas_e_2027_limita_a_tres(self):
        # 4 atletas do mesmo clube AAA na mesma categoria no 1º percurso: 40 + 37 + 35 + 33 = 145 (top 3 = 112).
        registros = [
            _regCcos(1, 1, "A1", 100, clubeId=1, clubeSigla="AAA"),
            _regCcos(1, 2, "A2", 110, clubeId=1, clubeSigla="AAA"),
            _regCcos(1, 3, "A3", 120, clubeId=1, clubeSigla="AAA"),
            _regCcos(1, 4, "A4", 130, clubeId=1, clubeSigla="AAA"),
            # Clube BBB de outra federação (FOMS): excluído em 2023/2024 (exige FECORI), incluído em 2027 (CBO).
            _regCcos(1, 5, "B1", 140, clubeId=2, clubeSigla="BBB"),
        ]
        res2024 = apurarCampeonatoCCO(*_dadosCcos((1,), registros), REGRAS_CCOS_2024)
        clubes2024 = {c["sigla"]: c["totalPontos"] for c in res2024["classificacaoClubes"]}
        self.assertEqual(clubes2024, {"AAA": Decimal("145.00")})

        res2023 = apurarCampeonatoCCO(*_dadosCcos((1,), registros), REGRAS_CCOS_2023)
        clubes2023 = {c["sigla"]: c["totalPontos"] for c in res2023["classificacaoClubes"]}
        self.assertEqual(clubes2023, {"AAA": Decimal("145.00")})

        res2027 = apurarCampeonatoCCO(*_dadosCcos((1,), registros), REGRAS_CCOS_2027)
        clubes2027 = {c["sigla"]: c["totalPontos"] for c in res2027["classificacaoClubes"]}
        self.assertEqual(clubes2027, {"AAA": Decimal("112.00"), "BBB": Decimal("32.00")})


class TestRelatoriosCCOS(unittest.TestCase):
    def test_relatorios_usam_nome_e_unidade_do_ccos(self):
        registros = [
            _regCcos(1, 1, "Ana", 100),
            _regCcos(2, 1, "Ana", 100),
            _regCcos(3, 1, "Ana", 100),
        ]
        res = apurarCampeonatoCCO(*_dadosCcos((1, 2, 3), registros), REGRAS_CCOS_2024)
        edicao = f"{REGRAS_CCOS_2024.edicaoRomana} CCOS"

        mdIndiv = gerarRelatorioIndividualMarkdown(2024, edicao, res)
        self.assertIn("1º Percurso | 2º Percurso | 3º Percurso", mdIndiv)
        self.assertIn("todos os percursos", mdIndiv)

        mdClubes = gerarRelatorioClubesMarkdown(2024, edicao, res)
        self.assertIn("1º Percurso | 2º Percurso | 3º Percurso", mdClubes)
        self.assertIn("## Resumo dos Percursos Apurados", mdClubes)

        with tempfile.TemporaryDirectory() as pasta:
            arqXlsx = os.path.join(pasta, "apuracaoCampeonatoCCOS.xlsx")
            arqParcial = os.path.join(pasta, "resultadoParcialCCOS.pdf")
            arqIndiv = os.path.join(pasta, "resultadoIndividualCCOS.pdf")
            arqClubes = os.path.join(pasta, "resultadoClubesCCOS.pdf")

            gerarPlanilhaExcelApuracao(2024, edicao, "XII", res, arqXlsx)
            wb = load_workbook(arqXlsx, data_only=True)
            self.assertIn("XII Campeonato Cearense de Orientação Sprint", wb["resultadoParcial"]["A1"].value)
            self.assertEqual(wb["resultadoClubes"]["F3"].value, "1º Percurso")
            self.assertEqual(wb["resultadoIndividual"]["F3"].value, "P1 Pts")
            self.assertEqual(wb["memoriaClubesTop3"]["A3"].value, "Percurso")
            wb.close()

            gerarPdfResultadoParcialAtletas(2024, "XII", res, [arqParcial])
            gerarPdfResultadoIndividualFinal(2024, "XII", res, arqIndiv)
            gerarPdfResultadoClubes(2024, "XII", res, arqClubes, "apuracaoCampeonatoCCOS.xlsx")

            for caminho, esperado in (
                (arqParcial, "XII Campeonato Cearense de Orientação Sprint"),
                (arqIndiv, "1º percurso"),
                (arqClubes, "Resultado de Clubes do XII Campeonato Cearense de Orientação Sprint"),
            ):
                doc = fitz.open(caminho)
                texto = doc[0].get_text("text").replace("\xa0", " ").replace("\n", " ")
                doc.close()
                self.assertIn(esperado, texto)


if __name__ == "__main__":
    unittest.main()
