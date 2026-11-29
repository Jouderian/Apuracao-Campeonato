# -*- coding: utf-8 -*-
"""Testes da convenção de nomes com competição (CCO/CCOS, sem ano redundante) e das checagens por competição."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from src.extracaoAccess.validarEntrada import (
    extrairCompeticaoDoArquivoExtraido,
    nomeArquivoBanco,
    nomeArquivoEtapas,
    nomeArquivoEtapasWeb,
    nomeArquivoParciais,
    nomeArquivoPercursos,
    nomeArquivoPlanilhaApuracao,
    nomeArquivoPlanilhaWeb,
    nomeArquivoVoluntarios,
    normalizarCompeticao,
)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HASH = "a" * 64


def _carregarVerificador() -> Any:
    caminho = Path(RAIZ) / ".agents" / "scripts" / "verificar-projeto.py"
    spec = importlib.util.spec_from_file_location("verificar_projeto", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _jsonMinimo(fonte: str = "HelgaDatCCO.mdb") -> dict[str, Any]:
    return {
        "fonte": fonte,
        "sha256Fonte": HASH,
        "etapas": [{"numeroEtapa": 1, "competitionId": 10}],
        "clubes": [{"clubeId": 1, "sigla": "AAA", "nome": "Clube A"}],
        "perfisAtletas": {
            "1": {
                "cbo": 1, "nome": "Ana", "clubeId": 1, "clubeSigla": "AAA",
                "clubeNome": "Clube A", "clubeFiliadoCBO": True,
            },
        },
        "registrosEtapas": [{
            "etapa": 1, "competitionId": 10, "runnerPk": 1, "cbo": 1, "nome": "Ana",
            "clubeId": 1, "clubeSigla": "AAA", "clubeNome": "Clube A", "clubeFiliadoCBO": True,
            "categoria": "D21E", "statusCodigo": 0, "statusSigla": "OK", "classifyYN": True,
            "tempo": "00:15:00", "tempoSegundos": 900,
        }],
    }


class TestNomenclaturaCompeticao(unittest.TestCase):
    def test_normalizar_competicao_aceita_cco_e_ccos(self):
        self.assertEqual(normalizarCompeticao("cco"), "CCO")
        self.assertEqual(normalizarCompeticao(" CCOS "), "CCOS")
        with self.assertRaises(ValueError):
            normalizarCompeticao("CAMBOS")

    def test_helpers_montam_nomes_com_sufixo_da_competicao_sem_ano(self):
        self.assertEqual(nomeArquivoBanco("CCO"), "HelgaDatCCO.mdb")
        self.assertEqual(nomeArquivoBanco("CCOS", ".accdb"), "HelgaDatCCOS.accdb")
        self.assertEqual(nomeArquivoPlanilhaWeb("CCOS"), "exportadoSiteHelgaCCOS.xlsx")
        self.assertEqual(nomeArquivoVoluntarios("CCOS"), "voluntariosCCOS.md")
        self.assertEqual(nomeArquivoEtapas("CCO"), "etapasHelgaCCO.json")
        self.assertEqual(nomeArquivoEtapasWeb("CCO"), "etapasHelgaWebCCO.json")
        self.assertEqual(nomeArquivoPercursos("CCOS"), "percursosHelgaCCOS.json")
        self.assertEqual(nomeArquivoParciais("CCOS"), "parciaisHelgaCCOS.json")
        self.assertEqual(nomeArquivoPlanilhaApuracao("CCO"), "apuracaoCampeonatoCCO.xlsx")
        self.assertEqual(nomeArquivoPlanilhaApuracao("CCOS"), "apuracaoCampeonatoCCOS.xlsx")

    def test_extrair_competicao_distingue_ccos_de_cco_e_recusa_legado_ou_com_ano(self):
        self.assertEqual(extrairCompeticaoDoArquivoExtraido("etapasHelgaCCO.json"), "CCO")
        self.assertEqual(extrairCompeticaoDoArquivoExtraido("etapasHelgaCCOS.json"), "CCOS")
        self.assertEqual(extrairCompeticaoDoArquivoExtraido("etapasHelgaWebCCO.json"), "CCO")
        self.assertEqual(extrairCompeticaoDoArquivoExtraido("etapasHelgaWebCCO_etapa2.json"), "CCO")
        self.assertEqual(extrairCompeticaoDoArquivoExtraido("etapasHelgaWebCCOS-etapa1.json"), "CCOS")
        self.assertEqual(extrairCompeticaoDoArquivoExtraido("percursosHelgaCCOS.json"), "CCOS")
        self.assertEqual(extrairCompeticaoDoArquivoExtraido("parciaisHelgaCCO.json"), "CCO")
        self.assertIsNone(extrairCompeticaoDoArquivoExtraido("etapasHelga2024.json"))
        self.assertIsNone(extrairCompeticaoDoArquivoExtraido("etapasHelgaCCO2024.json"))
        self.assertIsNone(extrairCompeticaoDoArquivoExtraido("percursosHelga2026.json"))


class TestVerificadorPorCompeticao(unittest.TestCase):
    def test_aceita_ano_com_cco_sem_ccos_e_recusa_ccos_sem_regras_ou_nome_legado(self):
        verif = _carregarVerificador()
        with tempfile.TemporaryDirectory() as raiz:
            pastaExtraidos = os.path.join(raiz, "Dados", "2025", "extraidos")
            os.makedirs(pastaExtraidos)
            with open(os.path.join(pastaExtraidos, "etapasHelgaCCO.json"), "w", encoding="utf-8") as fh:
                json.dump(_jsonMinimo(), fh)

            verif.problemas.clear()
            verif.checar_extraidos_validos(raiz)
            verif.checar_regras_por_ano(raiz)
            self.assertEqual(verif.problemas, [])

            # Nome com ano redundante ou sem competição: checar_extraidos_validos recusa.
            for invalido in ("etapasHelga2025.json", "etapasHelgaCCO2025.json"):
                caminhoInvalido = os.path.join(pastaExtraidos, invalido)
                with open(caminhoInvalido, "w", encoding="utf-8") as fh:
                    json.dump(_jsonMinimo(), fh)
                verif.problemas.clear()
                verif.checar_extraidos_validos(raiz)
                self.assertTrue(any("convenção" in p for p in verif.problemas), invalido)
                os.remove(caminhoInvalido)

            # CCOS 2024 sem regras registradas em regulamentos.py: checar_regras_por_ano recusa.
            pasta2024 = os.path.join(raiz, "Dados", "2024", "extraidos")
            os.makedirs(pasta2024)
            with open(os.path.join(pasta2024, "etapasHelgaCCOS.json"), "w", encoding="utf-8") as fh:
                json.dump(_jsonMinimo("HelgaDatCCOS.mdb"), fh)
            verif.problemas.clear()
            verif.checar_regras_por_ano(raiz)
            self.assertTrue(any("CCOS 2024" in p for p in verif.problemas))


if __name__ == "__main__":
    unittest.main()
