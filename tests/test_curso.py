"""Pruebas del curso: el calendario, las lecciones y los scripts cuentan lo mismo.

    .venv/bin/python -m unittest tests.test_curso
"""
from __future__ import annotations

import copy
import datetime as dt
import dataclasses
import html
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import yaml  # noqa: E402

import construir_sitio  # noqa: E402
import generar_audio  # noqa: E402
import generar_imagenes  # noqa: E402
import huecos  # noqa: E402
import exportar_apkg  # noqa: E402
import poner_dominio  # noqa: E402
import revisar_adsense  # noqa: E402
import revisar_lexico  # noqa: E402
import revisar_progresion  # noqa: E402
import tarjeta_social  # noqa: E402
import exportar_wordpress  # noqa: E402
import escribir_leccion  # noqa: E402
import exportar_anki  # noqa: E402
import palabra_del_dia  # noqa: E402
import plan  # noqa: E402
import pruebas  # noqa: E402
import quiz_lexico  # noqa: E402
import tarjetas  # noqa: E402
import validar  # noqa: E402

CAL = plan.cargar()
DIAS = plan.dias(CAL)


class TestElCalendarioEsUnAnoEntero(unittest.TestCase):
    def test_hay_365_dias_sin_repetir(self):
        self.assertEqual(len(DIAS), 365)
        self.assertEqual(len({(d.semana, d.dia) for d in DIAS}), 365)
        self.assertEqual([d.numero for d in DIAS], list(range(1, 366)))

    def test_las_52_semanas_tienen_7_dias_y_el_365_es_de_reserva(self):
        por_semana = Counter(d.semana for d in DIAS)
        for s in range(1, 53):
            self.assertEqual(por_semana[s], 7, f"semana {s}")
        self.assertEqual(DIAS[-1].tipo, "reserva")

    def test_cada_unidad_cubre_sus_dos_semanas_enteras(self):
        for u in CAL["unidades"]:
            a, b = u["semanas"]
            self.assertEqual(b - a, 1, f"unidad {u['numero']} no dura dos semanas")
            self.assertEqual(sorted((f[0], f[1]) for f in u["dias"]), [(s, d) for s in (a, b) for d in range(1, 8)])
        self.assertEqual([u["numero"] for u in CAL["unidades"]], list(range(1, 25)))

    def test_la_semana_tipo_se_respeta_en_las_unidades_de_contenido(self):
        for u in CAL["unidades"]:
            if u["numero"] in (11, 24):
                continue  # las de repaso tienen su propia forma
            a, b = u["semanas"]
            for d in DIAS:
                if d.semana not in (a, b):
                    continue
                if d.dia <= 5:
                    self.assertEqual(d.tipo, "leccion", f"{d.etiqueta}")
                elif d.dia == 7:
                    self.assertEqual(d.tipo, "cultura", f"{d.etiqueta}")
                else:
                    self.assertEqual(d.tipo, "repaso" if d.semana == a else "prueba", f"{d.etiqueta}")

    def test_los_tipos_son_los_conocidos_y_todo_dia_tiene_foco_y_salida(self):
        for d in DIAS:
            self.assertIn(d.tipo, plan.TIPOS, d.etiqueta)
            self.assertTrue(d.foco.strip(), d.etiqueta)
            self.assertTrue(d.salida.strip(), d.etiqueta)
            self.assertTrue(d.tema_es.strip() and d.tema_ru.strip(), d.etiqueta)

    def test_ningun_tema_se_repite(self):
        repetidos = [t for t, n in Counter(d.tema_es for d in DIAS).items() if n > 1]
        self.assertEqual(repetidos, [])

    def test_las_fases_suman_el_ano_y_las_horas(self):
        fases = CAL["meta"]["fases"]
        self.assertEqual(fases[0]["semanas"][0], 1)
        for f1, f2 in zip(fases, fases[1:]):
            self.assertEqual(f1["semanas"][1] + 1, f2["semanas"][0])
        self.assertEqual(fases[-1]["semanas"][1], 52)
        self.assertEqual(len(DIAS) * CAL["meta"]["minutos_por_dia"] / 60, CAL["meta"]["horas_totales"])
        self.assertEqual({d.nivel for d in DIAS if d.unidad and d.unidad <= 11}, {"A1"})
        self.assertEqual({d.nivel for d in DIAS if d.unidad and d.unidad >= 12}, {"A2"})

    def test_la_fase_de_cada_semana_coincide_con_el_nivel_de_su_unidad(self):
        for d in DIAS:
            if d.unidad:
                self.assertEqual(plan.fase_de(CAL, d.semana), d.nivel, d.etiqueta)
            else:
                self.assertEqual(plan.fase_de(CAL, d.semana), "Final", d.etiqueta)

    def test_hay_lecciones_nuevas_de_sobra_para_el_vocabulario_objetivo(self):
        minimo, maximo = CAL["meta"]["palabras_nuevas_por_leccion"]
        lecciones = sum(1 for d in DIAS if d.tipo == "leccion")
        self.assertGreaterEqual(lecciones * maximo, CAL["meta"]["vocabulario_objetivo"]["A2"])
        self.assertGreaterEqual(lecciones * minimo, CAL["meta"]["vocabulario_objetivo"]["A1"])


class TestElPlanAnualEstaAlDia(unittest.TestCase):
    def test_la_tabla_de_plan_anual_coincide_con_el_yaml(self):
        self.assertTrue(plan.plan_anual_al_dia(CAL), "corre scripts/plan.py --actualizar")

    def test_la_tabla_lista_las_24_unidades_y_la_fase_final(self):
        filas = [l for l in plan.tabla_unidades(CAL).splitlines() if l.startswith("| ") and not l.startswith("| Unidad")]
        self.assertEqual(len(filas), 25)


class TestLasLeccionesEscritas(unittest.TestCase):
    def test_las_semanas_1_y_2_estan_completas(self):
        for s in (1, 2):
            for n in range(1, 8):
                self.assertTrue((plan.CURSO / f"semana-{s:02d}" / f"dia-{n}.md").exists(), f"semana {s} día {n}")

    def test_toda_leccion_existente_pasa_el_validador(self):
        for ruta in validar.lecciones():
            with self.subTest(leccion=str(ruta.relative_to(RAIZ))):
                self.assertEqual(validar.problemas(ruta, CAL), [])

    def test_las_lecciones_de_la_unidad_1_estan_revisadas(self):
        for ruta in validar.lecciones():
            datos, _ = validar.frontmatter(ruta.read_text(encoding="utf-8"))
            if datos.get("unidad") == 1:
                self.assertTrue(datos["revisado"], str(ruta))

    def test_la_plantilla_tiene_las_franjas_de_una_leccion_de_30_minutos(self):
        _, cuerpo = validar.frontmatter((RAIZ / "curso" / "plantilla-leccion.md").read_text(encoding="utf-8"))
        tramos = validar.franjas(cuerpo)
        self.assertEqual(validar.problemas_de_franjas(tramos, 30), [])
        self.assertEqual(validar.problemas_de_apartados("leccion", tramos), [])
        self.assertIn(validar.CONTRASTE, cuerpo)


class TestElValidadorSePoneEnRojoCuandoToca(unittest.TestCase):
    def _escribir(self, texto: str) -> pathlib.Path:
        carpeta = pathlib.Path(tempfile.mkdtemp()) / "curso" / "semana-01"
        carpeta.mkdir(parents=True)
        ruta = carpeta / "dia-1.md"
        ruta.write_text(texto, encoding="utf-8")
        return ruta

    def test_una_leccion_de_45_minutos_no_pasa(self):
        texto = (plan.CURSO / "semana-01" / "dia-1.md").read_text(encoding="utf-8").replace("(29–30 мин)", "(29–45 мин)")
        errores = validar.problemas(self._escribir(texto), CAL)
        self.assertTrue(any("termina en 45" in e for e in errores), errores)

    def test_un_tema_que_no_es_el_del_calendario_no_pasa(self):
        texto = (plan.CURSO / "semana-01" / "dia-1.md").read_text(encoding="utf-8").replace('tema_es: "El alfabeto y las cinco vocales"', 'tema_es: "Otro tema"')
        errores = validar.problemas(self._escribir(texto), CAL)
        self.assertTrue(any("no coincide con el calendario" in e for e in errores), errores)

    def test_una_leccion_sin_contraste_con_el_ruso_no_pasa(self):
        texto = (plan.CURSO / "semana-01" / "dia-1.md").read_text(encoding="utf-8").replace(validar.CONTRASTE, "### Nota")
        errores = validar.problemas(self._escribir(texto), CAL)
        self.assertTrue(any("Контраст" in e for e in errores), errores)

    def test_una_leccion_con_hueco_entre_apartados_no_pasa(self):
        texto = (plan.CURSO / "semana-01" / "dia-1.md").read_text(encoding="utf-8").replace("(3–6 мин)", "(4–6 мин)")
        errores = validar.problemas(self._escribir(texto), CAL)
        self.assertTrue(any("hueco" in e for e in errores), errores)

    def test_el_archivo_tiene_que_estar_donde_dice_su_frontmatter(self):
        texto = (plan.CURSO / "semana-01" / "dia-2.md").read_text(encoding="utf-8")
        errores = validar.problemas(self._escribir(texto), CAL)  # se guarda como dia-1.md
        self.assertTrue(any("frontmatter dice" in e for e in errores), errores)


class TestElVocabulario(unittest.TestCase):
    def test_cada_leccion_nueva_tiene_entre_6_y_10_palabras(self):
        minimo, maximo = CAL["meta"]["palabras_nuevas_por_leccion"]
        for ruta in validar.lecciones():
            datos, cuerpo = validar.frontmatter(ruta.read_text(encoding="utf-8"))
            if datos["tipo"] == "leccion":
                n = len(validar.filas_de_vocabulario(cuerpo))
                self.assertTrue(minimo <= n <= maximo, f"{ruta}: {n}")

    def test_los_tsv_de_anki_estan_al_dia(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        exportar_anki.exportar(destino)
        for generado in sorted(destino.glob("*.tsv")):
            versionado = RAIZ / "vocabulario" / generado.name
            self.assertTrue(versionado.exists(), f"falta vocabulario/{generado.name}: corre scripts/exportar_anki.py")
            self.assertEqual(versionado.read_text(encoding="utf-8"), generado.read_text(encoding="utf-8"), f"vocabulario/{generado.name} desactualizado")

    def test_ninguna_palabra_genera_dos_tarjetas(self):
        """Once entradas se enseñan dos veces (lo lista revisar_lexico.py). Eso
        lo decide el profesor; lo que el mazo no puede tener es la misma palabra
        dos veces."""
        import revisar_lexico
        claves = [revisar_lexico.normalizar(l.split("\t")[0])
                  for l in (RAIZ / "vocabulario" / "todo.tsv").read_text(encoding="utf-8").splitlines()[1:]]
        repetidas = {k for k in claves if claves.count(k) > 1}
        self.assertEqual(repetidas, set())

    def test_el_informe_de_lexico_ve_las_dos_tablas(self):
        """Hay DOS tablas de vocabulario y los 50 domingos usan la otra.

        `validar.filas_de_vocabulario` solo lee «Словарь дня»; los días de
        cultura usan «3. Слова», con dos pares de columnas por fila.
        `exportar_anki` leía las dos y `revisar_lexico` solo la primera, así
        que el informe de repeticiones no veía unas mil entradas y pasaba de
        135 repetidas a 13 sin que nada fallara —y el docstring de
        `exportar_anki.exportar` prometía justamente que las lista—. Quien
        decide qué tabla tiene un día es `exportar_anki.filas_de`, una sola
        vez, y este test exige que el informe pase por ahí."""
        import revisar_lexico
        ix = revisar_lexico.lexico()
        domingos = [d for d in plan.dias(CAL)
                    if d.tipo == "cultura" and d.ruta.exists()]
        self.assertGreaterEqual(len(domingos), 30)
        for d in domingos[:5] + domingos[-5:]:
            datos, filas = exportar_anki.filas_de(d.ruta)
            self.assertTrue(filas, f"{d.ruta}: sin filas de vocabulario")
            for fila in filas:
                clave = revisar_lexico.normalizar(fila[0])
                if not clave:
                    continue
                self.assertIn(clave, ix,
                              f"{d.ruta}: «{fila[0]}» no llega al informe de léxico")

    def test_las_tarjetas_no_llevan_negritas_ni_estan_vacias(self):
        for linea in (RAIZ / "vocabulario" / "todo.tsv").read_text(encoding="utf-8").splitlines()[1:]:
            es, ru, _, etiquetas = linea.split("\t")
            self.assertNotIn("**", es)
            self.assertTrue(es and ru and etiquetas.startswith("S"))


class TestElGeneradorCuidaLaCache(unittest.TestCase):
    """El prompt va en tres bloques: estable, unidad, día. Lo volátil va último."""

    def test_el_dia_no_esta_en_los_bloques_cacheados(self):
        d = plan.dia(CAL, 3, 2)
        sistema, usuario = escribir_leccion.armar_prompt(CAL, d)
        self.assertIn(d.tema_es, usuario)
        self.assertIn(d.salida, usuario)
        self.assertNotIn(d.salida, sistema[0]["text"])
        self.assertNotIn("EL DÍA QUE HAY QUE ESCRIBIR", sistema[0]["text"] + sistema[1]["text"])

    def test_el_bloque_estable_es_identico_para_dos_dias_de_unidades_distintas(self):
        a, _ = escribir_leccion.armar_prompt(CAL, plan.dia(CAL, 3, 1))
        b, _ = escribir_leccion.armar_prompt(CAL, plan.dia(CAL, 30, 4))
        self.assertEqual(a[0]["text"], b[0]["text"])
        self.assertEqual(a[0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(a[1]["cache_control"], {"type": "ephemeral"})

    def test_el_bloque_de_la_unidad_es_identico_para_dos_dias_de_la_misma_unidad(self):
        a, _ = escribir_leccion.armar_prompt(CAL, plan.dia(CAL, 5, 1))
        b, _ = escribir_leccion.armar_prompt(CAL, plan.dia(CAL, 6, 4))
        self.assertEqual(a[1]["text"], b[1]["text"])
        self.assertIn("La familia y las personas", a[1]["text"])

    def test_un_tipo_sin_modelo_en_su_unidad_toma_el_de_la_unidad_1(self):
        """Sin un modelo propio de ese tipo, el prompt presta el de la unidad 1.

        Hasta el 2026-10-28 esto se comprobaba buscando la primera unidad
        **sin ninguna lección escrita**, y con las 24 escritas eso dejó de
        existir: la prueba se caía con un StopIteration en vez de comprobar
        nada. El caso sigue existiendo por otro lado, y es estable porque es
        una propiedad del calendario: **la unidad 24 es de repaso y no tiene
        ni un día de tipo `leccion`**, así que un día de ese tipo en su semana
        tiene que prestar el modelo de la unidad 1."""
        # Se llama a `bloque_unidad`, que es exactamente lo que `armar_prompt`
        # pone en `sistema[1]`, y no a `armar_prompt`: ése arma además el
        # mensaje del día, que busca el día en la lista del calendario y con
        # un día inventado se cae.
        d = dataclasses.replace(plan.dia(CAL, 47, 1), tipo="leccion")
        self.assertIn("curso/semana-01/dia-1.md", escribir_leccion.bloque_unidad(CAL, d))
        # Y la otra mitad: lo que sí tiene modelo propio no presta nada.
        propio, _ = escribir_leccion.armar_prompt(CAL, plan.dia(CAL, 47, 1))
        self.assertNotIn("curso/semana-01/dia-1.md", propio[1]["text"])

    def test_el_dia_que_se_reescribe_sigue_en_el_bloque_cacheado(self):
        """Excluirlo haría que el bloque cambiara de un día a otro de la misma
        unidad, que es justo lo que la caché no puede permitirse."""
        d = plan.dia(CAL, 1, 1)
        sistema, _ = escribir_leccion.armar_prompt(CAL, d)
        self.assertIn("curso/semana-01/dia-1.md", sistema[1]["text"])

    def test_lo_guardado_lleva_revisado_false_aunque_el_modelo_diga_otra_cosa(self):
        texto = (plan.CURSO / "semana-01" / "dia-1.md").read_text(encoding="utf-8")
        limpio = escribir_leccion.limpiar("```markdown\n" + texto + "\n```")
        datos, cuerpo = validar.frontmatter(limpio)
        self.assertIs(datos["revisado"], False)
        self.assertIn("## 1. Разминка (0–3 мин)", cuerpo)
        with self.assertRaises(ValueError):
            escribir_leccion.limpiar("Aquí va la lección:\n---\n")

    def test_la_etapa_del_ruso_se_retira_con_las_unidades(self):
        self.assertIn("по-русски", escribir_leccion.etapa_del_ruso(1))
        self.assertIn("Единицы 19-24", escribir_leccion.etapa_del_ruso(22))
        self.assertIn("Единицы 19-24", escribir_leccion.etapa_del_ruso(None))

    def test_el_modelo_y_el_esfuerzo_son_los_previstos(self):
        self.assertEqual(escribir_leccion.MODELO, "claude-opus-5-5")
        self.assertIn(escribir_leccion.ESFUERZO, ("medium", "high", "xhigh"))
        self.assertIn(escribir_leccion.MODELO, escribir_leccion.PRECIOS)


class TestElSitio(unittest.TestCase):
    """El sitio público: tres idiomas, el diseño y las páginas que pide AdSense."""

    def setUp(self):
        self.cfg = construir_sitio.cargar_config()
        self.textos = construir_sitio.cargar_textos()
        self.idiomas = [i["codigo"] for i in self.textos["idiomas"]]

    def _construir(self, cfg=None):
        """Construye en una carpeta temporal, con el MISMO índice de audio.

        Sin copiarlo, `indice_de_audio` no encuentra nada en la carpeta nueva y
        el sitio sale sin un solo ▶, así que `test_docs_esta_al_dia` compararía
        un sitio con audio contra uno sin audio y acusaría a `docs/` de estar
        desactualizado. Se copia solo el índice y no los 3.543 MP3: los botones
        dependen de él, no de que los archivos estén."""
        destino = pathlib.Path(tempfile.mkdtemp())
        # Lo mismo para los dibujos del vocabulario, y por lo mismo: se copia
        # solo el índice y no las 300 imágenes, porque los <img> dependen de él
        # y no de que los archivos estén.
        # El manifiesto de la baraja va con ellos y NO el .apkg de 22 MB: para
        # eso existe el manifiesto. El .apkg se finge con un archivo vacío,
        # porque el bloque solo mira que esté.
        apkg = RAIZ / "docs" / "vocabulario" / "espanol-desde-ruso.apkg"
        if apkg.exists():
            (destino / "vocabulario").mkdir(parents=True, exist_ok=True)
            (destino / "vocabulario" / apkg.name).touch()
        for carpeta, nombre in (("audio", construir_sitio.INDICE_AUDIO),
                                ("img", construir_sitio.INDICE_IMG),
                                ("vocabulario", construir_sitio.MANIFIESTO_BARAJA)):
            indice = RAIZ / "docs" / carpeta / nombre
            if indice.exists():
                (destino / carpeta).mkdir(parents=True, exist_ok=True)
                shutil.copy2(indice, destino / carpeta / nombre)
        construir_sitio.construir(destino, cfg or self.cfg, self.textos)
        return destino

    def test_los_tres_idiomas_tienen_sus_cinco_paginas(self):
        destino = self._construir()
        for i in self.textos["idiomas"]:
            carpeta = destino / i["carpeta"] if i["carpeta"] else destino
            for nombre in ("index.html", "kurs.html", "o-kurse.html", "kontakt.html", "privacy.html"):
                ruta = carpeta / nombre
                self.assertTrue(ruta.exists(), f"{i['codigo']}/{nombre}")
                self.assertIn(f'<html lang="{i["html"]}"', ruta.read_text(encoding="utf-8"))

    def test_cada_pagina_ofrece_la_misma_pagina_en_los_otros_idiomas(self):
        """El conmutador no manda a la portada: manda a la MISMA página."""
        destino = self._construir()
        pagina = (destino / "es" / "kurs.html").read_text(encoding="utf-8")
        self.assertIn('href="../kurs.html" hreflang="ru"', pagina)
        self.assertIn('href="../en/kurs.html" hreflang="en"', pagina)
        self.assertIn('href="../es/kurs.html" hreflang="es"', pagina)
        self.assertIn('aria-current="true"', pagina)
        raiz = (destino / "privacy.html").read_text(encoding="utf-8")
        self.assertIn('href="./es/privacy.html"', raiz)

    def test_hay_hreflang_para_los_buscadores(self):
        destino = self._construir()
        portada = (destino / "index.html").read_text(encoding="utf-8")
        for i in self.textos["idiomas"]:
            self.assertIn(f'rel="alternate" hreflang="{i["html"]}"', portada)

    def test_las_lecciones_existen_solo_en_ruso(self):
        """No es un olvido: el curso enseña español A TRAVÉS del ruso, así que
        una lección en español no tendría sentido."""
        destino = self._construir()
        for i in self.textos["idiomas"]:
            if not i["carpeta"]:
                continue
            self.assertFalse((destino / i["carpeta"] / "semana-01").exists(), i["codigo"])
        leccion = destino / "semana-01" / "dia-1.html"
        self.assertTrue(leccion.exists())
        self.assertIn('<html lang="ru"', leccion.read_text(encoding="utf-8"))

    def test_el_indice_de_cada_idioma_enlaza_todas_las_lecciones_escritas(self):
        destino = self._construir()
        for i in self.textos["idiomas"]:
            carpeta = destino / i["carpeta"] if i["carpeta"] else destino
            raiz = ".." if i["carpeta"] else "."
            indice = (carpeta / "kurs.html").read_text(encoding="utf-8")
            for ruta in validar.lecciones():
                datos, _ = validar.frontmatter(ruta.read_text(encoding="utf-8"))
                enlace = f'{raiz}/semana-{int(datos["semana"]):02d}/dia-{datos["dia"]}.html'
                self.assertIn(enlace, indice, f"{i['codigo']} → {enlace}")

    def test_la_portada_dice_cuantas_lecciones_hay_de_verdad(self):
        destino = self._construir()
        n = len(validar.lecciones())
        for i in self.textos["idiomas"]:
            carpeta = destino / i["carpeta"] if i["carpeta"] else destino
            portada = (carpeta / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<span class="n">{n}</span>', portada)
            self.assertIn(f"/ {len(DIAS)} ", portada)

    def test_cada_leccion_enlaza_con_la_anterior_y_la_siguiente(self):
        destino = self._construir()
        pagina = (destino / "semana-01" / "dia-2.html").read_text(encoding="utf-8")
        self.assertIn("dia-1.html", pagina)
        self.assertIn("dia-3.html", pagina)
        self.assertIn("Урок 2", pagina)

    def test_el_contraste_con_el_ruso_se_marca_para_poder_destacarlo(self):
        """Es la firma del curso, así que en la lección se ve distinto."""
        destino = self._construir()
        pagina = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn('<section class="contraste">', pagina)
        self.assertIn("Контраст с русским", pagina)

    def test_las_tablas_van_en_su_propia_caja_con_scroll(self):
        """Una tabla de diálogo no cabe en un móvil; si no se encierra, empuja
        la página entera y el texto se sale.

        Cuenta cualquier `<table ...>` y cualquier envoltorio
        `tabla-env ...`, no el texto exacto `<table>` ni `<div
        class="tabla-env">`: la tabla de vocabulario lleva `role="table"` y
        la de diálogo una segunda clase (`tabla-dialogo`), así que contar el
        literal exacto acusaba de huérfanas a tablas que SÍ estaban
        envueltas."""
        destino = self._construir()
        pagina = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"<table[ >]", pagina)),
                          len(re.findall(r'<div class="tabla-env', pagina)))

    def test_el_boton_de_dia_y_noche_esta_en_todas_las_paginas(self):
        destino = self._construir()
        paginas = ["index.html", "kurs.html", "privacy.html", "es/index.html",
                   "en/kurs.html", "semana-01/dia-1.html"]
        for nombre in paginas:
            pagina = (destino / nombre).read_text(encoding="utf-8")
            self.assertIn('id="tema"', pagina, nombre)
            self.assertIn('class="luna"', pagina, nombre)
            self.assertIn('class="sol"', pagina, nombre)
        # La etiqueta sale en el idioma de la página.
        for i in self.idiomas:
            carpeta = destino / i if i != "ru" else destino
            self.assertIn(self.textos[i]["tema"], (carpeta / "index.html").read_text(encoding="utf-8"), i)

    def test_la_eleccion_del_lector_gana_sobre_el_sistema(self):
        """Sin las tres piezas, el botón pinta pero no manda: el selector de
        `prefers-color-scheme` tiene que ceder ante data-tema."""
        destino = self._construir()
        pagina = (destino / "index.html").read_text(encoding="utf-8")
        self.assertIn(':root:not([data-tema="light"])', pagina)
        self.assertIn(':root[data-tema="dark"]', pagina)
        self.assertIn("localStorage.getItem('tema')", pagina)

    def test_el_tema_se_aplica_antes_de_pintar(self):
        """Si el script fuera al final, quien eligió noche vería un fogonazo
        blanco en cada carga."""
        destino = self._construir()
        pagina = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertLess(pagina.index("localStorage.getItem('tema')"), pagina.index("</head>"))

    def _sin_terceros(self):
        """La configuración real con TODO lo de terceros apagado a mano.

        Es la misma lección que `TestLaPublicidad._con()` aprendió el
        2026-10-27, y aquí no se aplicó: estas tres pruebas partían de
        `web/sitio.yaml` y solo apagaban AdSense, así que su significado
        dependía de que las demás ranuras estuvieran vacías POR CASUALIDAD. El
        día que se pegó el bloque de Yandex (2026-12-09) las tres se pusieron
        en rojo sin que nadie hubiera tocado el generador: Yandex se quedó con
        la cabecera —que es la regla de «un hueco, una red»— y donde la prueba
        contaba tres `adsbygoogle` había dos.

        Lo que se prueba y lo que corre tienen que ser lo que la prueba DICE,
        no lo que hubiera en producción ese día."""
        cfg = construir_sitio.cargar_config()
        cfg["adsense"] = {"cliente": "", "bloques": {}}
        cfg["analitica"] = {"google": ""}
        cfg["yandex"] = {"bloques": {}}
        cfg["contador"] = {"endpoint": ""}
        return cfg

    def test_sin_anuncios_configurados_no_se_carga_nada_de_terceros(self):
        destino = self._construir(self._sin_terceros())
        for nombre in ("index.html", "es/index.html", "en/kurs.html", "semana-01/dia-1.html"):
            pagina = (destino / nombre).read_text(encoding="utf-8")
            for rastro in ("adsbygoogle", "googlesyndication", "googletagmanager", 'id="cookies"'):
                self.assertNotIn(rastro, pagina, f"{nombre}: {rastro}")
        for i in self.idiomas:
            carpeta = destino / i if i != "ru" else destino
            self.assertIn(self.textos[i]["privacidad"]["sin_cookies_texto"][:40],
                          (carpeta / "privacy.html").read_text(encoding="utf-8"))

    def test_con_anuncios_configurados_aparecen_y_el_aviso_de_cookies_tambien(self):
        cfg = self._sin_terceros()
        cfg["adsense"]["cliente"] = "ca-pub-0000000000000000"
        cfg["adsense"]["bloques"] = {"cabecera": "111", "dentro": "222", "pie": "333"}
        destino = self._construir(cfg)
        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn("ca-pub-0000000000000000", leccion)
        self.assertEqual(leccion.count('class="adsbygoogle"'), 3, "cabecera, dentro y pie")
        self.assertIn('id="cookies"', leccion)
        self.assertLess(leccion.index('data-ad-slot="222"'), leccion.index("4. Практика"))
        # El aviso de cookies sale en el idioma de la página.
        for i in self.idiomas:
            carpeta = destino / i if i != "ru" else destino
            portada = (carpeta / "index.html").read_text(encoding="utf-8")
            self.assertIn(self.textos[i]["cookies_ok"], portada, i)
            privacidad = (carpeta / "privacy.html").read_text(encoding="utf-8")
            self.assertIn("AdSense", privacidad)
            self.assertNotIn(self.textos[i]["privacidad"]["sin_cookies_texto"][:40], privacidad)

    def test_un_bloque_sin_identificador_no_deja_hueco(self):
        cfg = self._sin_terceros()
        cfg["adsense"]["cliente"] = "ca-pub-0000000000000000"
        cfg["adsense"]["bloques"] = {"cabecera": "111", "dentro": "", "pie": ""}
        destino = self._construir(cfg)
        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertEqual(leccion.count('class="adsbygoogle"'), 1)

    def test_el_sitemap_lista_los_tres_idiomas_y_las_lecciones(self):
        destino = self._construir()
        mapa = (destino / "sitemap.xml").read_text(encoding="utf-8")
        for i in self.textos["idiomas"]:
            base = f"{i['carpeta']}/" if i["carpeta"] else ""
            self.assertIn(f"/{base}index.html", mapa, i["codigo"])
            self.assertIn(f"/{base}kurs.html", mapa, i["codigo"])
        for ruta in validar.lecciones():
            datos, _ = validar.frontmatter(ruta.read_text(encoding="utf-8"))
            self.assertIn(f"semana-{int(datos['semana']):02d}/dia-{datos['dia']}.html", mapa)
        self.assertIn("sitemap.xml", (destino / "robots.txt").read_text(encoding="utf-8"))

    def test_un_borrador_se_anuncia_como_borrador(self):
        destino = self._construir()
        for ruta in validar.lecciones():
            datos, _ = validar.frontmatter(ruta.read_text(encoding="utf-8"))
            pagina = (destino / f"semana-{int(datos['semana']):02d}" / f"dia-{datos['dia']}.html").read_text(encoding="utf-8")
            aviso = self.textos["ru"]["leccion"]["borrador"][:30]
            if datos["revisado"]:
                self.assertNotIn(aviso, pagina, str(ruta))
            else:
                self.assertIn(aviso, pagina, str(ruta))

    def test_los_textos_estan_completos_en_los_tres_idiomas(self):
        """Una clave que falte en un idioma revienta la construcción de esa
        página, y es el tipo de fallo que solo se ve mirando esa página."""
        def claves(d, prefijo=""):
            salida = set()
            for k, v in d.items():
                salida.add(prefijo + k)
                if isinstance(v, dict):
                    salida |= claves(v, f"{prefijo}{k}.")
            return salida
        referencia = claves(self.textos["ru"])
        for i in ("es", "en"):
            self.assertEqual(referencia - claves(self.textos[i]), set(), f"faltan claves en {i}")

    def test_docs_esta_al_dia(self):
        destino = self._construir()
        for generado in destino.rglob("*"):
            if not generado.is_file():
                continue
            rel = generado.relative_to(destino)
            versionado = RAIZ / "docs" / rel
            self.assertTrue(versionado.exists(), f"falta docs/{rel}: corre scripts/construir_sitio.py")
            # El .apkg no lo escribe el generador del sitio sino
            # `exportar_apkg.py`, y aquí es un archivo vacío que solo está para
            # que el bloque de descarga se pinte. Compararlo acusaría a `docs/`
            # de algo que esta prueba no mira, y además son 22 MB de binario
            # que `read_text` ni siquiera puede abrir.
            if generado.suffix == ".apkg":
                continue
            # Los binarios se comparan por bytes. Desde que el icono se copia
            # a la construcción —tiene que estar donde apunta el <link>, que
            # es relativo— hay PNG en este recorrido, y `read_text` sobre un
            # PNG revienta con un error que no dice nada de lo que pasa. El
            # texto se sigue comparando como texto, que es lo que da un diff
            # legible cuando una página se queda vieja.
            if generado.suffix.lower() in (".png", ".webp", ".jpg", ".ico", ".woff2", ".mp3"):
                self.assertEqual(versionado.read_bytes(), generado.read_bytes(), f"docs/{rel} desactualizado")
                continue
            self.assertEqual(versionado.read_text(encoding="utf-8"), generado.read_text(encoding="utf-8"), f"docs/{rel} desactualizado")


class TestElProgresoDelLector(unittest.TestCase):
    """Sin registro y sin servidor: el navegador recuerda por dónde iba.

    Lo que se fija aquí es el contrato entre el HTML que genera el sitio y
    progreso.js, que es lo único que los ata: un atributo que cambie de nombre
    no rompe ninguna página, deja de funcionar el progreso y nadie se entera."""

    def setUp(self):
        self.cfg = construir_sitio.cargar_config()
        self.textos = construir_sitio.cargar_textos()
        self.destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(self.destino, self.cfg, self.textos)
        self.cal = plan.cargar()

    def _leer(self, *partes):
        return self.destino.joinpath(*partes).read_text(encoding="utf-8")

    def test_el_guion_se_publica_y_lo_cargan_las_paginas(self):
        self.assertTrue((self.destino / "progreso.js").exists())
        for ruta in (("index.html",), ("kurs.html",), ("es", "index.html"),
                     ("semana-01", "dia-1.html")):
            html_ = self._leer(*ruta)
            self.assertIn("progreso.js", html_, "/".join(ruta))
            self.assertIn("CURSO_DIAS=", html_, "/".join(ruta))

    def test_la_leccion_se_marca_con_article_y_no_con_el_li_del_indice(self):
        """progreso.js busca article[data-leccion] para saber en qué lección está.

        Si buscara [data-leccion] a secas, el primero del índice es un <li> de
        la lección 1: abrir «todas las lecciones» movería «la última leída» al
        principio del curso y «continuar» mandaría al día 1."""
        guion = self._leer("progreso.js")
        self.assertIn("querySelector('article[data-leccion]')", guion)
        leccion = self._leer("semana-01", "dia-1.html")
        self.assertIn('<article data-leccion="1">', leccion)
        self.assertIn('id="marcar-caja"', leccion)
        self.assertIn('id="enlace-siguiente"', leccion)
        indice = self._leer("kurs.html")
        self.assertIn('<li data-leccion="1">', indice)
        self.assertNotIn("<article data-leccion", indice)

    def test_solo_las_escritas_estan_en_el_mapa(self):
        """«Continuar» no puede mandar a una lección que no existe."""
        mapa = json.loads(construir_sitio.mapa_de_dias(self.cal))
        escritas = {d.numero for d in construir_sitio.escritas(self.cal)}
        self.assertEqual(set(int(k) for k in mapa), escritas)
        for n, ruta in mapa.items():
            self.assertTrue((self.destino / ruta).exists(), f"{n} → {ruta}")

    def test_lo_que_depende_del_navegador_nace_oculto(self):
        """La primera visita no sabe nada del lector: sin esto se vería un botón
        «continuar» vacío y un contador en cero, que desaniman."""
        portada = self._leer("index.html")
        for trozo in ('id="continuar"', 'id="mio"', 'id="borrar-progreso"'):
            i = portada.index(trozo)
            self.assertIn("hidden", portada[i:portada.index(">", i)], trozo)
        self.assertIn("[hidden]{display:none!important}", construir_sitio.CSS,
                      "el [hidden] del navegador pierde contra .boton{display:inline-block}")

    def test_el_aviso_de_que_el_progreso_no_viaja_esta_en_los_tres_idiomas(self):
        """Es lo único que el lector tiene que saber: no hay cuenta, y si cambia
        de teléfono o borra los datos del navegador, las marcas no van con él."""
        for i in self.textos["idiomas"]:
            aviso = self.textos[i["codigo"]]["progreso"]["aviso"]
            carpeta = self.destino / i["carpeta"] if i["carpeta"] else self.destino
            for pagina in ("index.html", "kurs.html"):
                self.assertIn(html.escape(aviso), carpeta.joinpath(pagina).read_text(encoding="utf-8"),
                              f"{i['codigo']}/{pagina}")


class TestElFormatoAnidado(unittest.TestCase):
    def test_la_negrita_dentro_de_cursiva_conserva_el_enfasis(self):
        self.assertEqual(construir_sitio.md("*el **doce** de marzo*"),
                         "<p><em>el <strong>doce</strong> de marzo</em></p>")

    def test_los_delimitadores_juntos_no_absorben_la_frase_siguiente(self):
        self.assertEqual(construir_sitio.md("***El** banco está cerrado.*\n**Artículo**"),
                         "<p><em><strong>El</strong> banco está cerrado.</em>\n<strong>Artículo</strong></p>")
        self.assertEqual(construir_sitio.md("*es **suyo***"),
                         "<p><em>es <strong>suyo</strong></em></p>")

    def test_la_cursiva_dentro_de_negrita_no_pierde_el_audio_por_formato(self):
        self.assertEqual(construir_sitio.md("**Coma antes de *que***"),
                         "<p><strong>Coma antes de <em>que</em></strong></p>")

    def test_la_tabla_de_contrastes_conserva_ambas_cursivas(self):
        self.assertEqual(construir_sitio.md("***Ser* / *estar***"),
                         "<p><strong><em>Ser</em> / <em>estar</em></strong></p>")

    def test_el_codigo_y_los_asteriscos_escapados_se_conservan(self):
        self.assertEqual(construir_sitio.md("`**doce**`"),
                         "<p><code>**doce**</code></p>")
        self.assertNotIn("<strong>", construir_sitio.md(r"\*\*doce\*\*"))


class TestElTachado(unittest.TestCase):
    """~~h~~otel y ~~Yo gusto~~: sin tachado, la forma mala parece la buena."""

    def test_las_dobles_tildes_se_vuelven_del(self):
        self.assertEqual(construir_sitio.md("~~h~~otel"), "<p><del>h</del>otel</p>")
        self.assertEqual(construir_sitio.md("una ~~forma mala~~ aquí"),
                         "<p>una <del>forma mala</del> aquí</p>")

    def test_una_tilde_suelta_no_tacha_nada(self):
        self.assertIn("~", construir_sitio.md("a ~~ b"))

    def test_ninguna_leccion_publicada_deja_tildes_a_la_vista(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        for ruta in destino.glob("semana-*/dia-*.html"):
            self.assertNotIn("~~", ruta.read_text(encoding="utf-8"), ruta.name)


class TestLaPublicidad(unittest.TestCase):
    """Lo que AdSense pide y el generador tiene que poner solo."""

    def setUp(self):
        self.textos = construir_sitio.cargar_textos()
        self.cfg = construir_sitio.cargar_config()

    def _con(self, **cambios):
        """Construye con la publicidad APAGADA salvo que la prueba la encienda.

        Antes partía del `web/sitio.yaml` real tal cual, y eso funcionó solo
        mientras ese fichero estuvo vacío: `_con()` significaba «sin anuncios»
        por casualidad, no por decisión. El día que el profesor puso su
        identificador de AdSense, las dos pruebas del caso «sin anuncios»
        se pusieron en rojo sin que nadie hubiera tocado el generador.

        Una prueba no puede depender de un valor de producción: aquí se apagan
        a mano, y la que quiera anuncios los pide con `adsense=...`."""
        cfg = copy.deepcopy(self.cfg)
        cfg["adsense"] = {"cliente": "", "bloques": {}}
        cfg["analitica"] = {"google": ""}
        # Y Yandex, por el mismo motivo: el día que el profesor pegue un
        # identificador en `web/sitio.yaml`, estas pruebas no pueden cambiar de
        # significado sin que nadie haya tocado el generador.
        cfg["yandex"] = {"bloques": {}}
        cfg["contador"] = {"endpoint": ""}
        cfg.update(cambios)
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, self.textos)
        return destino

    def test_sin_cliente_no_se_carga_nada_de_terceros(self):
        """El sitio se publica hoy sin anuncios y sin aviso de cookies: eso es lo
        que deja que la política de privacidad diga la verdad."""
        destino = self._con()
        portada = (destino / "index.html").read_text(encoding="utf-8")
        for rastro in ("googlesyndication", "adsbygoogle", "googletagmanager", 'id="cookies"'):
            self.assertNotIn(rastro, portada, rastro)
        self.assertFalse((destino / "ads.txt").exists(), "un ads.txt sin cliente es peor que ninguno")

    def test_con_cliente_salen_los_bloques_el_aviso_y_el_ads_txt(self):
        destino = self._con(adsense={"cliente": "ca-pub-1234567890123456",
                                     "bloques": {"cabecera": "111", "dentro": "222", "pie": "333"}})
        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertEqual(leccion.count('class="adsbygoogle"'), 3, "cabecera, dentro y pie")
        self.assertIn("googlesyndication.com", leccion)
        self.assertIn('id="cookies"', leccion, "con anuncios hace falta el aviso")
        self.assertIn("google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0",
                      (destino / "ads.txt").read_text(encoding="utf-8"))

    def test_la_politica_de_privacidad_cuenta_los_anuncios_solo_si_los_hay(self):
        """Decir que hay anuncios cuando no los hay, o callarlos cuando los hay,
        son las dos formas de que la política mienta."""
        sin = (self._con() / "es" / "privacy.html").read_text(encoding="utf-8")
        con = (self._con(adsense={"cliente": "ca-pub-1", "bloques": {"pie": "9"}})
               / "es" / "privacy.html").read_text(encoding="utf-8")
        self.assertNotIn("google.com/settings/ads", sin)
        self.assertIn("google.com/settings/ads", con)

    def test_el_ads_txt_y_el_cname_solo_con_dominio_propio(self):
        """ads.txt tiene que estar en la RAÍZ del dominio. En
        usuario.github.io/proyecto/ cae en /proyecto/ads.txt, donde AdSense no
        mira: por eso el dominio propio no es un lujo, es el requisito."""
        anuncios = {"cliente": "ca-pub-1234567890123456", "bloques": {"pie": "333"}}
        en_github = self._con(adsense=anuncios, dominio="https://ianmusicall-max.github.io/espanol-desde-ruso")
        self.assertFalse((en_github / "CNAME").exists(), "un CNAME de github.io deja el sitio sin servir")

        propio = self._con(adsense=anuncios, dominio="https://espanoldesderuso.com")
        self.assertEqual((propio / "CNAME").read_text(encoding="utf-8").strip(), "espanoldesderuso.com")
        self.assertTrue((propio / "ads.txt").exists())


class TestElContadorDeVisitas(unittest.TestCase):
    """El número del pie. Lo pidió el profesor habiéndosele dicho el precio.

    Lo que estas pruebas vigilan no es el número —que vive en Cloudflare y no
    se puede comprobar desde aquí— sino las cuatro cosas que lo romperían en
    silencio: que apagado no se cargue nada, que encendido nazca OCULTO, que
    la política lo diga, y que un endpoint raro no escriba marcado."""

    def setUp(self):
        self.textos = construir_sitio.cargar_textos()
        self.cfg = construir_sitio.cargar_config()

    def _con(self, endpoint):
        cfg = copy.deepcopy(self.cfg)
        cfg["adsense"] = {"cliente": "", "bloques": {}}
        cfg["analitica"] = {"google": ""}
        cfg["yandex"] = {"bloques": {}}
        cfg["contador"] = {"endpoint": endpoint}
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, self.textos)
        return destino

    def test_el_endpoint_del_repo_pasa_el_saneador(self):
        """Encendido el 2026-10-31, con el Worker ya desplegado.

        Lo que esto vigila es lo único que puede romperse al escribir esa
        línea a mano: un endpoint que el saneador rechace deja el contador
        apagado **en silencio** —ni error, ni aviso, ni número— y nadie se
        entera hasta mirar el pie. Un `http://`, un espacio o una barra de
        más bastan.

        Si algún día se quiere apagar, se vacía la línea y esta prueba lo
        admite: lo que no admite es una a medio escribir."""
        bruto = (self.cfg.get("contador") or {}).get("endpoint") or ""
        if not bruto.strip():
            self.skipTest("el contador está apagado a propósito")
        self.assertEqual(construir_sitio.endpoint_del_contador(self.cfg), bruto.strip(),
                         f"el saneador rechaza {bruto!r}: el contador quedaría mudo")
        self.assertTrue(construir_sitio.hay_contador(self.cfg))

    def test_sin_endpoint_no_se_cuenta_ni_se_carga_nada(self):
        destino = self._con("")
        for pagina in ("index.html", "kurs.html", "semana-01/dia-1.html"):
            html_ = (destino / pagina).read_text(encoding="utf-8")
            self.assertNotIn('id="visitas"', html_, pagina)
            self.assertNotIn("CURSO_CONTADOR", html_, pagina)
            self.assertNotIn("curso.visitado", html_, pagina)

    def test_el_numero_NO_viaja_en_el_html_y_el_bloque_nace_oculto(self):
        """El total llega de un fetch, así que el rótulo tiene que nacer
        escondido: si el endpoint se cae, una extensión lo bloquea o no hay
        red, lo que queda es nada y no un rótulo con el hueco en blanco."""
        destino = self._con("https://contador.ejemplo.workers.dev")
        html_ = (destino / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="visitas" hidden', html_)
        self.assertRegex(html_, r'<b id="visitas-n"></b>')

    def test_sale_en_el_pie_de_todas_las_paginas_y_en_los_tres_idiomas(self):
        destino = self._con("https://contador.ejemplo.workers.dev")
        for pagina in ("index.html", "kurs.html", "slovar.html",
                       "semana-01/dia-1.html", "semana-53/dia-1.html",
                       "es/index.html", "en/index.html"):
            html_ = (destino / pagina).read_text(encoding="utf-8")
            self.assertIn('id="visitas"', html_, pagina)
            self.assertIn("CURSO_CONTADOR", html_, pagina)

    def test_cada_idioma_formatea_el_numero_con_SU_separador(self):
        """1 234 en ruso, 1.234 en español, 1,234 en inglés: lo hace
        `toLocaleString`, así que al guion hay que pasarle el idioma de la
        PÁGINA y no uno fijo."""
        destino = self._con("https://contador.ejemplo.workers.dev")
        for pagina, codigo in (("index.html", "ru"), ("es/index.html", "es"),
                               ("en/index.html", "en")):
            html_ = (destino / pagina).read_text(encoding="utf-8")
            self.assertIn(f'"locale": "{codigo}"', html_, pagina)

    def test_cuenta_una_VISITA_y_no_una_pagina_vista(self):
        """La marca va en la pestaña: recargar no infla nada y leer diez
        lecciones cuenta una vez. De eso dependen el rótulo —que dice
        «visitas»— y las 1.000 escrituras diarias del plan gratuito."""
        js = construir_sitio.CONTADOR_JS
        self.assertIn("sessionStorage", js)
        self.assertIn("curso.visitado", js)
        self.assertNotIn("localStorage", js)
        # POST solo la primera vez; las demás leen.
        self.assertIn('method:nueva?"POST":"GET"', js.replace(" ", ""))

    def test_un_cero_no_se_ensena_y_un_fallo_no_rompe_la_pagina(self):
        js = construir_sitio.CONTADOR_JS
        self.assertIn("j.total<1", js.replace(" ", ""))
        self.assertIn(".catch(", js)
        # La lectura de la pestaña también va en try/catch: en ventana privada
        # `sessionStorage` puede reventar al leerlo.
        self.assertIn("try{", js.replace(" ", ""))

    def test_la_politica_de_privacidad_lo_dice_y_nombra_cloudflare(self):
        """Si el pie enseña un número, hay que decir de dónde sale. Lo único
        que una política no puede hacer es describir mal lo que el sitio
        carga."""
        apagado = self._con("")
        encendido = self._con("https://contador.ejemplo.workers.dev")
        for idioma, ruta in (("ru", "privacy.html"), ("es", "es/privacy.html"),
                             ("en", "en/privacy.html")):
            with self.subTest(idioma=idioma):
                titulo = self.textos[idioma]["privacidad"]["contador"]
                self.assertNotIn(titulo, (apagado / ruta).read_text(encoding="utf-8"),
                                 "apagado no carga nada, así que no hay nada que declarar")
                con = (encendido / ruta).read_text(encoding="utf-8")
                self.assertIn(titulo, con)
                self.assertIn("Cloudflare", con)

    def test_NO_enciende_el_aviso_de_cookies(self):
        """No pone cookie, no es de un tercero y no sirve para perfilar: el
        aviso es de la publicidad y de la analítica, no de esto."""
        cfg = copy.deepcopy(self.cfg)
        cfg["adsense"] = {"cliente": "", "bloques": {}}
        cfg["analitica"] = {"google": ""}
        cfg["yandex"] = {"bloques": {}}
        cfg["contador"] = {"endpoint": "https://contador.ejemplo.workers.dev"}
        self.assertFalse(construir_sitio.necesita_cookies(cfg))

    def test_un_endpoint_raro_deja_el_contador_apagado(self):
        """Va DENTRO de un <script>, donde `html.escape` no protege de nada y
        `json.dumps` no escapa la barra: un `</script>` cerraría la etiqueta.
        Sale de un YAML que edita una persona a mano."""
        malos = ['https://x.dev"</script><script>alert(1)</script>',
                 "http://inseguro.dev", "javascript:alert(1)",
                 "//x.dev", "x.dev", " ", "https://x.dev' onload='x"]
        for malo in malos:
            with self.subTest(malo=malo):
                self.assertEqual(
                    construir_sitio.endpoint_del_contador({"contador": {"endpoint": malo}}), "")
        bueno = "https://contador.algo.workers.dev"
        self.assertEqual(
            construir_sitio.endpoint_del_contador({"contador": {"endpoint": bueno}}), bueno)

    def test_la_banda_de_cookies_no_tapa_la_ultima_linea_del_pie(self):
        """La banda es `position:fixed` y el contador es lo último del pie.

        No es un defecto del contador: hasta ayer la última línea era el
        enlace de Telegram y también quedaba debajo. Medido en Chromium, la
        banda llega a 140 px (ruso a 320 px), así que el pie reserva 10rem
        mientras esté. Al aceptar, el <div> se BORRA del documento, de modo
        que el :has() deja de casar y el hueco desaparece solo."""
        css = construir_sitio.CSS
        self.assertIn("body:has(#cookies) footer.sitio{padding-bottom:10rem}", css)
        # El hueco reservado tiene que superar lo que mide la banda. Si
        # alguien afloja uno de los dos, esto se pone en rojo aquí y no en un
        # móvil.
        self.assertGreater(10 * 16, 140, "10rem tienen que tapar los 140 px medidos")

    def test_el_worker_existe_y_no_guarda_nada_del_lector(self):
        """El contador es propio y no un servicio de fuera: los gratuitos se
        caen —hits.sh tuvo que mudarse de dominio porque no podía pagar la
        renovación— y un dominio caducado cargándose en 394 páginas es una
        petición a quien lo registre después."""
        worker = pathlib.Path("web/contador-worker.js").read_text(encoding="utf-8")
        self.assertIn("espanoldesderuso.com", worker, "el origen tiene que estar fijado")
        self.assertIn("access-control-allow-origin", worker)
        # Guarda un entero y nada más.
        for prohibido in ("CF-Connecting-IP", "cf-connecting-ip", "user-agent",
                          "Set-Cookie", "set-cookie", "referer"):
            self.assertNotIn(prohibido, worker, f"el Worker no puede tocar {prohibido}")

    def test_el_worker_cuenta_tambien_por_www(self):
        """El sitio se abre por el dominio pelado y por `www`, y
        `access-control-allow-origin` no admite una lista: hay que devolver el
        origen de quien pregunta. Con uno solo fijado, al lector que entra por
        `www` el navegador le descarta la respuesta y el contador se calla sin
        error y sin aviso, que es el peor fallo que puede tener esto."""
        worker = pathlib.Path("web/contador-worker.js").read_text(encoding="utf-8")
        # Los dos salen del dominio del repo y no de una copia a mano: el día
        # que el curso cambie de dominio, esto se pone en rojo aquí.
        apex = (self.cfg.get("dominio") or "").rstrip("/")
        self.assertTrue(apex.startswith("https://"), "el dominio tiene que ser https")
        www = "https://www." + apex[len("https://"):]
        for origen in (apex, www):
            self.assertIn(f'"{origen}"', worker,
                          f"el Worker no acepta {origen}: ese lector no cuenta")
        # Y la cabecera no puede llevar los dos juntos: una lista ahí no es
        # válida y los navegadores la rechazan entera.
        self.assertNotIn(f"{apex} {www}", worker)
        self.assertNotIn(f"{apex},{www}", worker)


class TestLaExportacionAWordPress(unittest.TestCase):
    """El XML que importa WordPress de un clic."""

    def setUp(self):
        self.cal = plan.cargar()
        self.destino = pathlib.Path(tempfile.mkdtemp())
        self.resumen = exportar_wordpress.exportar(
            self.cal, construir_sitio.cargar_config(), self.destino)
        self.arbol = ET.parse(self.destino / "curso-wordpress.xml").getroot()
        self.ns = {"wp": "http://wordpress.org/export/1.2/",
                   "content": "http://purl.org/rss/1.0/modules/content/"}

    def _items(self, tipo):
        return [i for i in self.arbol.findall(".//item")
                if i.find("wp:post_type", self.ns).text == tipo]

    def test_estan_todas_las_lecciones_escritas_y_el_indice(self):
        self.assertEqual(len(self._items("post")), len(construir_sitio.escritas(self.cal)))
        self.assertEqual(len(self._items("page")), 1, "la página del índice")

    def test_las_lecciones_sin_revisar_entran_como_borrador(self):
        """La regla 6 del proyecto tiene que sobrevivir al cambio de plataforma:
        si entraran publicadas, mudarse a WordPress sería la forma de saltársela
        sin querer."""
        for d, item in zip(construir_sitio.escritas(self.cal), self._items("post")):
            datos, _ = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))
            self.assertEqual(item.find("wp:status", self.ns).text,
                             "publish" if datos.get("revisado") else "draft",
                             f"lección {d.numero}")

        # Y el camino del borrador se ejercita a mano, porque desde el
        # 2026-10-29 el profesor firmó las 365 y en el curso ya no hay
        # ninguna sin revisar. La versión anterior exigía «hay de las dos» y
        # se puso en rojo ese día: medía el CONTENIDO y no el código, así que
        # el camino que la regla 6 tiene que proteger se quedaba sin probar
        # justo cuando dejó de recorrerse solo.
        real = exportar_wordpress.cuerpo_de
        primera = construir_sitio.escritas(self.cal)[0]

        def sin_revisar(d):
            datos, contenido = real(d)
            if d.numero == primera.numero:
                datos = dict(datos, revisado=False)
            return datos, contenido

        otro = pathlib.Path(tempfile.mkdtemp())
        exportar_wordpress.cuerpo_de = sin_revisar
        try:
            exportar_wordpress.exportar(self.cal, construir_sitio.cargar_config(), otro)
        finally:
            exportar_wordpress.cuerpo_de = real
        arbol = ET.parse(otro / "curso-wordpress.xml").getroot()
        posts = [i for i in arbol.findall(".//item")
                 if i.find("wp:post_type", self.ns).text == "post"]
        self.assertEqual(posts[0].find("wp:status", self.ns).text, "draft")

    def test_el_contraste_con_el_ruso_no_depende_del_css_del_sitio(self):
        """Es la firma del curso y lo único que un tema ajeno se llevaría por
        delante del todo, así que va con el estilo dentro."""
        for item in self._items("post")[:5]:
            cuerpo = item.find("content:encoded", self.ns).text
            if "contraste" in cuerpo:
                self.assertIn('class="contraste" style=', cuerpo)
                break
        else:
            self.fail("ninguna de las cinco primeras lecciones trae el bloque de contraste")

    def test_cada_leccion_lleva_su_unidad_como_categoria(self):
        for d, item in zip(construir_sitio.escritas(self.cal), self._items("post")):
            cats = [c.text for c in item.findall("category") if c.get("domain") == "category"]
            self.assertEqual(cats, [exportar_wordpress.categoria_de(self.cal, d)[0]], f"lección {d.numero}")

    def test_las_direcciones_son_legibles_fuera_del_cirilico(self):
        """WordPress acepta un slug en cirílico, pero la URL viaja codificada
        como %D0%A3… y se vuelve ilegible al compartirla por WhatsApp."""
        for item in self._items("post"):
            nombre = item.find("wp:post_name", self.ns).text
            self.assertRegex(nombre, r"^urok-\d+$")

    def test_el_orden_del_curso_y_el_del_blog_coinciden(self):
        """Un blog ordena por fecha descendente y un curso se lee del 1 al 100:
        la lección 1 tiene que ser la MÁS ANTIGUA o la portada abre por la 100."""
        fechas = [i.find("wp:post_date", self.ns).text for i in self._items("post")]
        self.assertEqual(fechas, sorted(fechas))

    def test_ningun_cdata_se_corta_a_la_mitad(self):
        """Un «]]>» dentro del contenido cierra la sección antes de tiempo y el
        importador rechaza el archivo entero. El XML parsea, que es la prueba."""
        bruto = (self.destino / "curso-wordpress.xml").read_text(encoding="utf-8")
        self.assertNotIn("]]>]]>", bruto)
        ET.fromstring(bruto)


class TestElDespliegueEnNetlify(unittest.TestCase):
    """netlify.toml no se usa hoy, y por eso es justo el que se queda viejo.

    Un archivo de despliegue que nombra un script que ya no existe no rompe
    nada aquí: rompe el día que alguien conecta el repositorio y el sitio sale
    vacío. Estas pruebas leen el archivo y comprueban contra el repo real."""

    def setUp(self):
        import tomllib
        self.cfg = tomllib.loads((RAIZ / "netlify.toml").read_text(encoding="utf-8"))

    def test_el_comando_de_construccion_es_el_generador_de_verdad(self):
        comando = self.cfg["build"]["command"]
        self.assertIn("requirements.txt", comando, "sin dependencias el build falla")
        guion = re.search(r"python\s+(\S+\.py)", comando)
        self.assertIsNotNone(guion, f"no se reconoce el guion en: {comando}")
        self.assertTrue((RAIZ / guion.group(1)).exists(), guion.group(1))

    def test_publica_la_carpeta_que_el_generador_escribe(self):
        """Si no coinciden, Netlify sirve un directorio vacío y el error que se
        ve es «Page not found», que no apunta a este archivo."""
        self.assertEqual(RAIZ / self.cfg["build"]["publish"], construir_sitio.DOCS)

    def test_el_ads_txt_no_se_cachea_mucho(self):
        """AdSense lo consulta solo; una copia vieja le hace creer que el sitio
        no declara su editor y deja de pagar el inventario."""
        cabeceras = {h["for"]: h["values"] for h in self.cfg.get("headers", [])}
        self.assertIn("/ads.txt", cabeceras)
        edad = re.search(r"max-age=(\d+)", cabeceras["/ads.txt"]["Cache-Control"])
        self.assertLessEqual(int(edad.group(1)), 3600)


class TestNingunEnlaceLlevaANingunaParte(unittest.TestCase):
    """215 enlaces rotos vivieron meses en el sitio sin que nadie los viera.

    Eran el conmutador de idioma en las páginas que existen en UNO solo: las
    100 lecciones (en ruso, que son el curso) y los 7 documentos del programa
    (en español). El lector pulsaba «ES» en una lección y le salía un 404, y
    los hreflang apuntaban a páginas que no existen. No se vio antes porque
    ninguna prueba recorría los enlaces: se miraba que el conmutador llevara a
    la misma página, no que esa página estuviera."""

    def setUp(self):
        self.destino = pathlib.Path(tempfile.mkdtemp())
        self.textos = construir_sitio.cargar_textos()
        construir_sitio.construir(self.destino, construir_sitio.cargar_config(), self.textos)

    def test_no_hay_un_solo_enlace_interno_roto(self):
        rotos = revisar_adsense.enlaces_rotos(self.destino)
        self.assertEqual(rotos, [], f"{len(rotos)} rotos, p.ej. {rotos[:3]}")

    def test_en_una_leccion_el_conmutador_no_mueve_al_lector(self):
        """Cuarta versión de esto, y las tres anteriores estaban mal.

        La 1.ª apuntaba a la gemela y daba 404 (215 enlaces rotos). La 2.ª
        mandaba a la portada de ese idioma, y el profesor lo reportó en cuanto
        lo usó: pulsas «ES» esperando esta página en español y apareces en la
        portada, habiendo perdido la lección que leías. La 3.ª dejó los tres
        inertes, y el profesor volvió: «no cambian los idiomas». Las tres
        fallaban en lo mismo —la página nunca DECÍA que aquí no hay versión en
        ese idioma; el motivo estaba en un `title`, que en el móvil no existe—.

        El contrato de ahora: ningún `<a>` en el conmutador, los otros dos
        idiomas son botones con la portada que van a OFRECER, y el propio es un
        span inerte (era enlace a la portada, así que pulsar «ru» desde una
        lección en ruso también te sacaba de ella)."""
        leccion = (self.destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        conmutador = re.search(r'<div class="idiomas".*?</div>', leccion, re.S).group(0)
        self.assertNotIn("<a ", conmutador, "el conmutador no puede llevar a ninguna parte")
        self.assertEqual(2, conmutador.count('class="apagado"'), conmutador)
        self.assertIn('<span lang="ru" aria-current="true">', conmutador)
        self.assertNotIn("../es/semana-01", leccion)

    def test_el_aviso_explica_por_que_y_nace_oculto(self):
        """El defecto de las tres versiones anteriores era este: nada decía al
        lector por qué el otro idioma no hacía lo que esperaba. El aviso lo
        dice, y nace oculto porque sin JavaScript los botones no abren nada y
        un aviso suelto en la cabecera no explicaría nada de nada."""
        leccion = (self.destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        aviso = re.search(r'<p class="sin-idioma".*?</p>', leccion, re.S).group(0)
        self.assertIn("hidden", aviso)
        self.assertIn(self.textos["ru"]["solo_este_idioma"], aviso)
        self.assertIn(self.textos["ru"]["ir_a_portada"], aviso)
        # Y el guion que los enciende tiene que estar en esa página: sin él los
        # botones son adorno y volvemos a la tercera versión.
        self.assertIn("sin-idioma", construir_sitio.IDIOMA_SCRIPT)
        self.assertIn(construir_sitio.IDIOMA_SCRIPT, leccion)

    def test_la_portada_que_ofrece_el_aviso_existe(self):
        """Nadie más comprueba esto: `revisar_adsense.enlaces_rotos` se salta el
        `href=""` vacío (lo rellena el navegador) y los `<script>`. O sea que el
        destino viaja en un `data-portada` que ningún revisor mira.

        Y es justo el fallo que esta suite ya ha cazado dos veces por el mismo
        motivo —el conmutador y las tarjetas del mapa de unidades—: una ruta
        relativa escrita sin tener en cuenta en qué carpeta está la página."""
        for relativa in ("semana-01/dia-1.html", "semana-14/dia-7.html",
                         "programa/metodologia.html", "test.html"):
            pagina = self.destino / relativa
            marcas = re.findall(r'data-portada="([^"]+)"', pagina.read_text(encoding="utf-8"))
            self.assertEqual(2, len(marcas), relativa)
            for destino in marcas:
                self.assertTrue((pagina.parent / destino).resolve().exists(),
                                f"{relativa} ofrece {destino}, que no existe")

    def test_pero_donde_la_pagina_sí_esta_traducida_el_conmutador_funciona(self):
        """El arreglo no podía apagar el conmutador en todo el sitio: en las
        cinco páginas que sí están en tres idiomas tiene que llevar a la
        gemela, no a la portada."""
        for nombre in ("index.html", "kurs.html", "o-kurse.html", "kontakt.html", "privacy.html"):
            pagina = (self.destino / nombre).read_text(encoding="utf-8")
            conmutador = re.search(r'<div class="idiomas".*?</div>', pagina, re.S).group(0)
            self.assertNotIn("apagado", conmutador, nombre)
            self.assertIn(f'href="./es/{nombre}"', conmutador, nombre)
            self.assertIn(f'href="./en/{nombre}"', conmutador, nombre)

    def test_el_idioma_activo_se_resalta_tambien_cuando_es_un_span(self):
        """El resaltado colgaba de `.idiomas a[aria-current]`. Al dejar de ser
        un enlace, en 108 páginas no se veía cuál era el idioma activo."""
        self.assertIn(".idiomas [aria-current]{background:var(--acento)", construir_sitio.CSS)

    def test_una_pagina_sin_traducir_no_declara_hreflang(self):
        """hreflang dice «esta URL es la MISMA página traducida». Apuntarlo a la
        portada le cuenta a Google algo falso, que es peor que no decir nada."""
        leccion = (self.destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertNotIn('rel="alternate"', leccion)
        programa = next((self.destino / "programa").glob("*.html")).read_text(encoding="utf-8")
        self.assertNotIn('rel="alternate"', programa)

    def test_las_paginas_que_sí_estan_en_tres_idiomas_los_siguen_declarando(self):
        """El arreglo no puede llevarse por delante el hreflang de las que sí
        están traducidas: son las que el buscador tiene que emparejar."""
        for nombre in ("index.html", "kurs.html", "o-kurse.html", "privacy.html"):
            pagina = (self.destino / nombre).read_text(encoding="utf-8")
            self.assertEqual(pagina.count('rel="alternate"'), 3, nombre)


class TestElRevisorDeAdsense(unittest.TestCase):
    """Solo lee, y separa lo que se puede comprobar de lo que no."""

    def test_no_escribe_nada(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        antes = {p: p.stat().st_mtime_ns for p in destino.rglob("*") if p.is_file()}
        revisar_adsense.revisar(destino, construir_sitio.cargar_config(), plan.cargar())
        despues = {p: p.stat().st_mtime_ns for p in destino.rglob("*") if p.is_file()}
        self.assertEqual(antes, despues)

    def test_un_dominio_gratis_se_marca_como_que_falta(self):
        """github.io, netlify.app, vercel.app y wordpress.com son todos el mismo
        caso: el dominio no es tuyo. Si uno se escapara, el revisor diría que
        está listo y la solicitud se rechazaría un mes después."""
        destino = pathlib.Path(tempfile.mkdtemp())
        cfg = copy.deepcopy(construir_sitio.cargar_config())
        for host in ("usuario.github.io", "curso.netlify.app", "curso.vercel.app",
                     "curso.wordpress.com"):
            cfg["dominio"] = f"https://{host}"
            construir_sitio.construir(destino, cfg, construir_sitio.cargar_textos())
            filas = revisar_adsense.revisar(destino, cfg, plan.cargar())
            falta = [t for e, t, _ in filas if e == "FALTA" and "no es tuyo" in t]
            self.assertTrue(falta, f"{host} tendría que marcarse como dominio ajeno")

        cfg["dominio"] = "https://espanoldesderuso.com"
        construir_sitio.construir(destino, cfg, construir_sitio.cargar_textos())
        filas = revisar_adsense.revisar(destino, cfg, plan.cargar())
        self.assertFalse([t for e, t, _ in filas if e == "FALTA" and "no es tuyo" in t])


    def test_un_href_dentro_de_un_script_no_es_un_enlace(self):
        """El guion del test de nivel arma el enlace del resultado
        concatenando `href="'+dest.url+'"`. Leido como marca, eso es un enlace
        a un fichero que no existe, y el revisor cantaba un roto que ningun
        lector puede pulsar."""
        destino = pathlib.Path(tempfile.mkdtemp())
        (destino / "p.html").write_text(
            '<a href="existe.html">ok</a>'
            '<script>var h=\'<a href="\'+x.url+\'">\'</script>',
            encoding="utf-8")
        (destino / "existe.html").write_text("ok", encoding="utf-8")
        self.assertEqual(revisar_adsense.enlaces_rotos(destino), [])

    def test_y_un_enlace_roto_de_verdad_sigue_saliendo(self):
        """El arreglo no puede dejar ciego al revisor: es la prueba que ya cazo
        215 rotos del conmutador de idioma y los enlaces del mapa."""
        destino = pathlib.Path(tempfile.mkdtemp())
        (destino / "p.html").write_text('<a href="no-existe.html">x</a>', encoding="utf-8")
        self.assertEqual(revisar_adsense.enlaces_rotos(destino),
                         [("p.html", "no-existe.html")])


class TestPonerElDominio(unittest.TestCase):
    """El guion del día de la compra. Lo que se prueba es lo que se rompe."""

    def test_acepta_el_dominio_escrito_de_las_formas_normales(self):
        """Nadie teclea el dominio dos veces igual."""
        for entrada in ("espanoldesderuso.com", "ESPANOLDESDERUSO.COM",
                        "https://espanoldesderuso.com", "https://espanoldesderuso.com/",
                        "  espanoldesderuso.com  "):
            self.assertEqual(poner_dominio.comprobar(entrada), "espanoldesderuso.com", entrada)

    def test_rechaza_lo_que_dejaria_el_sitio_sin_servir(self):
        """Un CNAME con «https://» o con «www» dentro no sirve nada, y GitHub
        Pages no dice por qué: la página simplemente no carga."""
        for malo in ("www.midominio.com", "no es un dominio", "", "midominio",
                     "curso.github.io", "curso.netlify.app", "curso.wordpress.com"):
            with self.assertRaises(SystemExit, msg=malo):
                poner_dominio.comprobar(malo)

    def test_escribe_el_dominio_sin_llevarse_los_comentarios(self):
        """web/sitio.yaml es medio archivo de comentarios que explican cada
        ajuste. Un yaml.dump los borraría todos y nadie lo notaría hasta
        necesitarlos."""
        copia = pathlib.Path(tempfile.mkdtemp()) / "sitio.yaml"
        original = construir_sitio.CONFIG.read_text(encoding="utf-8")
        copia.write_text(original, encoding="utf-8")

        poner_dominio.escribir("espanoldesderuso.com", copia)
        nuevo = copia.read_text(encoding="utf-8")

        self.assertIn('dominio: "https://espanoldesderuso.com"', nuevo)
        self.assertEqual(nuevo.count("#"), original.count("#"), "se perdieron comentarios")
        self.assertEqual(len(nuevo.splitlines()), len(original.splitlines()))
        self.assertEqual(yaml.safe_load(nuevo)["dominio"], "https://espanoldesderuso.com")

    def test_con_dominio_propio_aparecen_el_cname_y_la_url_canonica(self):
        """Es lo que de verdad desbloquea AdSense, y se comprueba construyendo."""
        cfg = copy.deepcopy(construir_sitio.cargar_config())
        cfg["dominio"] = "https://espanoldesderuso.com"
        cfg["adsense"] = {"cliente": "ca-pub-1234567890123456", "bloques": {"pie": "333"}}
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, construir_sitio.cargar_textos())

        self.assertEqual((destino / "CNAME").read_text(encoding="utf-8").strip(),
                         "espanoldesderuso.com")
        self.assertTrue((destino / "ads.txt").exists())
        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn('rel="canonical" href="https://espanoldesderuso.com/semana-01/dia-1.html"',
                      leccion)
        self.assertNotIn("github.io", (destino / "sitemap.xml").read_text(encoding="utf-8"))

    def test_las_direcciones_de_github_pages_son_cuatro_y_cuatro(self):
        """Si alguien recorta la lista, el dominio resuelve a veces sí y a veces
        no, según a qué IP caiga: el fallo más difícil de leer que hay."""
        self.assertEqual(len(poner_dominio.A_GITHUB), 4)
        self.assertEqual(len(poner_dominio.AAAA_GITHUB), 4)
        for ip in poner_dominio.A_GITHUB:
            self.assertRegex(ip, r"^185\.199\.10[89]\.153$|^185\.199\.11[01]\.153$")
        texto = poner_dominio.instrucciones("ejemplo.com")
        for ip in poner_dominio.A_GITHUB + poner_dominio.AAAA_GITHUB:
            self.assertIn(ip, texto)
        self.assertIn("DNS only", texto, "el proxy de Cloudflare impide el certificado")


class TestLaFormaDeContacto(unittest.TestCase):
    """AdSense pide una forma de contactar, y el sitio la publica de verdad."""

    def setUp(self):
        self.cfg = construir_sitio.cargar_config()
        self.textos = construir_sitio.cargar_textos()

    def _construir(self, cfg):
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, self.textos)
        return destino

    def test_el_correo_sale_en_los_tres_idiomas(self):
        correo = self.cfg["autor"]["email"]
        self.assertTrue(correo, "sin correo, AdSense marca la página de contacto")
        destino = self._construir(self.cfg)
        for i in self.textos["idiomas"]:
            carpeta = destino / i["carpeta"] if i["carpeta"] else destino
            pagina = carpeta.joinpath("kontakt.html").read_text(encoding="utf-8")
            self.assertIn(f"mailto:{correo}", pagina, i["codigo"])

    def test_el_correo_publicado_es_el_de_la_configuracion_y_no_otro(self):
        """Un correo escrito a mano en una plantilla se queda viejo el día que
        se cambia el de verdad, y nadie se entera hasta que alguien escribe a
        una dirección muerta."""
        cfg = copy.deepcopy(self.cfg)
        cfg["autor"] = dict(cfg["autor"], email="otro@ejemplo.com")
        destino = self._construir(cfg)
        pagina = (destino / "kontakt.html").read_text(encoding="utf-8")
        self.assertIn("mailto:otro@ejemplo.com", pagina)
        self.assertNotIn(self.cfg["autor"]["email"], pagina)

    def test_sin_correo_la_pagina_lo_dice_en_vez_de_quedarse_muda(self):
        """Una página de contacto sin nada es peor que no tenerla: el lector no
        sabe si falta un dato o si es que no quieres que te escriban."""
        cfg = copy.deepcopy(self.cfg)
        cfg["autor"] = dict(cfg["autor"], email="")
        pagina = (self._construir(cfg) / "kontakt.html").read_text(encoding="utf-8")
        self.assertNotIn("mailto:", pagina)
        self.assertIn(html.escape(self.textos["ru"]["contacto"]["sin_correo"]), pagina)

    def test_las_paginas_del_sitio_no_publican_ningun_otro_correo(self):
        """El sitio es público: de lo que escribe el generador, el único correo
        que sale es el que el profesor puso a propósito para el curso.

        Las lecciones quedan fuera a propósito y no es una excusa: la 3-5
        enseña a dictar una dirección en español («arroba», «punto») y lleva
        cinco inventadas (ivan.petrov@gmail.com y compañía). Son material
        didáctico, no una fuga. Lo que esta prueba cuida es la otra cosa: que
        una dirección personal no se cuele por la cabecera, el pie, la página
        de contacto o los datos estructurados."""
        destino = self._construir(self.cfg)
        permitido = self.cfg["autor"]["email"]
        revisadas = 0
        for pagina in destino.rglob("*.html"):
            if pagina.parent.name.startswith("semana-"):
                continue
            revisadas += 1
            for correo in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", pagina.read_text(encoding="utf-8")):
                self.assertEqual(correo, permitido, f"{pagina.relative_to(destino)}: {correo}")
        self.assertGreater(revisadas, 20, "se saltearon casi todas: el filtro está mal")

    def test_la_cabecera_y_el_pie_de_una_leccion_tampoco_traen_correos(self):
        """La excepción de arriba vale para el CUERPO de la lección, que lo
        escribe el profesor. Lo que el generador pone alrededor no."""
        destino = self._construir(self.cfg)
        leccion = (destino / "semana-03" / "dia-5.html").read_text(encoding="utf-8")
        marco = leccion[:leccion.index("<main")] + leccion[leccion.index("</main>"):]
        self.assertNotIn("@gmail", marco)
        self.assertNotIn("@correo", marco)


class TestElAudioDeLasLecciones(unittest.TestCase):
    """Las frases españolas se pueden oír. Cuesta ~1,30 USD una sola vez."""

    def setUp(self):
        self.cal = plan.cargar()

    def test_no_se_locuta_la_columna_rusa(self):
        """Es el fallo que haría el audio inútil y costaría el doble: una voz
        española leyendo «Спокойной ночи»."""
        for f in generar_audio.todas_las_frases(self.cal):
            self.assertNotRegex(f, r"[а-яА-ЯёЁ]", f"se colaría ruso: {f!r}")

    def test_ni_las_cabeceras_ni_la_transcripcion_fonetica(self):
        """«Español» encabeza casi todas las tablas (199 veces) y «[a]» es un
        símbolo para leer con los ojos: una voz diría «corchete a corchete»."""
        self.assertFalse(generar_audio.vale_la_pena("Español"))
        self.assertFalse(generar_audio.vale_la_pena("[a]"))
        self.assertFalse(generar_audio.vale_la_pena("/kasa/"))
        self.assertFalse(generar_audio.vale_la_pena("— Спокойной ночи."))
        self.assertFalse(generar_audio.vale_la_pena("123"))
        for buena in ("casa", "— ¡Hola! ¿Qué tal?", "a", "Me llamo Ana"):
            self.assertTrue(generar_audio.vale_la_pena(buena), buena)

    def test_se_locuta_la_palabra_de_ejemplo_y_no_solo_la_letra(self):
        """En las tablas de fonética la letra está en la 1ª columna y la
        palabra («casa») en la 4ª, que es la que hay que oír. Mirar solo la
        primera columna dejaba fuera justo lo útil."""
        frases = generar_audio.frases_de(plan.dias(self.cal)[0].ruta)
        for palabra in ("casa", "mesa", "moto", "uno"):
            self.assertIn(palabra, frases)

    def test_la_misma_frase_se_locuta_y_se_paga_una_vez(self):
        """«Buenos días» sale en varias lecciones. El nombre es un hash del
        pedido entero, así que es el mismo archivo."""
        self.assertEqual(generar_audio.nombre_de("Buenos días"),
                         generar_audio.nombre_de("Buenos días"))
        self.assertNotEqual(generar_audio.nombre_de("Buenos días"),
                            generar_audio.nombre_de("Buenas noches"))
        self.assertNotEqual(generar_audio.nombre_de("Buenos días"),
                            generar_audio.nombre_de("Buenos días", voz="alloy"))
        self.assertEqual(len(generar_audio.todas_las_frases(self.cal)),
                         len(set(generar_audio.todas_las_frases(self.cal))))

    def test_un_archivo_vacio_no_cuenta_como_locutado(self):
        """Una descarga cortada dejaría un MP3 de cero bytes que el sitio
        serviría como bueno: el lector pulsa ▶ y no suena nada."""
        carpeta = pathlib.Path(tempfile.mkdtemp())
        (carpeta / generar_audio.nombre_de("casa")).write_bytes(b"")
        (carpeta / generar_audio.nombre_de("mesa")).write_bytes(b"ID3datos")
        pendientes = generar_audio.faltan(["casa", "mesa"], carpeta)
        self.assertEqual(pendientes, ["casa"])
        self.assertEqual(generar_audio.escribir_indice(["casa", "mesa"], carpeta), 1)

    def test_sin_audio_el_sitio_se_construye_igual_y_sin_botones(self):
        """El audio se genera por tandas: el estado normal durante un tiempo es
        «algunas frases sí y otras no», y ninguna página puede romperse."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        # Lo que se mira es el MARCADO servido y no los `<script>`. Desde el
        # 2026-10-29 el guion del test de palabras lleva `class="suena"`
        # dentro de una cadena —el ▶ de la palabra fallada, que solo se monta
        # si esa palabra tiene voz— y un buscador de texto acusaba a ese
        # trozo de código de ser un botón. Es exactamente lo que ya le pasó a
        # `revisar_adsense.enlaces_rotos`, que por esto se salta los scripts.
        sin_guiones = re.sub(r"<script\b.*?</script>", "", leccion, flags=re.S)
        self.assertNotIn('class="suena"', sin_guiones)
        # Y el reproductor SÍ se busca en la página entera: es un script, así
        # que esconderlo del registro sería dejar la guarda sin nada que ver.
        self.assertNotIn("sonando", leccion, "ni se carga el reproductor")

    def test_con_audio_salen_los_botones_y_el_reproductor(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        carpeta = destino / "audio"
        carpeta.mkdir(parents=True)
        for frase in ("casa", "— ¡Hola!"):
            (carpeta / generar_audio.nombre_de(frase)).write_bytes(b"ID3datos")
        generar_audio.escribir_indice(["casa", "— ¡Hola!"], carpeta)
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())

        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn('class="suena"', leccion)
        self.assertIn(f'data-audio="../audio/{generar_audio.nombre_de("casa")}"', leccion)
        self.assertIn("sonando", leccion, "el reproductor tiene que ir en la página")
        # y una lección sin ninguna de esas dos frases no carga el reproductor
        otra = (destino / "semana-09" / "dia-3.html").read_text(encoding="utf-8")
        self.assertNotIn("sonando", otra)


    def test_otra_voz_es_otro_archivo_y_no_pisa_la_primera(self):
        """Cambiar de voz cuesta los 1,30 USD otra vez, asi que hay que poder
        comparar dos sin que la segunda borre la primera. Y sobre todo: el
        indice no puede acabar mezclando dos voces en la misma pagina."""
        carpeta = pathlib.Path(tempfile.mkdtemp())
        frase = "Buenos dias"
        uno = generar_audio.nombre_de(frase, "nova")
        otro = generar_audio.nombre_de(frase, "sage")
        self.assertNotEqual(uno, otro)
        (carpeta / uno).write_bytes(b"x")
        self.assertEqual(generar_audio.faltan([frase], carpeta, "nova"), [])
        self.assertEqual(generar_audio.faltan([frase], carpeta, "sage"), [frase])
        generar_audio.escribir_indice([frase], carpeta, "nova")
        indice = json.loads((carpeta / generar_audio.INDICE).read_text(encoding="utf-8"))
        self.assertEqual(indice, {frase: uno})

    def test_la_muestra_coge_las_frases_mas_largas(self):
        """Una voz se juzga en una frase entera. Por orden de leccion la
        primera seria la letra «a», que no dice nada de como suena."""
        frases = ["a", "Buenos dias", "Me llamo Ana y vivo en Madrid", "casa"]
        self.assertEqual(generar_audio.muestra_de(frases, 2),
                         ["Me llamo Ana y vivo en Madrid", "Buenos dias"])
        self.assertEqual(len(generar_audio.muestra_de(frases, 99)), 4)

        # Y sobre las de verdad: ninguna de las tres primeras puede ser una letra
        reales = generar_audio.muestra_de(
            generar_audio.todas_las_frases(plan.cargar()), 3)
        self.assertTrue(all(len(f) > 10 for f in reales), reales)

    def test_sin_clave_no_se_inventa_nada(self):
        """Sin OPENAI_API_KEY devuelve 1 y no escribe un solo archivo: un MP3
        falso donde el lector espera una voz es peor que no tener audio."""
        carpeta = pathlib.Path(tempfile.mkdtemp())
        self.assertEqual(generar_audio.main(["--carpeta", str(carpeta)]), 1)
        self.assertEqual(list(carpeta.glob("*.mp3")), [])


class TestLaHistoria(unittest.TestCase):
    """Ana e Iván: un episodio por unidad, en el día `cultura` de la 2.ª semana.

    Lo que se vigila aquí es que el arco y el calendario no se separen. Es el
    fallo que más se repite en este proyecto: lo escrito en un .md y lo que de
    verdad corre dejan de coincidir, y nadie se entera porque nada se pone en
    rojo."""

    def setUp(self):
        self.cal = plan.cargar()
        self.unidades = self.cal["unidades"]
        self.arco = (RAIZ / "programa" / "historia.md").read_text(encoding="utf-8")

    def test_cada_unidad_tiene_su_episodio(self):
        for u in self.unidades:
            ep = u.get("episodio")
            self.assertIsNotNone(ep, f"unidad {u['numero']} sin episodio")
            self.assertTrue(ep.get("titulo"), u["numero"])
            self.assertTrue(ep.get("sinopsis"), u["numero"])

    def test_ningun_episodio_repite_titulo(self):
        titulos = [u["episodio"]["titulo"] for u in self.unidades]
        self.assertEqual(len(titulos), len(set(titulos)))

    def test_el_arco_escrito_nombra_los_mismos_episodios_que_el_calendario(self):
        """Si alguien renombra un episodio en el YAML y no en historia.md, el
        documento pasa a describir una historia que el curso no cuenta."""
        for u in self.unidades:
            self.assertIn(u["episodio"]["titulo"].split(":")[0][:18], self.arco,
                          f"unidad {u['numero']}: el arco no menciona «{u['episodio']['titulo']}»")

    def test_hay_un_dia_cultura_donde_cabe_el_episodio(self):
        """El episodio no añade un día ni un minuto: vive en un día que ya
        existe y que ya no es de gramática nueva."""
        dias = plan.dias(self.cal)
        for u in self.unidades:
            segunda = u["semanas"][1]
            culturales = [d for d in dias if d.semana == segunda and d.tipo == "cultura"]
            self.assertEqual(len(culturales), 1,
                             f"unidad {u['numero']}: la semana {segunda} no tiene un día de cultura")

    def test_el_arco_llega_hasta_el_examen(self):
        """El final del curso es el DELE A2, y la historia tiene que terminar
        ahí: es lo que convierte el examen en el desenlace y no en un trámite."""
        self.assertIn("DELE A2", self.arco)
        ultimo = self.unidades[-1]["episodio"]["sinopsis"]
        self.assertIn("DELE", ultimo, "el último episodio tiene que dejar a Iván en el examen")


class TestLaEntrada(unittest.TestCase):
    """Lo que ve quien llega por primera vez.

    «100 / 365 уроков открыто» es cierto y es lo tercero que se ve, pero se lee
    como «el curso está a medias». El mismo dato en meses contesta la pregunta
    que el visitante sí se hace: ¿me voy a quedar sin curso?"""

    def setUp(self):
        self.cfg = construir_sitio.cargar_config()
        self.textos = construir_sitio.cargar_textos()

    def test_el_ruso_declina_los_meses(self):
        """2-4 piden «месяца» y 5+ «месяцев», con la excepción de 12-14. Un
        «3 месяцев» en la portada delata que el sitio no lo escribió nadie."""
        formas = self.textos["ru"]["portada"]["meses"]
        casos = {100: (3, "месяца"), 120: (4, "месяца"), 150: (5, "месяцев"),
                 365: (12, "месяцев"), 390: (13, "месяцев"), 660: (22, "месяца")}
        for lecciones, espera in casos.items():
            self.assertEqual(construir_sitio.meses_de(lecciones, formas), espera, lecciones)

    def test_el_numero_de_meses_se_calcula_y_no_se_escribe(self):
        """«Más de tres meses» envejecería el día que se escriba la 101."""
        formas = self.textos["es"]["portada"]["meses"]
        self.assertEqual(construir_sitio.meses_de(100, formas)[0], 3)
        self.assertEqual(construir_sitio.meses_de(200, formas)[0], 6)

    def test_con_poco_curso_el_aviso_no_sale(self):
        """Por debajo de 60 lecciones la respuesta honrada a «¿me quedaré sin
        curso?» es que sí, así que no se dice lo contrario."""
        formas = self.textos["ru"]["portada"]["meses"]
        self.assertEqual(construir_sitio.meses_de(30, formas)[0], 2, "nunca baja de 2")

    def test_la_portada_lo_enseña_en_los_tres_idiomas(self):
        """El hueco {n} tiene que quedar relleno EN LA PROSA.

        Los `<script>` se quitan antes de mirar, igual que hace el revisor de
        enlaces rotos desde el 2026-10-26 y por el mismo motivo: el JSON de
        `window.CURSO_TEXTOS` lleva plantillas sin rellenar a propósito —«Шаг
        {n} из {total}», que el navegador rellena al pintar la guía— y un
        buscador de texto las acusaba de ser el hueco de los meses."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, self.cfg, self.textos)
        for i in self.textos["idiomas"]:
            carpeta = destino / i["carpeta"] if i["carpeta"] else destino
            bruto = carpeta.joinpath("index.html").read_text(encoding="utf-8")
            portada = re.sub(r"<script\b.*?</script>", "", bruto, flags=re.S)
            self.assertIn('class="progreso-nota"', portada, i["codigo"])
            self.assertNotIn("{n}", portada, f'{i["codigo"]}: quedó el hueco sin rellenar')
            self.assertNotIn("{meses}", portada, i["codigo"])
            # Y la guarda de la guarda: que quitar los <script> no haya dejado
            # la comprobación ciega.
            self.assertIn("{n}", bruto, "la plantilla de la guía tiene que estar en el JSON")

    def test_el_boton_principal_lleva_a_la_primera_leccion(self):
        """La entrada tiene UN camino obvio, y no puede llevar a un 404."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, self.cfg, self.textos)
        portada = (destino / "index.html").read_text(encoding="utf-8")
        destino_boton = re.search(r'id="empezar" href="([^"]+)"', portada).group(1)
        self.assertTrue((destino / destino_boton.lstrip("./")).exists(), destino_boton)


class TestLaCabecera(unittest.TestCase):
    """La barra de navegación no cabe en la columna de lectura.

    Con los dos al mismo ancho, en escritorio el título más los tres enlaces
    más los tres idiomas más el botón del tema sumaban ~708 px en una columna
    de 704, y el botón del tema caía a una segunda fila con 700 px de pantalla
    libres al lado. Fallaba por cuatro píxeles, así que solo se vio midiendo
    los hijos en un navegador, no mirando la captura.

    Esto es una comprobación del CSS y no del dibujo: fija la invariante —la
    barra más ancha que el texto— que es lo que impide que vuelva a pasar."""

    def setUp(self):
        self.css = construir_sitio.CSS

    def _rem(self, patron):
        m = re.search(patron, self.css)
        self.assertIsNotNone(m, patron)
        return float(m.group(1))

    def test_la_barra_es_mas_ancha_que_la_columna_de_lectura(self):
        texto = self._rem(r"--ancho:\s*([\d.]+)rem")
        barra = self._rem(r"header\.sitio \.envoltorio\{max-width:([\d.]+)rem\}")
        self.assertGreater(barra, texto,
                           "la cabecera tiene que poder usar más ancho que la prosa")

    def test_la_columna_de_lectura_sigue_siendo_estrecha(self):
        """Ensanchar la barra no puede ensanchar el texto: una línea de prosa
        muy larga se lee peor, y ese era justo el motivo de la columna."""
        texto = self._rem(r"--ancho:\s*([\d.]+)rem")
        self.assertLessEqual(texto, 48, "la prosa no debe pasar de ~48rem")

    def test_el_titulo_solo_crece_en_movil(self):
        """En móvil el título cede espacio y se recorta con puntos suspensivos
        para que el selector de idioma no se salga; en escritorio, si creciera,
        se comería el hueco que la nav reclama con su margen automático."""
        self.assertIn("header.sitio .marca{flex:0 1 auto}", self.css)
        self.assertRegex(self.css, r"header\.sitio \.marca\{[^}]*flex:1 1 auto")


class TestElMapaDeUnidades(unittest.TestCase):
    """24 tarjetas antes de la lista día a día.

    El índice crudo medía 21.482 px de alto —24 pantallas de scroll— y nadie
    navega eso. La idea viene de la referencia que mandó el profesor, que entra
    a cada curso por una tarjeta; lo que se tomó es esa estructura, no su
    aspecto."""

    def setUp(self):
        self.cal = plan.cargar()
        self.textos = construir_sitio.cargar_textos()
        self.destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(self.destino, construir_sitio.cargar_config(), self.textos)

    def _indice(self, carpeta=""):
        return self.destino.joinpath(carpeta, "kurs.html").read_text(encoding="utf-8")

    def test_hay_una_tarjeta_por_unidad(self):
        html_ = self._indice()
        self.assertEqual(html_.count('class="u-tarjeta'), len(self.cal["unidades"]))

    def test_cada_tarjeta_lleva_su_episodio(self):
        """Es donde la historia se ve sin abrir ninguna lección."""
        html_ = self._indice()
        for u in self.cal["unidades"]:
            self.assertIn(html.escape(u["episodio"]["titulo"]), html_, u["numero"])

    def test_una_unidad_escrita_enlaza_a_su_primera_leccion(self):
        """Y una sin escribir no manda a un 404: ancla a su sección de abajo."""
        html_ = self._indice()
        self.assertIn('href="./semana-01/dia-1.html"', html_)
        # Y desde una carpeta de idioma, con el prefijo que toca: las lecciones
        # viven solo en la raíz.
        self.assertIn('href="../semana-01/dia-1.html"', self._indice("es"))
        for destino in re.findall(r'class="u-tarjeta[^"]*" href="([^"]+)"', html_):
            if destino.startswith("#"):
                self.assertIn(f'id="{destino[1:]}"', html_, destino)
            else:
                self.assertTrue((self.destino / destino).exists(), destino)

    def test_las_unidades_sin_lecciones_se_ven_apagadas(self):
        """Prometer una puerta que no abre es peor que enseñarla cerrada.

        Desde que están escritas las 24 unidades (2026-10-28) **el sitio real
        no tiene ni una tarjeta apagada**, así que mirar el índice construido
        dejó de comprobar nada: la prueba pasaba con el mecanismo borrado. Se
        miran las dos cosas por separado, y el mecanismo se mira pasándole al
        generador los días de la unidad 24 apuntando a una semana que no
        existe —o sea, sin lecciones escritas—."""
        self.assertNotIn("u-tarjeta vacia", self._indice(),
                         "las 24 unidades están escritas: no debería quedar ninguna apagada")
        dias = [dataclasses.replace(d, semana=99) if d.unidad == 24 else d
                for d in plan.dias(self.cal)]
        mapa = construir_sitio._mapa_de_unidades(
            self.cal, dias, self.textos["ru"]["curso"], "ru", "")
        self.assertIn("u-tarjeta vacia", mapa)
        self.assertIn('href="#u24"', mapa,
                      "y una unidad sin lecciones ancla a su sección, no a una lección")

    def test_el_mapa_se_sale_de_la_columna_de_prosa(self):
        """Mismo motivo que la cabecera: un mapa no se lee renglón a renglón.
        Encerrado en los 44rem del texto solo caben dos columnas."""
        self.assertRegex(construir_sitio.CSS, r"\.mapa\{[^}]*width:min\(60rem")

    def test_el_pie_de_las_tarjetas_se_alinea_abajo(self):
        """Sin esto, dos tarjetas vecinas enseñan la barra a distinta altura
        según si el título ocupa una línea o dos."""
        self.assertRegex(construir_sitio.CSS, r"\.u-tarjeta \.pie\{[^}]*margin-top:auto")
        self.assertRegex(construir_sitio.CSS, r"\.u-tarjeta\{display:flex;flex-direction:column")

    def test_el_mapa_esta_en_los_tres_idiomas(self):
        for i in self.textos["idiomas"]:
            html_ = self._indice(i["carpeta"])
            self.assertIn('class="mapa"', html_, i["codigo"])
            self.assertIn(html.escape(self.textos[i["codigo"]]["curso"]["mapa"]), html_)


class TestElTestDeNivel(unittest.TestCase):
    """La segunda puerta: por qué lección empezar si ya se sabe algo.

    Hasta ahora el sitio tenía una sola entrada, la lección 1. Quien llega
    sabiendo algo lee «empieza por el alfabeto», decide que esto no es para él
    y se va.

    Lo que estas pruebas vigilan no es el aspecto sino las dos cosas que lo
    romperían en silencio: que la recomendación apunte a una lección que no
    existe —el fallo que esta suite ya cazó dos veces— y que la explicación del
    error le llegue al lector en un idioma que no lee."""

    def setUp(self):
        self.preguntas = construir_sitio.cargar_test()
        self.lista = self.preguntas["preguntas"]
        self.destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(self.destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        self.pagina = (self.destino / "test.html").read_text(encoding="utf-8")

    def _datos(self):
        m = re.search(r"window\.CURSO_TEST=(\{.*?\});\(function", self.pagina, re.S)
        self.assertIsNotNone(m, "la página no lleva los datos del test")
        return json.loads(m.group(1))

    # ---- las preguntas
    def test_cada_pregunta_apunta_a_una_unidad_que_existe(self):
        unidades = {u["numero"] for u in CAL["unidades"]}
        for q in self.lista:
            self.assertIn(q["unidad"], unidades, q["pregunta"])

    def test_van_en_orden_de_unidad(self):
        """De esto depende la recomendación entera: se empieza en la unidad de
        la PRIMERA fallada, o sea donde se acaba lo que ya se sabe. Desordenadas,
        fallar la última pregunta podría colocar a alguien antes que fallar la
        primera."""
        unidades = [q["unidad"] for q in self.lista]
        self.assertEqual(unidades, sorted(unidades), unidades)

    def test_el_navegador_recibe_un_grupo_por_unidad_y_en_orden(self):
        """El test varía porque de cada unidad se escoge una pregunta al azar.
        Lo que NO puede variar es el orden de los grupos: la recomendación sale
        de la unidad de la primera fallada."""
        grupos = self._datos()["grupos"]
        unidades = [g[0]["unidad"] for g in grupos]
        self.assertEqual(unidades, sorted(unidades), unidades)
        self.assertEqual(len(unidades), len(set(unidades)), "una unidad en dos grupos")
        for g in grupos:
            self.assertEqual(len({q["unidad"] for q in g}), 1, "grupo con dos unidades")

    def test_hay_mas_de_una_pregunta_por_unidad(self):
        """Es lo que hace que el test varíe. Con una sola por unidad vuelve a
        ser siempre el mismo test, y nadie se daría cuenta leyendo el código:
        seguiría funcionando igual de bien la primera vez."""
        for g in self._datos()["grupos"]:
            self.assertGreaterEqual(len(g), 2, f"unidad {g[0]['unidad']}: una sola variante")

    def test_las_variantes_de_una_unidad_no_repiten_el_mismo_error(self):
        """Repetir el test tiene que enseñar algo nuevo, no premiar la memoria
        de la pantalla anterior. Dos variantes con el mismo error serían la
        misma pregunta con otras palabras."""
        for g in self._datos()["grupos"]:
            for clave in ("pregunta", "error"):
                vistos = [q[clave] for q in g]
                self.assertEqual(len(vistos), len(set(vistos)),
                                 f"unidad {g[0]['unidad']}: {clave} repetido")

    def test_agrupar_ordena_por_unidad_aunque_el_fichero_no_lo_esté(self):
        grupos = construir_sitio.grupos_por_unidad([
            {"unidad": 5, "pregunta": "b", "opciones": [], "correcta": 0, "error_ru": "x"},
            {"unidad": 2, "pregunta": "a", "opciones": [], "correcta": 0, "error_ru": "y"},
            {"unidad": 5, "pregunta": "c", "opciones": [], "correcta": 0, "error_ru": "z"},
        ])
        self.assertEqual([[q["pregunta"] for q in g] for g in grupos], [["a"], ["b", "c"]])

    def test_barajar_copia_la_pregunta_y_recalcula_la_correcta(self):
        """Barajando sobre el original, la segunda partida encontraría las
        opciones ya movidas y `correcta` apuntando a otra cosa: le diría «has
        fallado» a quien acertó. Comprobado además en navegador, jugando una
        partida entera y pulsando siempre el botón cuyo TEXTO es el correcto."""
        js = construir_sitio.TEST_JS
        self.assertIn("q.opciones.slice()", js)
        self.assertIn("orden.indexOf(q.correcta)", js)
        # Y se reparte de nuevo al empezar y al repetir, que es donde se nota.
        self.assertEqual(js.count("repartir()"), 3)

    def test_la_respuesta_correcta_es_una_de_las_opciones_y_no_se_repite(self):
        for q in self.lista:
            self.assertGreaterEqual(len(q["opciones"]), 3, q["pregunta"])
            self.assertIn(q["correcta"], range(len(q["opciones"])), q["pregunta"])
            self.assertEqual(len(set(q["opciones"])), len(q["opciones"]),
                             f"dos opciones iguales en «{q['pregunta']}»")

    def test_el_error_esta_en_los_dos_idiomas_y_ninguno_vacio(self):
        """`error_ru` lo lee el alumno; `error_es` es la regla que revisa el
        profesor, que es quien aprueba (regla 6) y lee en español."""
        for q in self.lista:
            for clave in ("error_ru", "error_es"):
                self.assertTrue((q.get(clave) or "").strip(), f"{clave} en «{q['pregunta']}»")

    def test_al_navegador_va_el_ruso_y_no_el_espanol(self):
        """La primera versión mandaba la explicación en español, que es justo el
        idioma que el lector viene a aprender: explicarle su error ahí no le
        enseña nada."""
        for q in self.lista:
            self.assertIn(q["error_ru"], self.pagina, q["pregunta"])
            self.assertNotIn(q["error_es"], self.pagina, q["pregunta"])

    # ---- la recomendación
    def test_cada_inicio_de_unidad_es_una_leccion_que_existe(self):
        datos = self._datos()
        for unidad, d in datos["inicios"].items():
            self.assertTrue((self.destino / d["url"]).exists(), f"unidad {unidad}: {d['url']}")
        self.assertTrue((self.destino / datos["ultima"]["url"]).exists())

    def test_solo_se_listan_las_unidades_que_tienen_leccion_escrita(self):
        """Las demás caen en la última escrita de una unidad, que es la
        respuesta honrada: si ya sabe todo lo que el curso cubre, ahí es donde
        empieza.

        Y los días SIN unidad no cuentan: las semanas 49-52 son la fase final y
        la 53 el día de reserva. Esta prueba se puso en rojo al escribirlas
        —`int("null")`— y tenía razón: el generador estaba publicando una clave
        `null` en los datos del test."""
        datos = self._datos()
        escritas = {d.unidad for d in construir_sitio.escritas(CAL)
                    if d.unidad is not None}
        self.assertEqual({int(u) for u in datos["inicios"]}, escritas)
        self.assertNotIn("null", datos["inicios"],
                         "la fase final no es una unidad: no puede salir en los inicios")

    def test_la_ultima_del_test_de_nivel_no_es_el_dia_de_reserva(self):
        """A quien acierta las catorce se le manda a `ultima`, y con el curso
        entero la última lección escrita era el **día 365**, que es el de
        reserva: una página que dice que hoy no hay nada que hacer. El destino
        tiene que ser la última lección de una unidad."""
        datos = self._datos()
        n = datos["ultima"]["n"]
        d = plan.por_numero(CAL, n)
        self.assertIsNotNone(d.unidad, f"el día {n} no pertenece a ninguna unidad")
        self.assertNotEqual(d.tipo, "reserva")
        self.assertTrue((self.destino / datos["ultima"]["url"]).exists())

    def test_el_inicio_es_la_primera_leccion_de_la_unidad_y_no_una_del_medio(self):
        """Los días SIN unidad quedan fuera: las semanas 49-52 son la fase final
        y la 53 el día de reserva. Buscarlos en `inicios` es un `KeyError:
        None`, que es como se puso en rojo al escribirlas."""
        inicios = construir_sitio.inicios_de_unidad(CAL)
        mirados = 0
        for d in construir_sitio.escritas(CAL):
            if d.unidad is None:
                continue
            mirados += 1
            self.assertLessEqual(inicios[d.unidad]["n"], d.numero, d.numero)
        self.assertGreater(mirados, 300, "casi todas las lecciones son de una unidad")

    def test_el_resultado_cae_en_la_ultima_escrita_cuando_la_unidad_no_existe(self):
        """Sin el `|| D.ultima`, fallar en una unidad aún no escrita dejaba la
        pantalla de resultado sin su botón."""
        self.assertIn("(u&&D.inicios[u])||D.ultima", construir_sitio.TEST_JS)

    # ---- la página
    def test_hay_un_solo_test_y_esta_en_ruso(self):
        """Las catorce preguntas son frases rusas que hay que decir en español:
        un lector que no lee ruso no puede contestarlas. Traducir la interfaz
        alrededor dejaría un test que no se puede hacer."""
        self.assertFalse((self.destino / "es" / "test.html").exists())
        self.assertFalse((self.destino / "en" / "test.html").exists())
        self.assertNotIn('rel="alternate"', self.pagina)

    def test_el_enlace_si_esta_en_los_tres_idiomas(self):
        """Igual que la portada en español manda a una lección en ruso."""
        for carpeta, raiz in (("", "."), ("es", ".."), ("en", "..")):
            for hoja in ("index.html", "kurs.html"):
                p = self.destino.joinpath(carpeta, hoja).read_text(encoding="utf-8")
                self.assertIn(f'<a href="{raiz}/test.html">', p, f"{carpeta}/{hoja}")
                self.assertIn('class="puerta"', p, f"{carpeta}/{hoja}")

    def test_el_pie_de_todas_las_paginas_lleva_al_test(self):
        leccion = (self.destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn('<a href="../test.html">', leccion)

    def test_mientras_no_este_revisado_la_pagina_lo_avisa(self):
        """Regla 6: nada generado se publica como bueno sin el profesor."""
        if not self.preguntas.get("revisado"):
            textos = construir_sitio.cargar_textos()
            self.assertIn(html.escape(textos["ru"]["test"]["borrador"]), self.pagina)

    def test_el_boton_nace_oculto_y_lo_enciende_el_navegador(self):
        """Sin JavaScript sería un botón que no hace nada; para ese caso está el
        <noscript>, que manda a la lección 1."""
        self.assertIn('id="test-arranque" hidden', self.pagina)
        self.assertIn("arranque.hidden=false", construir_sitio.TEST_JS)
        self.assertIn("<noscript>", self.pagina)

    def test_sin_fichero_de_preguntas_el_sitio_se_construye_igual(self):
        """El test es una puerta de más, no el curso. Un sitio que no se
        construye por una puerta de más sería mucho peor."""
        otro = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(otro, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos(), preguntas={})
        pagina = (otro / "test.html").read_text(encoding="utf-8")
        self.assertNotIn("window.CURSO_TEST", pagina)
        self.assertIn("<noscript>", pagina)
        self.assertEqual(revisar_adsense.enlaces_rotos(otro), [])

    # ---- el cronómetro
    def test_el_cronometro_es_por_pregunta_y_viaja_al_navegador(self):
        """Por pregunta y no global: un reloj para todo el test solo mete
        prisa, y lo que hace falta es que no dé tiempo a buscar la respuesta en
        el diccionario. Quien lo busca queda colocado más adelante de lo que
        sabe y se pierde en la primera lección."""
        self.assertEqual(self._datos()["segundos"],
                         self.preguntas["segundos_por_pregunta"])
        self.assertGreater(self.preguntas["segundos_por_pregunta"], 0)

    def test_al_agotarse_cuenta_como_fallada_y_pasa(self):
        """`responder(-1)` es «se acabó el tiempo», y entra en `fallos` como
        cualquier otra: para colocar a alguien, lo que no sabe en treinta
        segundos no lo sabe."""
        self.assertIn("responder(-1)", construir_sitio.TEST_JS)
        self.assertIn("tarde:true", construir_sitio.TEST_JS)

    def test_se_puede_apagar_desde_el_yaml_sin_tocar_codigo(self):
        """El profesor ajusta los segundos —o los pone a 0— sin que nadie
        tenga que abrir el generador."""
        self.assertIn("if(!D.segundos)return", construir_sitio.TEST_JS)
        datos = {"preguntas": self.lista, "segundos_por_pregunta": 0}
        otro = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(otro, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos(), preguntas=datos)
        pagina = (otro / "test.html").read_text(encoding="utf-8")
        m = re.search(r"window\.CURSO_TEST=(\{.*?\});\(function", pagina, re.S)
        self.assertEqual(json.loads(m.group(1))["segundos"], 0)

    def test_el_reloj_se_para_al_contestar_y_al_terminar(self):
        """Sin pararlo, el de la pregunta anterior seguiría corriendo y
        mandaría un `responder(-1)` encima de la siguiente."""
        self.assertIn("function responder(n){\n    parar();", construir_sitio.TEST_JS)
        self.assertIn("function resultado(){\n    parar();", construir_sitio.TEST_JS)

    def test_el_test_esta_en_el_sitemap_una_sola_vez(self):
        cfg = dict(construir_sitio.cargar_config(), dominio="https://ejemplo.com")
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, construir_sitio.cargar_textos())
        mapa = (destino / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(mapa.count("/test.html</loc>"), 1)


class TestLaGuiaDeLaLeccion(unittest.TestCase):
    """Los seis pasos de los 30 minutos, visibles mientras se lee.

    Lo pidió el profesor: «que sea un aprendizaje intuitivo, colocar algo más
    guiado». Una lección es una página larga con seis apartados y sus franjas
    de minutos escritas en los títulos, y hasta ahora el alumno tenía que ir
    encontrándolos solo. Esto no añade materia: hace visible la que ya estaba.

    Los pasos salen de los PROPIOS títulos y no de una lista en el código. Una
    lista se queda vieja el día que un tipo de día use otros apartados —los de
    examen, simulacro y proyecto ya lo hacen— y el síntoma sería una guía que
    señala donde no es."""

    # La misma expresión que usa el guion, traducida: «## 3. Новое (6–16 мин)».
    FRANJA = re.compile(r"^\s*(\d+)\.\s*(.+?)\s*\((\d+)\s*[–—-]\s*(\d+)\s*мин\)\s*$")

    def test_cada_leccion_lleva_su_hueco_y_nace_oculto(self):
        """Sin JavaScript la página se queda exactamente como estaba: los seis
        títulos con sus franjas, que es la versión que vale."""
        paginas = sorted((RAIZ / "docs").glob("semana-*/dia-*.html"))
        if not paginas:
            self.skipTest("el sitio no está construido")
        for ruta in paginas[:40]:
            with self.subTest(pagina=ruta.parent.name + "/" + ruta.name):
                self.assertIn('<div id="guia" class="guia" hidden>', ruta.read_text(encoding="utf-8"))
        # y en ninguna otra página: la guía es de las lecciones
        for otra in ("index.html", "kurs.html", "test.html"):
            self.assertNotIn('id="guia"', (RAIZ / "docs" / otra).read_text(encoding="utf-8"))

    def test_los_pasos_salen_de_los_titulos_de_cada_tipo_de_dia(self):
        """Cada tipo de día tiene sus propios apartados y todos tienen que dar
        al menos tres pasos; con menos, el guion no dibuja nada y la página se
        queda como está, que es el fallo seguro."""
        vistos = {}
        for ruta in sorted((RAIZ / "curso").glob("semana-*/dia-*.md")):
            datos, cuerpo = validar.frontmatter(ruta.read_text(encoding="utf-8"))
            pasos = [m for linea in cuerpo.splitlines()
                     if linea.startswith("## ") and (m := self.FRANJA.match(linea[3:]))]
            vistos.setdefault(datos["tipo"], []).append(len(pasos))
        self.assertGreaterEqual(len(vistos), 5, f"tipos vistos: {sorted(vistos)}")
        for tipo, cuentas in sorted(vistos.items()):
            with self.subTest(tipo=tipo):
                self.assertGreaterEqual(min(cuentas), 3,
                                        f"{tipo}: algún día da menos de tres pasos")

    def test_el_tope_pegajoso_se_mide_y_no_se_escribe(self):
        """La cabecera es pegajosa a partir de 40rem, así que la guía va debajo
        de ella. Su alto lo mide el guion y lo deja en --alto-cabecera: escrito
        a mano se quedaría viejo el día que cambie el menú, y el síntoma sería
        la guía tapada —que es justo lo que ya pasó con la barra en octubre—."""
        self.assertIn("--alto-cabecera", construir_sitio.GUIA_JS)
        self.assertIn("top:var(--alto-cabecera,0px)", construir_sitio.CSS.replace(" ", ""))
        self.assertIn("GUIA_JS", (RAIZ / "scripts" / "construir_sitio.py").read_text(encoding="utf-8"))

    def test_el_guion_llega_al_navegador(self):
        js = (RAIZ / "docs" / "progreso.js").read_text(encoding="utf-8")
        self.assertIn("guia-barra", js)
        self.assertIn("--alto-cabecera", js)


class TestElNavegador(unittest.TestCase):
    """Lo único que caza un ReferenceError.

    Todo lo que este proyecto da por «comprobado en navegador» se comprobó a
    mano, una vez, y nunca más: no había ni una prueba que abriera Chromium.
    Así vivió el fallo del 2026-10-28, que es el peor que había: el test de
    unidad **no funcionaba desde el día que se publicó**. `pregunta()` leía una
    variable `preguntas` que nadie declaraba, así que al pulsar «empezar» el
    papel se escondía y en su lugar no salía nada. El lector en Python estaba
    probado, el JSON llegaba bien a la página y el HTML tenía las etiquetas
    correctas: las tres cosas que la suite miraba. Lo que faltaba era pulsar.

    `scripts/probar_navegador.js` abre las páginas, contesta los tests
    eligiendo la opción correcta **por su texto** y exige cero errores de JS.
    Elegir por posición sería repetir la cuenta del propio generador."""

    GUION = RAIZ / "scripts" / "probar_navegador.js"

    def test_las_paginas_se_usan_sin_un_solo_error_de_js(self):
        if not (RAIZ / "docs" / "index.html").exists():
            self.skipTest("el sitio no está construido")
        try:
            r = subprocess.run(["node", str(self.GUION)], cwd=RAIZ, capture_output=True,
                               text=True, timeout=300)
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            self.skipTest(f"sin navegador en este entorno: {e}")
        if "Cannot find module" in r.stderr or "Executable doesn" in r.stderr:
            self.skipTest("playwright o Chromium no están disponibles")
        paginas = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
        self.assertTrue(paginas, f"el guion no dijo nada:\n{r.stderr[-800:]}")
        for pag in paginas:
            with self.subTest(pagina=pag["pagina"]):
                self.assertEqual(pag["errores"], [], "errores de JavaScript")
                if pag.get("guia"):
                    self.assertTrue(pag["guia_avanza"],
                                    f'la guía no avanza: {pag.get("guia_recorrido")}')
                if pag["test"]:
                    self.assertEqual(pag["aciertos"], pag["test"],
                                     "no se pudieron contestar todas")
                    self.assertTrue(pag["dice_todo_bien"], pag.get("resultado"))
                    self.assertTrue(pag["papel_escondido"],
                                    "la versión en papel tenía que esconderse")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_el_guion_del_test_declara_lo_que_usa(self):
        """La guarda barata, para cuando no hay navegador: `PRUEBA_JS` no puede
        leer `preguntas` sin declararla, que es exactamente lo que pasó."""
        # Sin los comentarios: el código explica por qué NO llama a `repartir()`,
        # y un buscador de palabras acusaría a la explicación.
        js = re.sub(r"^\s*//.*$", "", construir_sitio.PRUEBA_JS, flags=re.M)
        self.assertIn("var preguntas=", js)
        self.assertLess(js.index("var preguntas="), js.index("preguntas[i]"),
                        "se usa antes de declararse")
        # `repartir()` es del test de nivel, que escoge una variante de cada
        # grupo; aquí las quince preguntas son siempre las mismas y llamarlo
        # volvería a romper el botón de «otra vez».
        self.assertNotIn("repartir()", js)


class TestLaPruebaDeUnidad(unittest.TestCase):
    """Los días `prueba` se pueden contestar, no solo leer.

    El calendario tiene 23, uno al cerrar cada unidad, con 15 preguntas y su
    clave que el profesor ya escribió y revisó. Aquí no se inventa ninguna: se
    leen de la propia lección, que es la única fuente de verdad.

    Lo que estas pruebas vigilan es lo único que haría daño de verdad: que una
    respuesta quede mal mapeada y la web le diga a alguien que acertó cuando
    falló."""

    def setUp(self):
        self.cal = plan.cargar()
        self.dias = [d for d in plan.dias(self.cal) if d.tipo == "prueba" and d.ruta.exists()]

    # ---- el analizador
    def test_las_respuestas_salen_igual_que_en_la_clave_del_profesor(self):
        """Si el analizador leyera otra letra, el test corregiría mal y nadie
        se enteraría.

        La clave se vuelve a leer aquí con una expresión regular propia y se
        compara con lo que devolvió `pruebas.leer`. **No se fija la secuencia
        literal**: la primera versión guardaba «бвбббавбгббабвв» para la
        semana 2, y el día que se repartieron las respuestas correctas de los
        quince tests —porque catorce de quince eran la б y marcar todo б
        aprobaba la unidad— se puso en rojo sin que el analizador tuviera nada
        que ver. Una prueba que fija el CONTENIDO de un fichero de datos se
        rompe cada vez que ese fichero cambia por una razón legítima, y
        entonces se afloja. Esta comprueba la relación, que es lo que importa:
        la letra de la clave y la opción marcada tienen que ser la misma
        posición, en los quince tests y no solo en uno."""
        for ruta in sorted((RAIZ / "curso").glob("semana-*/dia-6.md")):
            datos, cuerpo = validar.frontmatter(ruta.read_text(encoding="utf-8"))
            if datos.get("tipo") != "prueba":
                continue
            preguntas = pruebas.leer(cuerpo)
            self.assertIsNotNone(preguntas, ruta.parent.name)
            # la clave, leída otra vez y por otro camino
            clave = cuerpo.split("## Ответы", 1)[1]
            bloques = re.split(r"\*\*\d+\.\s*[^*]+?:\*\*", clave)[1:]
            letras = []
            for bloque in bloques:
                bloque = re.sub(r"\n(?!\n)", " ", bloque).split("\n\n")[0]
                letras += [m[1] for m in pruebas.RESPUESTA.findall(bloque)]
            self.assertEqual(len(letras), len(preguntas), ruta.parent.name)
            for i, (letra, q) in enumerate(zip(letras, preguntas), 1):
                self.assertEqual(pruebas.LETRAS[q.correcta], letra,
                                 f"{ruta.parent.name}, pregunta {i}")

    def test_la_letra_correcta_esta_repartida(self):
        """Un test donde 14 de 15 respuestas son la б) no mide nada: marcando
        todo б se saca 14/15 y se «aprueba» la unidad. Y desde que `pruebas.py`
        los hace contestables en la web, el alumno se puntúa con eso.

        Tampoco vale el reparto perfecto а-б-в-г-а-б-в-г, que fue la primera
        corrección: equilibrado en el recuento y trivial de aprender. Por eso
        aquí se exige además que no haya tres iguales seguidos ni una escalera
        ascendente completa.

        Y se recorren los TRES tipos que tienen preguntas con clave, no solo
        los tests de unidad. La corrección de 2026-10-27 arregló los quince
        `prueba` y dejó fuera los mini-tests de repaso —que son contestables en
        la web desde el 28— y los dos exámenes de nivel. Medido entonces: 23 de
        los 23 mini-tests legibles estaban mal, uno con 14 de 15 respuestas en
        la б), y el examen de A1 tenía 27 de 45, que es exactamente el 60 % con
        el que se aprueba el nivel: marcando todo б se pasaba a A2 sin saber
        nada. Los días de la fase final no tienen unidad, así que esto recorre
        el calendario y no un glob de `dia-6.md`."""
        dias = [d for d in plan.dias(plan.cargar())
                if d.tipo in ("prueba", "repaso", "examen") and d.ruta.exists()]
        self.assertGreaterEqual(len(dias), 38)
        mirados = 0
        for d in dias:
            preguntas = pruebas.de_la_leccion(d.ruta)
            if not preguntas:
                continue    # los repasos que piden escribir la forma, no elegir
            mirados += 1
            donde = f"{d.ruta.parent.name}/{d.ruta.stem} ({d.tipo})"
            idx = [q.correcta for q in preguntas]
            veces = Counter(idx)
            self.assertLessEqual(max(veces.values()), len(idx) * 0.45,
                                 f"{donde}: la letra más repetida se lleva "
                                 f"{max(veces.values())} de {len(idx)}")
            self.assertFalse(any(idx[i] == idx[i+1] == idx[i+2] for i in range(len(idx)-2)),
                             f"{donde}: tres respuestas seguidas con la misma letra")
            self.assertFalse(all((idx[i]+1) % 4 == idx[i+1] for i in range(len(idx)-1)),
                             f"{donde}: la secuencia es el ciclo а-б-в-г")
            # Y ninguna escalera de tres —абв o вба seguidas—, que es el
            # reparto que más se cuela porque en la clave, leída número a
            # número, no se ve.
            #
            # Solo donde los ítems tienen TRES opciones, y eso no es para que
            # la prueba pase: con tres, абв son las tres letras en orden, o sea
            # un patrón completo y visible; con cuatro son tres de cuatro y no
            # predicen la г). Medido: trece de los veintitrés tests de unidad
            # —que son de cuatro opciones— tienen una, que es más o menos lo
            # que da el azar en quince ítems, y reordenarlos no ganaría nada.
            if all(len(q.opciones) == 3 for q in preguntas):
                escaleras = [i + 1 for i in range(len(idx) - 2)
                             if idx[i:i+3] in ([0, 1, 2], [2, 1, 0])]
                self.assertFalse(escaleras,
                                 f"{donde}: escalera de tres letras en el ítem "
                                 f"{escaleras[:1]}")
        self.assertGreaterEqual(mirados, 38,
                                "se están mirando menos días de los que tienen clave")

    def test_el_examen_final_repite_los_cuarenta_del_examen_de_a1(self):
        """El examen de A1 (нед. 22, день 6) acaba prometiendo que dentro de un
        año se pasará el MISMO examen otra vez, y que «la diferencia entre las
        dos hojas es la única nota que significa algo». El examen final cumple
        esa promesa: sus ítems 1-40 son los 40 del bloque 1 de aquél, con las
        mismas opciones en el mismo orden y la misma respuesta.

        Hay que fijarlo porque se rompe en silencio: el día que alguien
        reparta las letras de uno de los dos y no del otro, las dos hojas
        dejan de poder compararse y las dos lecciones siguen diciendo que sí.
        Pasó de verdad el 2026-10-28 —el reparto del examen de A1— y por eso
        el final se escribió DESPUÉS y copiando."""
        a1 = validar.frontmatter(
            (RAIZ / "curso" / "semana-22" / "dia-6.md").read_text(encoding="utf-8"))[1]
        fin = validar.frontmatter(
            (RAIZ / "curso" / "semana-52" / "dia-6.md").read_text(encoding="utf-8"))[1]
        qa, qb = pruebas.leer_examen(a1), pruebas.leer_examen(fin)
        self.assertIsNotNone(qa, "el examen de A1 dejó de poder leerse")
        self.assertIsNotNone(qb, "el examen final dejó de poder leerse")
        self.assertGreaterEqual(len(qa), 40)
        self.assertEqual(len(qb), 60, "el examen final son 60 ítems")
        for i in range(40):
            with self.subTest(item=i + 1):
                self.assertEqual(qa[i].enunciado, qb[i].enunciado)
                self.assertEqual(qa[i].opciones, qb[i].opciones)
                self.assertEqual(qa[i].correcta, qb[i].correcta)

    def test_los_minitests_de_repaso_se_leen(self):
        """El Мини-тест del sábado de repaso tiene la MISMA forma que un test de
        unidad —enunciado, tres opciones, clave— y se quedó fuera cuando los
        tests de unidad se hicieron contestables (2026-10-27), porque sus
        opciones van detrás de una flecha en la misma línea y su clave dice
        «(день N)» en vez de «(нед. N, день N)». El resultado era una casilla
        para escribir donde deberían salir tres botones, y así lo vio el
        profesor usando el sitio."""
        # No sólo los sábados: la unidad 11 (el cierre de A1) tiene cinco días
        # de repaso entre semana, y el de la captura del profesor era uno de
        # ellos (semana 21, día 1). Por eso se recorren TODOS los días de tipo
        # repaso y no los `dia-6.md`.
        repasos = [r for r in sorted((RAIZ / "curso").glob("semana-*/dia-*.md"))
                   if validar.frontmatter(r.read_text(encoding="utf-8"))[0].get("tipo") == "repaso"]
        self.assertGreaterEqual(len(repasos), 23)
        sin_leer = {r.parent.name + "/" + r.stem for r in repasos
                    if not pruebas.de_la_leccion(r)}
        # No se fija cuántos se leen —ese número sube con cada unidad nueva y
        # la prueba se rompería sola—, sino CUÁLES no. Estos cuatro no son de
        # opción múltiple: piden escribir la forma del verbo, así que sus
        # casillas son lo correcto y `leer_minitest` devuelve None. Si mañana
        # aparece otro en esta lista, es que un mini-test de opción múltiple
        # dejó de leerse, y eso sí hay que mirarlo.
        self.assertEqual(sin_leer, {"semana-09/dia-6", "semana-29/dia-6",
                                    "semana-31/dia-6", "semana-33/dia-6"},
                         "cambió qué mini-tests no se pueden leer")

    def test_un_minitest_de_produccion_no_se_convierte(self):
        """La semana 33 pide escribir las formas del futuro, sin opciones. Ahí
        `leer_minitest` tiene que devolver None: inventarle opciones sería
        corregir lo que nadie eligió."""
        ruta = RAIZ / "curso" / "semana-33" / "dia-6.md"
        self.assertIsNone(pruebas.de_la_leccion(ruta))

    def test_la_clave_del_minitest_casa_con_las_opciones(self):
        """Se vuelve a leer la clave con una expresión propia y se compara con
        lo que devolvió `leer_minitest`: lo que se comprueba es la RELACIÓN, no
        el contenido de ningún fichero, que es la lección del 2026-10-27."""
        letras = "абвгд"
        clave_re = re.compile(r"\*\*Мини-тест:?\*\*(.*?)(?=\n\n|\Z)", re.S)
        suelta = re.compile(r"\b(\d+)\s*[—–-]?\s*\*{0,2}([абвгд])\*{0,2}(?!\w)")
        vistos = 0
        for ruta in sorted((RAIZ / "curso").glob("semana-*/dia-*.md")):
            datos, cuerpo = validar.frontmatter(ruta.read_text(encoding="utf-8"))
            if datos.get("tipo") != "repaso":
                continue
            preguntas = pruebas.leer_minitest(cuerpo, semana=datos["semana"])
            if not preguntas:
                continue
            vistos += 1
            bruto = clave_re.search(cuerpo)
            esperado = [letras.index(l) for _, l in suelta.findall(" ".join(bruto.group(1).split()))]
            self.assertEqual([q.correcta for q in preguntas], esperado, ruta.parent.name)
            for q in preguntas:
                self.assertIn(q.correcta, range(len(q.opciones)), q.enunciado)
                self.assertEqual(len(set(q.opciones)), len(q.opciones),
                                 f"dos opciones iguales: {q.enunciado}")
                self.assertTrue(q.enunciado and not q.enunciado.endswith("→"), q.enunciado)
        # Lo que se comprueba es la RELACIÓN entre la clave y las opciones, no
        # cuántos hay: ese número crece con cada unidad.
        self.assertGreaterEqual(vistos, 19)

    def test_una_clave_de_minitest_que_no_cuadra_lo_deja_como_esta(self):
        """Fallo seguro: si sobra una respuesta, esa página se queda con sus
        casillas en vez de corregir mal.

        La avería se DERIVA del fichero y no se escribe a mano: la primera
        versión rompía la clave con un `.replace("**Мини-тест:** 1 б", …)`, y el
        día que se repartieron las letras de los mini-tests —porque veintitrés
        de veintitrés estaban desequilibrados— ese `replace` se quedó en nada y
        la prueba comprobaba un fichero intacto. Es el mismo error que ya se
        corrigió en `test_una_clave_que_no_cuadra_no_genera_test`."""
        ruta = RAIZ / "curso" / "semana-05" / "dia-6.md"
        datos, cuerpo = validar.frontmatter(ruta.read_text(encoding="utf-8"))
        self.assertIsNotNone(pruebas.leer_minitest(cuerpo, semana=5))
        marca = pruebas.CLAVE_MINI.search(cuerpo)
        self.assertIsNotNone(marca, "la clave del mini-test cambió de forma")
        # una respuesta de más delante de la primera: sobra una y no se lee
        primera = pruebas.RESPUESTA_MINI.search(marca.group(1))
        self.assertIsNotNone(primera)
        corte = marca.start(1) + primera.start()
        roto = cuerpo[:corte] + "0 а · " + cuerpo[corte:]
        self.assertNotEqual(roto, cuerpo)
        self.assertIsNone(pruebas.leer_minitest(roto, semana=5))

    def test_las_siete_pruebas_escritas_se_leen(self):
        """Dos no se leían al principio: en la unidad 4 una opción es una
        transcripción fonética con su propio «·» dentro, y en la unidad 5 las
        opciones se parten entre dos renglones. Por eso se corta por el
        marcador «а)» y no por el punto."""
        for d in self.dias:
            with self.subTest(unidad=d.unidad):
                self.assertIsNotNone(pruebas.de_la_leccion(d.ruta),
                                     f"la unidad {d.unidad} dejó de poder leerse")

    def test_la_respuesta_correcta_esta_entre_las_opciones(self):
        for d in self.dias:
            for q in pruebas.de_la_leccion(d.ruta):
                self.assertIn(q.correcta, range(len(q.opciones)), f"unidad {d.unidad}")
                self.assertGreaterEqual(len(q.opciones), 2, q.enunciado)
                self.assertEqual(len(set(q.opciones)), len(q.opciones),
                                 f"dos opciones iguales: {q.enunciado}")

    def test_una_clave_que_no_cuadra_no_genera_test(self):
        """El fallo seguro: antes que corregir mal, no ofrecer el test.

        La avería se DERIVA del fichero, no se escribe a mano. La primera
        versión fijaba las letras de la semana 2 («5 б … · 6 а», «1. Лексика:
        1 б») y el día que se repartieron las respuestas correctas de los
        quince tests esas cadenas dejaron de existir: los dos `.replace()` se
        quedaron en nada y el test comprobaba un fichero intacto. Se puso en
        rojo, que es lo que había que hacer, pero por entonces ya no medía lo
        que dice. Por eso cada paso exige además que la avería se haya
        aplicado de verdad."""
        bueno = (RAIZ / "curso" / "semana-02" / "dia-6.md").read_text(encoding="utf-8")
        _, cuerpo = validar.frontmatter(bueno)
        self.assertIsNotNone(pruebas.leer(cuerpo))

        clave = cuerpo.split("## Ответы", 1)[1]
        respuestas = pruebas.RESPUESTA.findall(clave)
        self.assertGreaterEqual(len(respuestas), 2)

        # una respuesta de menos en el primer bloque
        ultima = pruebas.RESPUESTA.search(clave, clave.index(f"{respuestas[-1][0]} "))
        primeras = list(pruebas.RESPUESTA.finditer(clave))
        quitar = primeras[len(respuestas) // 3 - 1]          # la última del bloque 1
        roto = cuerpo.replace(quitar.group(0), "", 1)
        self.assertNotEqual(roto, cuerpo, "la avería no se aplicó")
        self.assertIsNone(pruebas.leer(roto))

        # una letra que no está entre las opciones
        uno = primeras[0]
        roto = cuerpo.replace(uno.group(0), uno.group(0).replace(uno.group(2), "д", 1), 1)
        self.assertNotEqual(roto, cuerpo, "la avería no se aplicó")
        self.assertIsNone(pruebas.leer(roto))

        # y sin clave no hay test
        self.assertIsNone(pruebas.leer(cuerpo.split("## Ответы")[0]))

    # ---- la página
    def test_la_pagina_esconde_el_papel_y_ofrece_el_test(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        prueba = (destino / "semana-02" / "dia-6.html").read_text(encoding="utf-8")
        for marca in ('id="prueba"', 'id="prueba-papel"', 'id="prueba-clave"',
                      'id="prueba-empezar"', "window.CURSO_PRUEBA"):
            self.assertIn(marca, prueba, marca)
        # Sin JavaScript la página se queda como estaba: las preguntas siguen
        # en el HTML y es el guion el que las esconde.
        self.assertIn("De nada", prueba)
        self.assertIn("papel.hidden=true", construir_sitio.PRUEBA_JS)

        # y una lección normal no lleva nada de esto
        normal = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertNotIn("window.CURSO_PRUEBA", normal)
        self.assertNotIn('id="prueba"', normal)

    def test_los_enlaces_del_resultado_llevan_a_lecciones_que_existen(self):
        """Van dentro del JSON de un <script>, así que el revisor de enlaces
        rotos NO los mira: desde que salta los scripts, hay que comprobarlos
        aquí o no los comprueba nadie."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        total = 0
        for d in self.dias:
            pagina = (destino / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html").read_text(encoding="utf-8")
            m = re.search(r"window\.CURSO_PRUEBA=(\{.*?\});\(function", pagina, re.S)
            self.assertIsNotNone(m, f"unidad {d.unidad}")
            for q in json.loads(m.group(1))["preguntas"]:
                if "url" in q:
                    total += 1
                    destino_q = (destino / f"semana-{d.semana:02d}" / q["url"]).resolve()
                    self.assertTrue(destino_q.exists(), f"unidad {d.unidad}: {q['url']}")
        self.assertGreater(total, 50, "la clave dice de qué lección sale cada respuesta")


class TestLoQueHaceFaltaYElDele(unittest.TestCase):
    """Los dos apartados de «О курсе» y compartir desde la portada, del
    2026-10-29.

    Se leen de `docs/` y no se construye el sitio otra vez: `docs/` está
    versionado y `test_docs_esta_al_dia` ya garantiza que corresponde a los
    fuentes, así que construirlo aquí serían 17 MB más por método en la clase
    más cara de la suite."""

    def setUp(self):
        self.cfg = construir_sitio.cargar_config()
        self.textos = construir_sitio.cargar_textos()
        self.idiomas = self.textos["idiomas"]

    def _pagina(self, rel):
        return (RAIZ / "docs" / rel).read_text(encoding="utf-8")

    # ---- el material que hace falta ----

    def test_el_material_sale_antes_de_empezar_y_en_los_tres_idiomas(self):
        """Contado sobre las 365 lecciones el 2026-10-29: 295 piden tarjetas,
        187 escribir a mano y 77 grabarse. O sea que el curso ya exigía
        material desde la lección 1 y no se avisaba en ninguna parte."""
        for codigo, rel in (("ru", "o-kurse.html"), ("es", "es/o-kurse.html"),
                            ("en", "en/o-kurse.html")):
            s = self.textos[codigo]["sobre"]
            pag = self._pagina(rel)
            self.assertIn(html.escape(s["falta"]), pag, codigo)
            self.assertEqual(len(s["falta_lista"]), 3, codigo)
            for punto in s["falta_lista"]:
                # El punto entero, que lleva <strong> dentro: va sin escapar a
                # propósito, así que si alguien lo pasara por html.escape se
                # vería el `<strong>` literal en la página y esto se pone rojo.
                self.assertIn(punto, pag, (codigo, punto[:40]))
            self.assertIn(html.escape(s["falta_no"]), pag, codigo)

    def test_el_material_que_hace_falta_nombra_lo_que_el_curso_pide(self):
        """Las tres cosas no son una opinión: salen de contar las lecciones.
        Y la tercera dice que la baraja YA ESTÁ HECHA, que es lo que la
        convierte en un enlace y no en un gasto."""
        lista = " ".join(self.textos["ru"]["sobre"]["falta_lista"]).lower()
        for pide in ("тетрад", "диктофон", "карточк"):
            self.assertIn(pide, lista, pide)
        self.assertIn("3001", lista, "la baraja ya hecha es lo que evita el gasto")
        # Y lo que NO hace falta, que es la mitad del valor de la sección.
        no = self.textos["ru"]["sobre"]["falta_no"].lower()
        for sobra in ("учебник", "словар"):
            self.assertIn(sobra, no, sobra)

    # ---- el DELE ----

    def test_el_dele_sale_en_los_tres_idiomas_con_sus_cuatro_puntos(self):
        for codigo, rel in (("ru", "o-kurse.html"), ("es", "es/o-kurse.html"),
                            ("en", "en/o-kurse.html")):
            s = self.textos[codigo]["sobre"]
            pag = self._pagina(rel)
            self.assertIn(html.escape(s["dele"]), pag, codigo)
            self.assertEqual(len(s["dele_lista"]), 4, codigo)
            for punto in s["dele_lista"]:
                self.assertIn(punto, pag, (codigo, punto[:40]))
            self.assertIn(html.escape(s["dele_examen"]), pag, codigo)
            self.assertIn(html.escape(s["dele_aviso"]), pag, codigo)

    def test_la_estructura_del_examen_es_la_que_el_programa_verifico(self):
        """Los minutos no se escriben de memoria: están en
        `alineacion-mcer-pcic.md` §5, verificados el 2026-10-26 contra fuentes
        que citan la guía oficial de 2020, y las semanas 45-52 del curso se
        construyeron sobre ellos.

        Lo que esta prueba evita es que la página y el programa se separen: si
        alguien corrige el documento, el apartado público tiene que seguirlo, y
        al revés. Es la deriva que este proyecto sufre una y otra vez."""
        doc = (RAIZ / "programa" / "alineacion-mcer-pcic.md").read_text(encoding="utf-8")
        seccion = doc[doc.index("## 5."):doc.index("## 6.")]
        for codigo in ("ru", "es", "en"):
            texto = self.textos[codigo]["sobre"]["dele_examen"]
            for minutos in ("60", "40", "45", "12"):
                self.assertIn(minutos, texto, (codigo, minutos))
                self.assertIn(minutos, seccion, f"el programa ya no dice {minutos}")
            # El 60 % por grupo, que es la regla que de verdad decide un apto.
            self.assertIn("60", seccion)

    def test_el_dele_no_se_atribuye_el_cervantes(self):
        """La decisión del 2026-10-27: el sitio habla del EXAMEN, que es un
        hecho, y nunca de una autoría prestada. Se rechazó escribir
        «elaborado por profesores del Cervantes» porque nada en este
        repositorio lo sostiene, y porque tergiversar credenciales es causa de
        rechazo de AdSense con nombre propio."""
        PRESTADA = re.compile(
            r"(profesor\w*|elaborad\w*|cread\w*|preparad\w*|авторы?|составлен\w*)"
            r"[^.]{0,40}(Cervantes|Сервантес)", re.I)
        for codigo in ("ru", "es", "en"):
            s = self.textos[codigo]["sobre"]
            for clave in ("dele_texto", "dele_examen", "dele_aviso"):
                self.assertIsNone(PRESTADA.search(s[clave]), (codigo, clave))
            for punto in s["dele_lista"]:
                self.assertIsNone(PRESTADA.search(punto), (codigo, punto[:40]))

    def test_el_dele_no_trae_precio_ni_fechas(self):
        """Regla 7. La tasa, las fechas y los centros cambian cada año, así que
        no se escriben: se manda a la fuente oficial. Es lo mismo que las
        lecciones S50D7 y S52D7, que llevan `[VERIFICAR]` por esto.

        Un precio viejo en la página es peor que ninguno: el lector cuenta con
        él y se lleva la sorpresa al inscribirse."""
        for codigo in ("ru", "es", "en"):
            s = self.textos[codigo]["sobre"]
            todo = " ".join([s["dele_texto"], s["dele_examen"], s["dele_aviso"]]
                            + list(s["dele_lista"]))
            for moneda in ("€", "EUR", "USD", "руб", "$"):
                self.assertNotIn(moneda, todo, (codigo, moneda))
            # Ningún año: una convocatoria con año se queda vieja en meses.
            self.assertIsNone(re.search(r"\b20[0-9]{2}\b", todo), codigo)
            # Y el aviso manda a la fuente, que es lo que sostiene el apartado.
            self.assertIn("examenes.cervantes.es", s["dele_aviso"], codigo)

    # ---- compartir el curso, desde la portada ----

    def test_la_portada_tambien_se_puede_compartir(self):
        """Los botones estaban al pie de las 365 lecciones y no en la portada,
        que es justo la página que alguien manda para recomendar el curso. La
        regla del 2026-10-27 —«se comparte lo que ya has leído»— era correcta
        para las lecciones y dejó sin mirar el caso que más trae gente."""
        for codigo, rel in (("ru", "index.html"), ("es", "es/index.html"),
                            ("en", "en/index.html")):
            pag = self._pagina(rel)
            self.assertIn('class="compartir"', pag, codigo)
            self.assertIn('id="copiar-enlace"', pag, codigo)
            # Una sola vez: dos bloques en la misma página duplicarían el id y
            # el botón de copiar dejaría de funcionar en uno de los dos.
            self.assertEqual(pag.count('id="copiar-enlace"'), 1, codigo)

    def test_el_rotulo_de_la_portada_dice_curso_y_no_leccion(self):
        """El rótulo de la lección dice «esta lección» y en la portada sería
        falso: lo que se manda desde ahí es el curso. Un rótulo equivocado no
        rompe nada, y por eso hay que escribirlo."""
        for codigo, rel in (("ru", "index.html"), ("es", "es/index.html"),
                            ("en", "en/index.html")):
            c = self.textos[codigo]["compartir"]
            pag = self._pagina(rel)
            self.assertIn(html.escape(c["titulo_curso"]), pag, codigo)
            self.assertNotIn(html.escape(c["titulo"]), pag, codigo)

    def test_compartir_la_portada_enlaza_a_la_portada_de_ese_idioma(self):
        """La SEXTA vez que esta suite mira una ruta por idioma, y por el mismo
        motivo que las cinco anteriores —el conmutador de idioma, las tarjetas
        del mapa, los destinos del probador, las fuentes y los iconos—: una URL
        escrita sin tener en cuenta en qué carpeta está la página.

        Aquí el fallo sería mudo y caro: el botón de compartir del curso en
        inglés mandaría a la portada rusa."""
        for codigo, rel in (("ru", "index.html"), ("es", "es/index.html"),
                            ("en", "en/index.html")):
            esperada = construir_sitio.canonica_de(self.cfg, self.idiomas, codigo,
                                                   "index.html")
            self.assertTrue(esperada, "hace falta dominio configurado")
            pag = self._pagina(rel)
            self.assertIn(f'data-url="{html.escape(esperada)}"', pag, codigo)
            self.assertIn(urllib.parse.quote(esperada, safe=""), pag, codigo)

    def test_la_canonica_se_calcula_en_un_solo_sitio(self):
        """`canonica_de` tiene que dar lo MISMO que el `<link rel="canonical">`
        de la página construida. Prueba la relación y no el texto: si alguien
        vuelve a rearmar la URL a mano en un tercer sitio, las dos cuentas se
        separan y esto lo caza.

        La lección se la rearmaba con `cfg['dominio'] + "/semana-.."`, que
        funcionaba por una coincidencia —existen solo en ruso y el ruso va en
        la raíz—."""
        casos = [(None, "semana-01/dia-1.html", "semana-01/dia-1.html"),
                 ("ru", "index.html", "index.html"),
                 ("es", "o-kurse.html", "es/o-kurse.html"),
                 ("en", "index.html", "en/index.html")]
        for idioma, pagina_id, rel in casos:
            esperada = construir_sitio.canonica_de(self.cfg, self.idiomas, idioma, pagina_id)
            pag = self._pagina(rel)
            self.assertIn(f'<link rel="canonical" href="{html.escape(esperada)}">', pag,
                          (idioma, pagina_id))

    def test_sin_dominio_no_hay_canonica_ni_botones(self):
        """Un enlace para compartir que apunta a `file:///` no le sirve a
        nadie, y un `canonical` sin dominio sería una URL relativa declarada
        como absoluta."""
        sin = dict(self.cfg, dominio="")
        self.assertEqual(
            construir_sitio.canonica_de(sin, self.idiomas, "ru", "index.html"), "")
        self.assertEqual(
            construir_sitio.canonica_de(sin, self.idiomas, None, "x.html"), "")
        self.assertEqual(construir_sitio._compartir(self.textos["ru"], sin, ""), "")

if __name__ == "__main__":
    unittest.main()


class TestLasImagenesDelVocabulario(unittest.TestCase):
    """`generar_imagenes.py`: dibuja los sustantivos del vocabulario.

    Las 976 entradas no se pueden dibujar: 505 son saludos, adjetivos y
    palabras funcionales —«hola», «muy», «mi/mis», «mayor»— y de las que
    llevan artículo hay que quitar los abstractos. Lo que estas pruebas fijan
    es ese filtro y la llave de la cache, que es donde esto cuesta dinero."""

    def test_la_variante_americana_no_se_pega_a_la_de_espana(self):
        """El 🌎 separa las dos formas: «la carta 🌎 el menú». Quitándolo sin
        partir salía «la carta el menú», que no es ninguna palabra y se habría
        pagado un dibujo de ella. Se queda la PRIMERA, que por la regla 8 es la
        más extendida y la que el curso enseña."""
        self.assertEqual("la carta", generar_imagenes.limpiar("la **car**ta 🌎 el me**nú**"))
        self.assertEqual("el zumo", generar_imagenes.limpiar("el zumo 🌎 el jugo"))
        # Y las otras dos formas de traer variantes siguen funcionando.
        self.assertEqual("el sobrino", generar_imagenes.limpiar("el so**bri**no / la so**bri**na"))
        self.assertEqual("el marido", generar_imagenes.limpiar("el ma**ri**do"))

    def test_solo_se_dibuja_lo_que_tiene_dibujo(self):
        """Sin artículo no es un sustantivo, y un abstracto no se dibuja sin
        mentir. Un dibujo ahí sería decoración que roba sitio en 30 minutos."""
        for si in ("la manzana", "el perro", "la casa", "los zapatos"):
            self.assertTrue(generar_imagenes.es_dibujable(si), si)
        for no in ("hola", "muy", "gracias", "mayor", "¿Y tú?",   # sin artículo
                   "el IVA", "la fianza", "el huso horario",       # trámites
                   "la tilde", "el patronímico", "la regla",       # gramática
                   "la Península", "el Día del Padre"):            # sitios reales
            self.assertFalse(generar_imagenes.es_dibujable(no), no)

    def test_ningun_estilo_deja_escribir_texto_en_la_imagen(self):
        """Los modelos escriben con faltas, y un dibujo de «la mesa» con «MEZA»
        encima le enseña al alumno la falta. No es una preferencia: es lo único
        del estilo que no se puede aflojar."""
        for nombre, estilo in generar_imagenes.ESTILOS.items():
            self.assertIn(generar_imagenes.SIN_TEXTO, estilo, nombre)

    def test_cambiar_de_estilo_es_otro_archivo(self):
        """Si no, probar un estilo pisaría el anterior y no se podrían
        comparar —y el índice mezclaría dos—. Es lo mismo que la voz del audio."""
        nombres = {generar_imagenes.nombre_de("la manzana", e)
                   for e in generar_imagenes.ESTILOS}
        self.assertEqual(len(nombres), len(generar_imagenes.ESTILOS))
        # Y la misma palabra con el mismo estilo es SIEMPRE el mismo archivo:
        # eso es lo que hace que no se pague dos veces.
        self.assertEqual(generar_imagenes.nombre_de("la manzana"),
                         generar_imagenes.nombre_de("la manzana"))

    def test_la_muestra_no_juzga_el_estilo_con_palabras_dificiles(self):
        """«El compadre» o «el centro comercial» salen mal por el modelo y no
        por el estilo. Una muestra con ellas haría confundir «no entendió la
        palabra» con «no me gusta el dibujo», que es lo que se decide."""
        palabras = generar_imagenes.todas_las_palabras(plan.cargar())
        muestra = generar_imagenes.muestra_de(palabras, 6)
        self.assertEqual(6, len(muestra))
        for w in muestra:
            nucleo = generar_imagenes.ARTICULO.sub("", w)
            self.assertEqual(1, len(nucleo.split()), f"«{w}» tiene más de una palabra")

    def test_un_archivo_vacio_no_cuenta_como_dibujado(self):
        """Una descarga cortada dejaría un webp de cero bytes que el sitio
        serviría como bueno. Misma guarda que en el audio."""
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = pathlib.Path(tmp)
            (carpeta / generar_imagenes.nombre_de("la manzana")).write_bytes(b"")

            self.assertEqual(["la manzana"], generar_imagenes.faltan(["la manzana"], carpeta))
            self.assertEqual(0, generar_imagenes.escribir_indice(["la manzana"], carpeta))

            indice = json.loads((carpeta / generar_imagenes.INDICE).read_text(encoding="utf-8"))
            self.assertEqual({}, indice, "una imagen vacía no puede entrar en el índice")


class TestLosDibujosEnLaLeccion(unittest.TestCase):
    """El dibujo del sustantivo, delante de la palabra, en la tabla del día.

    Espeja al audio: el índice se lee de `docs/img/` y no de una lista en el
    código, así que el sitio se construye igual con dibujos y sin ellos."""

    CUERPO = """## Словарь дня

| Español | Русский | Пример |
|---|---|---|
| el ma**ri**do | муж | Su marido es médico. |
| la **car**ta 🌎 el me**nú** | меню | ¿Nos trae la carta? |
| ma**yor** | старший | Mi hermano mayor. |

## Ответы

| Español | Русский |
|---|---|
| el ma**ri**do | aquí no |
"""
    INDICE = {"el marido": "AAA.webp", "la carta": "BBB.webp"}

    def _puesto(self):
        return construir_sitio._dibujos_en_el_vocabulario(
            construir_sitio.md(self.CUERPO), self.INDICE, "..")

    def test_el_dibujo_va_en_la_palabra_que_le_toca(self):
        salida = self._puesto()
        self.assertEqual(2, salida.count('class="dibujo"'))
        # Solo las filas del vocabulario: «el marido» sale también en la tabla
        # de Ответы, y mirando el documento entero esa otra pisaba a esta.
        vocabulario = salida.split("Ответы")[0]
        filas = {re.sub(r"<[^>]+>", "", tr.split("</td>")[0]).strip():
                 'class="dibujo"' in tr
                 for tr in re.findall(r"<tr>(.*?)</tr>", vocabulario, re.S)}
        self.assertTrue(filas["el marido"])
        self.assertFalse(filas["mayor"], "«mayor» no lleva artículo: no se dibuja")

    def test_la_variante_americana_casa_con_su_dibujo(self):
        """«la carta 🌎 el menú» tiene que encontrar la entrada «la carta».

        Es lo que obliga a que el generador y el sitio limpien la celda con la
        MISMA función: con dos copias de esa regla, el día que una cambie los
        dibujos dejarían de aparecer sin que nada falle."""
        self.assertIn("BBB.webp", self._puesto())

    def test_solo_la_tabla_del_vocabulario_y_solo_su_primera_columna(self):
        """En las de fonética la primera columna es una letra y en las de
        conjugación una forma verbal: un dibujo ahí no enseña nada. Y en la
        columna de ejemplo sobraría, porque la palabra ya tiene el suyo."""
        salida = self._puesto()
        self.assertNotIn('class="dibujo"', salida.split("Ответы")[1])
        primera_fila = salida.split("Su marido")[1].split("</tr>")[0]
        self.assertNotIn('class="dibujo"', primera_fila)

    def test_sin_indice_la_leccion_sale_igual_que_siempre(self):
        """Las imágenes se generan por tandas: «algunas sí y otras no» es el
        estado normal, y ninguna página puede romperse por eso."""
        html_ = construir_sitio.md(self.CUERPO)
        self.assertEqual(html_, construir_sitio._dibujos_en_el_vocabulario(html_, {}, ".."))

    def test_el_dibujo_no_se_lee_dos_veces_en_voz_alta(self):
        """El `alt` va vacío a propósito: la palabra está al lado y su
        traducción en la columna siguiente, así que un lector de pantalla que
        leyera el dibujo diría lo mismo dos veces."""
        self.assertIn('alt=""', self._puesto())
        self.assertNotIn('alt="el marido"', self._puesto())

    def test_el_boton_del_audio_en_la_celda_no_tapa_la_palabra(self):
        """El camino REAL: `_botones_de_audio` corre antes y mete un «▶» en la
        celda. Quitando solo las etiquetas, el texto salía «▶el marido» y no
        casaba con nada: las 100 lecciones se construyeron sin un solo dibujo
        mientras la prueba de al lado seguía en verde, porque su HTML no tenía
        botones. Por eso esta prueba los pone."""
        con_audio = construir_sitio._botones_de_audio(
            construir_sitio.md(self.CUERPO), {"el marido": "x.mp3"}, "..")
        self.assertIn("▶", con_audio, "el montaje de la prueba tiene que traer el botón")

        salida = construir_sitio._dibujos_en_el_vocabulario(con_audio, self.INDICE, "..")
        self.assertIn("AAA.webp", salida, "el ▶ del audio tapó la palabra")

    def test_el_indice_se_lee_del_disco_y_aguanta_que_no_esté(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({}, construir_sitio.indice_de_imagenes(pathlib.Path(tmp)))


class TestLaBarajaDeTarjetas(unittest.TestCase):
    """La baraja de Anki: `exportar_apkg.py` y su bloque de descarga.

    El curso está construido sobre las tarjetas y no era un añadido: 92 de las
    100 lecciones empiezan con «Карточки: 10 слов» y 87 cierran pidiendo que se
    añadan 5 palabras a la baraja. Lo que faltaba era la baraja."""

    def test_el_curso_de_verdad_pide_tarjetas(self):
        """Si un día dejara de pedirlas, la baraja sobraría y habría que
        quitarla en vez de mantenerla. Por eso el número se fija aquí."""
        calienta = pide = 0
        for d in plan.dias(plan.cargar()):
            if not d.ruta.exists():
                continue
            texto = d.ruta.read_text(encoding="utf-8")
            calienta += "арточк" in texto.split("## 2.")[0]
            pide += "колод" in texto
        self.assertGreaterEqual(calienta, 80, "las lecciones ya no empiezan con tarjetas")
        self.assertGreaterEqual(pide, 80, "las lecciones ya no mandan añadir a la baraja")

    def test_los_identificadores_son_fijos(self):
        """Anki reconoce baraja, modelo y nota por su id. Con ids al azar,
        volver a importar no actualiza la baraja del alumno: le crea otra al
        lado y pierde meses de repasos. Es el único fallo de este guion que no
        se vería hasta meses después y en el ordenador de otro."""
        self.assertEqual(exportar_apkg._id("Юнит 03"), exportar_apkg._id("Юнит 03"))
        self.assertNotEqual(exportar_apkg._id("Юнит 03"), exportar_apkg._id("Юнит 04"))

    def test_la_tarjeta_del_dibujo_solo_existe_si_hay_dibujo(self):
        """Va envuelta en {{#Imagen}}…{{/Imagen}}: sin eso, las 600 palabras
        sin dibujo tendrían una tarjeta con el anverso en blanco, imposible de
        contestar."""
        dibujo = next(p for p in exportar_apkg.PLANTILLAS if "рисунок" in p["name"])
        self.assertIn("{{#Imagen}}", dibujo["qfmt"])
        self.assertIn("{{/Imagen}}", dibujo["qfmt"])

    def test_el_bloque_sale_de_lo_que_hay_en_disco(self):
        """Sin manifiesto no hay bloque: un botón de descarga que lleva a un
        404 es peor que no ofrecer la baraja."""
        textos = construir_sitio.cargar_textos()["ru"]
        with tempfile.TemporaryDirectory() as tmp:
            vacio = pathlib.Path(tmp)
            self.assertEqual("", construir_sitio._bloque_de_la_baraja(textos, vacio, "."))

            # Con manifiesto pero sin el archivo, tampoco: el manifiesto puede
            # haber sobrevivido a un borrado del .apkg.
            (vacio / "vocabulario").mkdir()
            (vacio / "vocabulario" / construir_sitio.MANIFIESTO_BARAJA).write_text(
                json.dumps({"archivo": "x.apkg", "bytes": 1_000_000, "palabras": 10,
                            "con_voz": 9, "con_dibujo": 3}), encoding="utf-8")
            self.assertEqual("", construir_sitio._bloque_de_la_baraja(textos, vacio, "."))

            (vacio / "vocabulario" / "x.apkg").touch()
            bloque = construir_sitio._bloque_de_la_baraja(textos, vacio, ".")
            self.assertIn("./vocabulario/x.apkg", bloque)
            self.assertIn("10", bloque)

    def test_con_release_el_boton_apunta_fuera_del_repositorio(self):
        """Desde el 2026-10-30 el .apkg no vive en git: lo arma el trabajo de
        GitHub y queda en una release de tag fijo. Entonces el bloque NO puede
        depender de que el archivo esté al lado, porque no lo está nunca."""
        textos = construir_sitio.cargar_textos()["ru"]
        cfg = {"baraja": {"release": "https://ej.test/releases/download/baraja/"}}
        with tempfile.TemporaryDirectory() as tmp:
            vacio = pathlib.Path(tmp)
            (vacio / "vocabulario").mkdir()
            # Sin manifiesto sigue sin haber bloque, release o no: los números
            # que la página anuncia salen de ahí.
            self.assertEqual(
                "", construir_sitio._bloque_de_la_baraja(textos, vacio, ".", cfg))
            (vacio / "vocabulario" / construir_sitio.MANIFIESTO_BARAJA).write_text(
                json.dumps({"archivo": "x.apkg", "bytes": 64_000_000, "palabras": 3001,
                            "con_voz": 3001, "con_dibujo": 311}), encoding="utf-8")
            bloque = construir_sitio._bloque_de_la_baraja(textos, vacio, ".", cfg)
            self.assertIn("https://ej.test/releases/download/baraja/x.apkg", bloque)
            self.assertNotIn("./vocabulario/x.apkg", bloque)
            self.assertIn("64 MB", bloque)
            # Y vaciar la línea es el camino de vuelta: sin archivo al lado,
            # no hay botón.
            self.assertEqual("", construir_sitio._bloque_de_la_baraja(
                textos, vacio, ".", {"baraja": {"release": ""}}))

    def test_el_trabajo_la_sube_a_un_TAG_FIJO_y_no_se_persigue_la_cola(self):
        """El tag fijo es lo que hace que la URL no cambie nunca, que es el
        precio que este camino tenía escrito —un botón de descarga que acaba
        en 404 porque nadie sincronizó el enlace—.

        Y `baraja.json` no puede estar entre los caminos que lo disparan: lo
        escribe el propio trabajo, así que se llamaría a sí mismo."""
        flujo = RAIZ / ".github" / "workflows" / "baraja.yml"
        self.assertTrue(flujo.exists(), "falta el trabajo que arma la baraja")
        y = yaml.safe_load(flujo.read_text(encoding="utf-8"))
        texto = flujo.read_text(encoding="utf-8")
        self.assertEqual({"contents": "write"}, y["permissions"],
                         "sin esto no puede escribir en la release")
        self.assertIn("--clobber", texto, "sin esto el archivo del tag no se reemplaza")
        self.assertIn("gh release upload baraja", texto)
        caminos = y[True]["push"]["paths"]            # `on:` lo lee YAML como True
        self.assertNotIn("docs/vocabulario/baraja.json", caminos)
        for esperado in ("curso/**", "scripts/exportar_apkg.py"):
            self.assertIn(esperado, caminos, esperado)

    def test_genanki_esta_en_requirements(self):
        """En Actions se instala SOLO lo que ese fichero diga, y aquí lo
        teníamos por casualidad. Es el mismo descuido que ya tuvo Pillow con
        la palabra del día."""
        pide = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("genanki", pide)

    def test_los_tres_idiomas_enlazan_la_misma_baraja_en_la_raiz(self):
        """La baraja vive UNA vez en `docs/vocabulario/`, no una por idioma.
        El índice en español se escribe en `docs/es/`, así que mirándola en su
        propia carpeta no la encontraría y el bloque se caería en dos de las
        tres páginas."""
        destino = pathlib.Path(RAIZ / "docs")
        if not (destino / "vocabulario" / construir_sitio.MANIFIESTO_BARAJA).exists():
            self.skipTest("todavía no se ha generado la baraja")
        for pagina, prefijo in (("kurs.html", "."), ("es/kurs.html", ".."),
                                ("en/kurs.html", "..")):
            texto = (destino / pagina).read_text(encoding="utf-8")
            self.assertIn('class="baraja"', texto, pagina)
            self.assertIn(f'href="{prefijo}/vocabulario/', texto, pagina)


class TestElRespaldoDelProgreso(unittest.TestCase):
    """El código que el alumno se lleva, para no perder el avance.

    El progreso vive en `localStorage`, que se va con «limpiar datos del
    navegador» y no viaja a otro teléfono. Cuentas de verdad costarían un
    servicio, datos personales y soporte; un código que el alumno guarda donde
    quiera no cuesta nada y no deja nada nuestro en ningún sitio."""

    def setUp(self):
        self.textos = construir_sitio.cargar_textos()
        self.destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(self.destino, construir_sitio.cargar_config(), self.textos)
        self.indice = (self.destino / "kurs.html").read_text(encoding="utf-8")

    def test_restaurar_se_ve_aunque_no_haya_ningun_progreso(self):
        """Es el fallo que tuvo la primera versión y el más fácil de repetir.

        El recuadro `#mio` se oculta cuando no hay nada hecho. Con el botón de
        restaurar dentro, era invisible EXACTAMENTE para quien lo necesita: el
        que acaba de limpiar el navegador o de estrenar móvil y no tiene nada.
        Se vio probándolo en el navegador, no leyendo el código."""
        mio = re.search(r'<div class="progreso" id="mio".*?(?=<div class="respaldo")',
                        self.indice, re.S)
        self.assertIsNotNone(mio, "ya no hay un bloque .respaldo después de #mio")
        self.assertNotIn("restaurar-progreso", mio.group(0),
                         "«Restaurar» no puede vivir dentro del recuadro que se oculta")
        self.assertIn('class="respaldo"', self.indice)

    def test_guardar_nace_oculto_y_restaurar_no(self):
        """Sin nada hecho no hay nada que copiar, así que «Guardar» lo enciende
        el navegador. «Restaurar» siempre está, por lo de arriba."""
        guardar = re.search(r'<button[^>]*id="copiar-progreso"[^>]*>', self.indice).group(0)
        restaurar = re.search(r'<button[^>]*id="restaurar-progreso"[^>]*>', self.indice).group(0)
        self.assertIn("hidden", guardar)
        self.assertNotIn("hidden", restaurar)

    def test_el_html_y_el_guion_hablan_de_los_mismos_ids(self):
        """El contrato son seis ids. Cambiar uno no rompe ninguna página: deja
        de funcionar el respaldo en silencio, que es el fallo que esta suite ya
        caza para el resto del progreso."""
        for id_ in ("copiar-progreso", "restaurar-progreso", "restaurar-caja",
                    "restaurar-codigo", "restaurar-aplicar", "codigo-mio"):
            self.assertIn(f'id="{id_}"', self.indice, f"falta {id_} en el HTML")
            self.assertIn(f"'{id_}'", construir_sitio.PROGRESO_JS, f"el guion no busca {id_}")

    def test_un_codigo_invalido_no_puede_borrar_nada(self):
        """`deCodigo` devuelve null ante cualquier duda y quien lo llama se va
        sin tocar `localStorage`. Restaurar nunca puede ser destructivo: un
        código cortado a medias al pegarlo no puede costarle el curso a nadie."""
        js = construir_sitio.PROGRESO_JS
        cuerpo = js[js.index("function deCodigo"):js.index("var copiar =")]
        self.assertGreaterEqual(cuerpo.count("return null"), 3)
        self.assertIn("catch(e){ return null; }", cuerpo)
        # Y el que llama se va ANTES de escribir nada.
        self.assertIn("if(!datos){ di(T.malo); return; }", js)

    def test_los_textos_estan_en_los_tres_idiomas(self):
        for clave in ("copiar", "copiado", "restaurar", "pegar", "aplicar",
                      "malo", "menos", "hecho_restaurar", "antes"):
            for idioma in ("ru", "es", "en"):
                valor = self.textos[idioma]["progreso"].get(clave, "")
                self.assertTrue(valor.strip(), f"falta progreso.{clave} en {idioma}")

    def test_el_aviso_dice_que_guarde_el_codigo_antes(self):
        """Previene en vez de reparar: quien lee «tu progreso vive solo aquí»
        tiene que leer en la misma frase qué hacer al respecto."""
        self.assertIn(self.textos["ru"]["progreso"]["antes"], self.indice)


class TestLaFirmaDelAutor(unittest.TestCase):
    """El nombre del autor puede ir vacío, y entonces no se escribe el hueco."""

    def test_sin_nombre_no_queda_un_strong_vacio_ni_un_punto_suelto(self):
        """Un «. Преподаватель с магистратурой…» de entrada delata que algo se
        borró a medias."""
        solo = construir_sitio._firma({"nombre": "", "descripcion": "Профессор."})
        self.assertEqual("Профессор.", solo)
        self.assertNotIn("<strong>", solo)

        con = construir_sitio._firma({"nombre": "Ana", "descripcion": "Профессор."})
        self.assertEqual("<strong>Ana</strong>. Профессор.", con)

    def test_el_sitio_construido_no_trae_un_strong_vacio(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        for pagina in destino.rglob("*.html"):
            self.assertNotIn("<strong></strong>", pagina.read_text(encoding="utf-8"),
                             str(pagina.relative_to(destino)))


class TestCompartir(unittest.TestCase):
    """Los botones de compartir al pie de cada lección, y los perfiles en el pie."""

    def setUp(self):
        self.textos = construir_sitio.cargar_textos()
        self.cfg = construir_sitio.cargar_config()

    def test_son_enlaces_normales_y_no_widgets(self):
        """El botón «Compartir» de Facebook carga el SDK de Meta, que rastrea
        al lector. La política de privacidad de este sitio dice que sin AdSense
        no se carga NADA de terceros, y un widget la volvería mentira."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, self.cfg, self.textos)
        for pagina in destino.rglob("*.html"):
            texto = pagina.read_text(encoding="utf-8")
            for sdk in ("connect.facebook.net", "platform.twitter.com",
                        "platform.linkedin.com", "apis.google.com"):
                self.assertNotIn(sdk, texto, f"{pagina.name} carga {sdk}")

    def test_sin_dominio_no_se_ofrece_compartir(self):
        """Un enlace para compartir que apunta a `file:///` no le sirve a
        nadie, así que es mejor no ofrecerlo."""
        sin = dict(self.cfg, dominio="")
        self.assertEqual("", construir_sitio._compartir(self.textos["ru"], sin, ""))

    def test_el_enlace_lleva_a_ESTA_leccion_y_no_a_la_portada(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, self.cfg, self.textos)
        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn("semana-01%2Fdia-1.html", leccion, "comparte la página equivocada")
        self.assertIn('data-url="https://espanoldesderuso.com/semana-01/dia-1.html"', leccion)

    def test_una_red_sin_rellenar_no_sale(self):
        """Un botón que lleva a una cuenta que no existe es peor que ninguno."""
        vacio = dict(self.cfg, redes={"telegram": "", "instagram": "  "})
        self.assertEqual("", construir_sitio._seguir(self.textos["ru"], vacio, "."))

        con = dict(self.cfg, redes={"telegram": "https://t.me/x", "instagram": ""})
        pie = construir_sitio._seguir(self.textos["ru"], con, ".")
        self.assertIn("https://t.me/x", pie)
        self.assertNotIn("Instagram", pie)

    def test_el_canal_del_pie_y_el_del_publicador_son_EL_MISMO(self):
        """El 2026-10-31 el profesor creó el canal y `redes.telegram` dejó de
        estar vacío, así que la guarda de «ninguna red rellena» se puso en rojo
        e hizo su trabajo: se comprobó que el canal existe —el bot publicó en
        él— y se reescribe en vez de aflojarse.

        Lo que protege es la invariante de verdad: el pie enlaza
        `redes.telegram` y el bot publica donde diga `canal_de`. Hoy ése lo
        DERIVA del mismo enlace, así que no pueden separarse — pero
        `telegram.canal` lo pisa, y está ahí para el canal privado. El día que
        alguien lo rellene mal, el sitio invitaría a un canal y el bot
        escribiría en otro sin que nada fallara.

        La primera versión de esta prueba comparaba el enlace con lo que
        devuelve `canal_de` y **no podía fallar nunca**, porque lo uno sale de
        lo otro. Por eso el caso divergente se construye a mano: una guarda que
        solo mira el estado de hoy no es una guarda."""
        import palabra_del_dia
        url = ((self.cfg.get("redes") or {}).get("telegram") or "").strip()
        self.assertTrue(url, "redes.telegram vacío: el canal no se enlaza en ninguna parte")

        def coinciden(cfg):
            h = palabra_del_dia.canal_de(cfg)
            e = ((cfg.get("redes") or {}).get("telegram") or "").strip()
            return bool(h) and e.endswith("/" + h.lstrip("@"))

        self.assertTrue(coinciden(self.cfg),
                        f"el pie enlaza {url} y el bot publica en "
                        f"{palabra_del_dia.canal_de(self.cfg)}")
        # y la comprobación de arriba sabe decir que no, que es lo que la
        # primera versión no hacía
        partido = dict(self.cfg, telegram=dict(self.cfg.get("telegram") or {},
                                               canal="@otro_canal"))
        self.assertFalse(coinciden(partido), "la guarda no caza una divergencia")

    def test_las_demas_redes_del_repo_estan_vacias(self):
        """Las otras tres siguen sin cuenta. Si una se pone en rojo es que
        alguien escribió un perfil a mano: comprobar que existe antes de
        aflojar la prueba."""
        for clave, url in (self.cfg.get("redes") or {}).items():
            if clave == "telegram":
                continue
            self.assertEqual("", (url or "").strip(), f"redes.{clave}")

    def test_la_invitacion_al_canal_sale_donde_SE_VE(self):
        """El enlace vivía solo en el pie y el profesor lo denunció el mismo
        día que se encendió el canal: quien no baja hasta abajo del todo no se
        entera de que existe. Es el mismo defecto que tenían el diccionario y
        el test de nivel antes de subirlos a la barra.

        Las tres portadas y las lecciones, cada una en SU idioma: una
        invitación en ruso en la portada inglesa no la lee nadie."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, self.cfg, self.textos)
        for idioma, pagina in (("ru", "index.html"), ("es", "es/index.html"),
                               ("en", "en/index.html"), ("ru", "semana-01/dia-1.html")):
            texto = (destino / pagina).read_text(encoding="utf-8")
            c = self.textos[idioma]["compartir"]
            self.assertIn('class="puerta canal"', texto, pagina)
            self.assertIn(c["canal_enlace"], texto, f"{pagina}: no está en {idioma}")
            self.assertIn(self.cfg["redes"]["telegram"], texto, pagina)

    def test_la_invitacion_NO_entra_en_la_barra_de_arriba(self):
        """La barra cabe en una fila desde 700 px con CINCO enlaces, medido en
        Chromium el 2026-10-30. Un sexto la vuelve a partir en dos, que es el
        fallo de octubre que costó una sesión."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, self.cfg, self.textos)
        texto = (destino / "index.html").read_text(encoding="utf-8")
        cabecera = texto[:texto.index("</header>")]
        self.assertNotIn(self.cfg["redes"]["telegram"], cabecera,
                         "el canal se ha colado en la cabecera")

    def test_sin_canal_no_se_invita_a_nada(self):
        """Una invitación a un canal que no existe es peor que ninguna, igual
        que el bloque de compartir sin dominio."""
        sin = dict(self.cfg, redes={"telegram": "", "instagram": ""})
        self.assertEqual("", construir_sitio._canal(self.textos["ru"], sin))


class TestLasCasillasParaEscribir(unittest.TestCase):
    """Las rayas que no son fichas se vuelven casillas donde se escribe.

    Lo trajo el profesor mirando la lección 1-1 en el móvil: «por ejemplo
    estos espacios vacios, no hay nada para completar». En papel una raya es
    donde escribes; en una pantalla era una raya y nada más.

    Las fichas pulsables cubren los ejercicios que traen banco de palabras Y
    una clave que se casa sin ninguna duda. El resto —la gran mayoría, porque
    la mayoría de los ejercicios piden escribir la forma correcta y no elegir
    una ficha— se quedaba inerte."""

    LECCIONES = sorted((RAIZ / "docs").glob("semana-*/dia-*.html"))

    def setUp(self):
        if not self.LECCIONES:
            self.skipTest("todavía no se ha construido el sitio")

    @staticmethod
    def _sin_guiones(html_: str) -> str:
        """La página sin sus `<script>`: dentro va el propio guion de las
        casillas, que NOMBRA la clase, y contarlo sería contarse a sí mismo."""
        return re.sub(r"<script\b.*?</script>", "", html_, flags=re.S)

    def test_ninguna_raya_se_queda_sin_casilla(self):
        """Si el Markdown escribió un hueco, en la página hay dónde escribir:
        o una ficha que se pulsa o una casilla que se teclea."""
        cal = plan.cargar()
        revisadas = 0
        for d in plan.dias(cal):
            if not d.ruta.exists():
                continue
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            antes_de_la_clave = cuerpo.split("## Ответы")[0]
            esperados = len(re.findall(r"_{3,}", antes_de_la_clave))
            if not esperados:
                continue
            revisadas += 1
            pagina = self._sin_guiones(
                (RAIZ / "docs" / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html")
                .read_text(encoding="utf-8"))
            # Una raya en crudo NO cuenta: es justo lo que se viene a
            # arreglar. Solo cuentan las dos cosas donde se puede escribir.
            hay = (pagina.count('class="hueco-escribir"')
                   + len(re.findall(r'<span class="hueco" ', pagina)))
            self.assertGreaterEqual(hay, esperados,
                                    f"semana {d.semana} día {d.dia}: faltan huecos")
            self.assertEqual(0, len(re.findall(r"_{3,}", pagina.split(">Ответы<")[0])),
                             f"semana {d.semana} día {d.dia}: una raya sin convertir")
        self.assertGreater(revisadas, 80, "casi todas las lecciones tienen huecos")

    def test_la_clave_conserva_sus_rayas(self):
        """Dentro de `## Ответы` una raya es parte de una respuesta, no un
        sitio donde escribir. Hay una así en la lección 5-2."""
        con_raya = 0
        for p in self.LECCIONES:
            texto = self._sin_guiones(p.read_text(encoding="utf-8"))
            if ">Ответы<" not in texto:
                continue
            clave = texto.split(">Ответы<", 1)[1]
            self.assertNotIn("hueco-escribir", clave, p.name)
            con_raya += len(re.findall(r"_{3,}", clave))
        self.assertEqual(1, con_raya,
                         "la clave de la 5-2 trae una raya: si cambia, revisar por qué")

    def test_se_escribe_sin_javascript(self):
        """Es el único trozo interactivo del sitio que nace encendido, y a
        propósito: un `<input>` se teclea sin guion ninguno. El guion solo le
        ajusta el ancho mientras escribes, que es cosmético.

        Por eso aquí no vale el patrón de «nace oculto»: esconder la casilla
        hasta que arranque el guion la rompería para quien no lo tenga."""
        texto = self._sin_guiones(
            (RAIZ / "docs" / "semana-01" / "dia-1.html").read_text(encoding="utf-8"))
        casillas = re.findall(r"<input[^>]*hueco-escribir[^>]*>", texto)
        self.assertGreaterEqual(len(casillas), 6)
        for c in casillas:
            self.assertIn('type="text"', c)
            self.assertNotIn("disabled", c)
            self.assertNotIn("readonly", c)
            self.assertNotIn("hidden", c)

    def test_el_corrector_del_navegador_esta_apagado(self):
        """El corrector va en el idioma del lector, que es ruso: encendido,
        subraya en rojo cada palabra española que se escriba."""
        texto = (RAIZ / "docs" / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        casillas = re.findall(r"<input[^>]*hueco-escribir[^>]*>", texto)
        self.assertGreaterEqual(len(casillas), 6, "sin casillas la prueba no prueba nada")
        for c in casillas:
            self.assertIn('spellcheck="false"', c)
            self.assertIn('autocapitalize="off"', c)

    def test_el_ancho_no_se_deja_al_navegador(self):
        """Un `<input>` sin ancho mide lo que su `size` por defecto —unos
        230 px— y eso parte en dos los renglones que llevan dos huecos. Se
        vio midiéndolo en el navegador, no leyendo el código."""
        regla = re.search(r"\.hueco-escribir\{([^}]*)\}", construir_sitio.CSS)
        self.assertIsNotNone(regla)
        self.assertRegex(regla.group(1), r"\bwidth:",
                         "sin width, el navegador le pone el suyo")
        self.assertNotRegex(regla.group(1), r"\bmin-width:\s*5\.5rem;(?![^}]*\bwidth:)",
                            "min-width sola no limita el ancho de un input")

    def test_un_ejercicio_de_fichas_no_lleva_casillas(self):
        """Los dos mecanismos no pueden convivir en el mismo ejercicio: la
        conversión va DESPUÉS de las fichas justamente para que aquellas ya se
        hayan llevado sus `______`."""
        cal = plan.cargar()
        comprobadas = 0
        for d in plan.dias(cal):
            if not d.ruta.exists():
                continue
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            ejercicios = huecos.leer(cuerpo)
            if not ejercicios:
                continue
            texto = (RAIZ / "docs" / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html"
                     ).read_text(encoding="utf-8")
            for e in ejercicios:
                trozo = re.split(rf"<h3[^>]*>\s*{re.escape(e.titulo)}\s*</h3>", texto)
                if len(trozo) < 2:
                    continue
                cuerpo_ej = re.split(r"<h[23][\s>]", trozo[1])[0]
                self.assertNotIn("hueco-escribir", cuerpo_ej,
                                 f"semana {d.semana} día {d.dia}: {e.titulo}")
                comprobadas += 1
        self.assertGreater(comprobadas, 20)


class TestLosHuecosInteractivos(unittest.TestCase):
    """Rellenar los ______ pulsando una ficha del banco de palabras.

    Hay 1.488 huecos escritos en 89 de las 100 lecciones y 61 ejercicios con
    banco. De esos, **23 tienen una clave que se puede casar con los huecos sin
    ninguna duda** y son los que se vuelven interactivos; los otros 38 llevan
    claves con frases enteras («Es una goma» contra un banco de «una goma»), o
    sea que son otro tipo de ejercicio y se quedan como están."""

    EJEMPLO = """### Упражнение Б. Дополните. Банк слов:

> aquí · ahí · cerca de · del

1. Mi móvil está ______, en la mesa.
2. Mi casa está ______ el centro.
3. Está al lado ______ parque, ______.

## Ответы

**Б.** 1. aquí · 2. cerca de · 3. del / ahí.
"""

    def test_lee_el_ejercicio_y_casa_la_clave(self):
        e = huecos.leer(self.EJEMPLO)
        self.assertEqual(1, len(e))
        self.assertEqual(["aquí", "ahí", "cerca de", "del"], e[0].banco)
        self.assertEqual(["aquí", "cerca de", "del", "ahí"], e[0].respuestas)

    def test_el_orden_manda_y_no_la_numeracion(self):
        """La mitad de los ejercicios son diálogos SIN numerar, y su clave da
        las respuestas seguidas: «días · tal · gracias · tú». Lo que ata una
        respuesta a su hueco es el orden en que salen."""
        dialogo = self.EJEMPLO.replace("**Б.** 1. aquí · 2. cerca de · 3. del / ahí.",
                                       "**Б.** aquí · cerca de · del · ahí.")
        self.assertEqual(["aquí", "cerca de", "del", "ahí"],
                         huecos.leer(dialogo)[0].respuestas)

    def test_si_la_cuenta_no_cuadra_el_ejercicio_se_descarta(self):
        """Cuatro huecos y tres respuestas: no hay forma de saber cuál falta,
        así que no se adivina. Decirle a alguien que acertó cuando falló es
        mucho peor que no ofrecerle el ejercicio."""
        corta = self.EJEMPLO.replace("3. del / ahí.", "3. del.")
        self.assertEqual([], huecos.leer(corta))

    def test_una_respuesta_fuera_del_banco_descarta_el_ejercicio(self):
        """Es la comprobación que de verdad protege: los bancos son cortos y
        concretos, así que una clave desalineada deja fuera alguna palabra casi
        siempre. Es lo que descarta los 38 ejercicios cuya clave da frases."""
        otra = self.EJEMPLO.replace("2. cerca de", "2. Es una goma")
        self.assertEqual([], huecos.leer(otra))

    def test_sin_clave_no_hay_ejercicio(self):
        self.assertEqual([], huecos.leer(self.EJEMPLO.split("## Ответы")[0]))

    def test_el_comentario_ruso_no_se_cuela_como_respuesta(self):
        """En la lección 1-3 la clave acaba en «… · es. Carmen говорит
        **encantada**…»: sin cortar ahí, la última respuesta sería esa frase
        entera, no estaría en el banco y el ejercicio se perdía."""
        self.assertEqual("del", huecos._respuestas("1. del. Carmen говорит algo")[0])
        self.assertEqual("del", huecos._respuestas("1. del (у вас)")[0])

    def test_el_bloque_de_la_clave_no_se_come_el_parrafo_siguiente(self):
        """Juntando las líneas primero, un «\n\n» se volvía «\n » y el bloque
        seguía leyendo: en la lección 1-3 salían 12 respuestas para 5 huecos."""
        clave = "## Ответы\n\n**Б.** uno · dos.\n\n**Выход:** tres · cuatro · cinco."
        self.assertEqual(["uno", "dos"], huecos._respuestas(
            huecos._bloque_de_la_clave(clave, "Б")))

    def test_en_el_sitio_salen_las_fichas_y_los_huecos(self):
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        con = [p for p in (destino).rglob("semana-*/dia-*.html")
               if 'class="hueco"' in p.read_text(encoding="utf-8")]
        self.assertGreaterEqual(len(con), 20, "se perdieron ejercicios por el camino")

        uno = (destino / "semana-06" / "dia-2.html").read_text(encoding="utf-8")
        self.assertIn('class="ficha"', uno)
        self.assertIn("CURSO_HUECOS", uno)
        # El banco escrito se marca para que lo esconda el navegador, y NO se
        # borra: sin JavaScript es lo único que dice qué palabras hay.
        self.assertIn('class="banco-escrito"', uno)

    def test_la_respuesta_que_se_guarda_es_la_FICHA_del_banco(self):
        """Y no el texto de la clave, que es lo que se guardaba.

        La clave escribe las respuestas en negrita y con mayúscula al empezar
        frase —«**el cartel**», «Aquí»— y la ficha lleva lo que dice el banco
        —«el cartel»—. Comparando contra la clave no coincidían nunca: eran
        **32 ejercicios**, y en 30 de ellos el lector sacaba 0 aciertos con
        todo bien puesto."""
        negrita = self.EJEMPLO.replace("**Б.** 1. aquí · 2. cerca de · 3. del / ahí.",
                                       "**Б.** 1. **Aquí** · 2. **cerca de** · 3. **del** / **ahí**.")
        e = huecos.leer(negrita)
        self.assertEqual(1, len(e))
        self.assertEqual(["aquí", "cerca de", "del", "ahí"], e[0].respuestas)

    def test_en_las_365_toda_respuesta_es_UNA_de_las_fichas(self):
        """La invariante que hace que el ejercicio se pueda acertar: el lector
        solo puede poner lo que hay en el banco, así que una respuesta que no
        esté ahí, letra por letra, es un hueco imposible."""
        imposibles = []
        for d in DIAS:
            if not d.ruta.exists():
                continue
            for e in huecos.de_la_leccion(d.ruta):
                fuera = [x for x in e.respuestas if x not in e.banco]
                if fuera:
                    imposibles.append((d.numero, e.letra, fuera))
        self.assertEqual([], imposibles[:5])

    def test_el_boton_de_comprobar_va_DEBAJO_del_ejercicio(self):
        """El banco arriba, donde se empieza; el botón abajo, al terminar las
        frases. Juntos arriba —como estaban— el resultado salía a una pantalla
        de distancia de lo que acababas de rellenar."""
        mirados = 0
        for p in (RAIZ / "docs").rglob("semana-*/dia-*.html"):
            s = p.read_text(encoding="utf-8")
            if 'class="hueco"' not in s:
                continue
            mirados += 1
            banco = s.index('<div class="fichas"')
            primero = s.index('<span class="hueco"')
            ultimo = s.rindex('<span class="hueco"')
            pie = s.rindex('<div class="huecos-pie">')
            self.assertLess(banco, primero, f"{p.name}: el banco no está antes")
            self.assertGreater(pie, ultimo, f"{p.name}: comprobar no está debajo")
        self.assertGreaterEqual(mirados, 20)

    def test_ninguna_pagina_trae_un_byte_nulo(self):
        """El CSS llevaba `content:"\00a0"`, que Python lee como escape octal
        y escribía un NUL en las 125 páginas. Un HTML con un NUL lo sirven los
        navegadores pero `grep` lo trata como binario, y es la clase de cosa
        que no se ve mirando la página."""
        for pagina in (RAIZ / "docs").rglob("*.html"):
            self.assertNotIn(b"\x00", pagina.read_bytes(), str(pagina.name))


class TestLaVitrinaDeLaPortada(unittest.TestCase):
    """Los doce dibujos de la portada.

    El profesor dijo que la página «se ve muy aburrida». Lo que la viste son
    los 300 dibujos que ya están pagados y en disco: son de la paleta de la
    casa, no los tiene nadie más y no cargan un solo byte de fuera. Y no es
    solo decoración: el visitante aprende doce palabras antes de pulsar
    nada."""

    def setUp(self):
        self.t = construir_sitio.cargar_textos()["ru"]
        self.dibujos = construir_sitio.indice_de_imagenes(RAIZ / "docs")
        self.lexico = construir_sitio.lexico_del_curso(CAL)

    def test_las_doce_palabras_salen_todas_hoy(self):
        """La página se cae de pie si falta alguna, pero aquí se exige que no
        falte ninguna: el día que una lección cambie una traducción o alguien
        borre un dibujo, la vitrina se encogería en silencio y nadie lo vería
        hasta mirar la portada."""
        if not self.dibujos:
            self.skipTest("todavía no se han generado los dibujos")
        for palabra in construir_sitio.PORTADA_DIBUJOS:
            with self.subTest(palabra=palabra):
                self.assertIn(generar_imagenes.limpiar(palabra), self.dibujos,
                              "sin dibujo")
                ruso = self.lexico.get(palabra, "")
                self.assertTrue(ruso, "no está en el vocabulario del curso")
                self.assertIsNone(construir_sitio.NO_ES_TRADUCCION.search(ruso),
                                  f"la traducción no es rusa limpia: {ruso!r}")

    def test_son_doce_para_que_no_quede_ninguna_huerfana(self):
        """La rejilla es de 3, 4 o 6 columnas según el ancho. Doce es el único
        número pequeño que deja filas enteras en los tres casos."""
        n = len(construir_sitio.PORTADA_DIBUJOS)
        self.assertEqual(n, len(set(construir_sitio.PORTADA_DIBUJOS)), "hay repetidas")
        for columnas in (3, 4, 6):
            self.assertEqual(0, n % columnas, f"con {columnas} columnas sobra una fila a medias")

    def test_sin_dibujos_generados_no_sale_nada(self):
        """Igual que la baraja y el audio: el sitio se construye con todo y
        sin nada."""
        self.assertEqual("", construir_sitio._muestra_de_dibujos(self.t, {}, {}, "."))

    def test_una_traduccion_que_no_es_rusa_se_salta(self):
        """La columna rusa del vocabulario trae a veces la variante americana
        («el zumo → el jugo», por la regla 8) o una corrección («стакан (✗ не
        ваза!)»). Lo primero pondría español donde se promete ruso."""
        dibujos = {generar_imagenes.limpiar(p): f"{i}.webp"
                   for i, p in enumerate(construir_sitio.PORTADA_DIBUJOS)}
        lexico = dict.fromkeys(construir_sitio.PORTADA_DIBUJOS, "слово")
        malas = {construir_sitio.PORTADA_DIBUJOS[0]: "el jugo",
                 construir_sitio.PORTADA_DIBUJOS[1]: "стакан (✗ не «ваза»!)"}
        lexico.update(malas)
        bloque = construir_sitio._muestra_de_dibujos(self.t, dibujos, lexico, ".")
        self.assertEqual(len(construir_sitio.PORTADA_DIBUJOS) - 2, bloque.count("<li>"))
        for palabra in malas:
            self.assertNotIn(f"<b>{palabra}</b>", bloque)

    def test_media_vitrina_no_sale(self):
        """Con tres huecos no se lee como «todavía faltan dibujos»: se lee como
        una página rota."""
        palabras = construir_sitio.PORTADA_DIBUJOS[:construir_sitio.MUESTRA_MINIMA - 1]
        dibujos = {generar_imagenes.limpiar(p): "x.webp" for p in palabras}
        lexico = dict.fromkeys(palabras, "слово")
        self.assertEqual("", construir_sitio._muestra_de_dibujos(self.t, dibujos, lexico, "."))

    def test_la_portada_de_los_tres_idiomas_la_ensena(self):
        """Las mismas doce en ru, es y en: son el vocabulario del curso, no un
        texto de la interfaz. Y el `src` tiene que llevar el prefijo correcto,
        porque los dibujos viven UNA vez en `docs/img/` y la portada española
        se escribe en `docs/es/`."""
        docs = RAIZ / "docs"
        if not (docs / "img" / construir_sitio.INDICE_IMG).exists():
            self.skipTest("todavía no se han generado los dibujos")
        for pagina, prefijo in (("index.html", "./img/"), ("es/index.html", "../img/"),
                                ("en/index.html", "../img/")):
            texto = (docs / pagina).read_text(encoding="utf-8")
            vitrina = re.search(r'<ul class="vitrina">.*?</ul>', texto, re.S)
            self.assertIsNotNone(vitrina, pagina)
            self.assertEqual(len(construir_sitio.PORTADA_DIBUJOS),
                             vitrina.group(0).count("<li>"), pagina)
            for src in re.findall(r'<img src="([^"]+)"', vitrina.group(0)):
                self.assertTrue(src.startswith(prefijo), f"{pagina}: {src}")
                self.assertTrue((docs / src.split("/", 1)[1].lstrip("./")).exists()
                                or (docs / src.replace("../", "").lstrip("./")).exists(),
                                f"{pagina}: no existe {src}")

    def test_el_lexico_sale_de_las_lecciones(self):
        """De las lecciones y no de una lista en el código: si se escribieran a
        mano, el día que el profesor corrigiera una traducción la portada
        seguiría enseñando la vieja."""
        self.assertGreater(len(self.lexico), 500)
        self.assertEqual("яблоко", self.lexico.get("la manzana"))

    # ---- la ficha suena ----

    def test_las_doce_fichas_son_botones_que_suenan(self):
        """La ficha ENTERA es el botón, no un ▶ al lado de la palabra: en el
        móvil un icono de doce píxeles no se acierta con el dedo.

        Y el `data-audio` tiene que apuntar a un archivo que exista: un botón
        que no suena es peor que ninguno, porque el visitante aprende en el
        primer clic que esta web no funciona."""
        docs = RAIZ / "docs"
        audio = construir_sitio.indice_de_audio(docs)
        if not audio or not construir_sitio.indice_de_imagenes(docs):
            self.skipTest("todavía no se han generado el audio o los dibujos")
        for pagina, prefijo in (("index.html", "./audio/"), ("es/index.html", "../audio/")):
            texto = (docs / pagina).read_text(encoding="utf-8")
            vitrina = re.search(r'<ul class="vitrina">.*?</ul>', texto, re.S).group(0)
            fuentes = re.findall(r'class="suena ficha"[^>]*data-audio="([^"]+)"', vitrina)
            self.assertEqual(len(construir_sitio.PORTADA_DIBUJOS), len(fuentes), pagina)
            for src in fuentes:
                self.assertTrue(src.startswith(prefijo), f"{pagina}: {src}")
                self.assertTrue((docs / "audio" / src.rsplit("/", 1)[1]).exists(),
                                f"{pagina}: no existe {src}")

    def test_sin_audio_la_ficha_sigue_siendo_una_ficha(self):
        """El audio se genera por tandas, así que «algunas palabras sí y otras
        no» es el estado normal durante un tiempo. Una palabra sin locutar no
        puede dejar la tarjeta a medias ni desaparecer de la vitrina: se queda
        igual, sin botón."""
        dibujos = {generar_imagenes.limpiar(p): f"{i}.webp"
                   for i, p in enumerate(construir_sitio.PORTADA_DIBUJOS)}
        lexico = dict.fromkeys(construir_sitio.PORTADA_DIBUJOS, "слово")
        muda = construir_sitio._muestra_de_dibujos(self.t, dibujos, lexico, ".")
        self.assertEqual(len(construir_sitio.PORTADA_DIBUJOS), muda.count("<li>"))
        self.assertNotIn("suena", muda)
        self.assertEqual(len(construir_sitio.PORTADA_DIBUJOS), muda.count('<span class="ficha">'))
        # Y con media tanda locutada, cada una en su estado.
        media = dict(list(zip(construir_sitio.PORTADA_DIBUJOS, ["a.mp3", "b.mp3"])))
        mezcla = construir_sitio._muestra_de_dibujos(self.t, dibujos, lexico, ".", media)
        self.assertEqual(2, mezcla.count('class="suena ficha"'))
        self.assertEqual(len(construir_sitio.PORTADA_DIBUJOS) - 2,
                         mezcla.count('<span class="ficha">'))

    def test_el_boton_no_se_lleva_por_delante_el_estilo_de_la_ficha(self):
        """Un `<button>` trae el cromo del navegador —fondo gris, borde, letra
        de sistema— y la ficha es una tarjeta. Sin estas reglas sale un botón
        dentro de la tarjeta, y eso no se ve hasta abrir la portada.

        Y la traducción rusa cuelga de `.ru` y no de `.vitrina span`: desde que
        la ficha muda ES un `<span>`, el selector corto le daría a la tarjeta
        entera el tamaño de letra de la traducción."""
        css = construir_sitio.CSS
        regla = re.search(r"\.vitrina \.ficha\{([^}]*)\}", css)
        self.assertIsNotNone(regla, "la ficha no tiene regla propia")
        for apagado in ("background:none", "border:0", "font:inherit"):
            self.assertIn(apagado, regla.group(1), f"falta {apagado}")
        self.assertIn(".vitrina .ru{", css)
        self.assertNotIn(".vitrina span{", css)


class TestElProbadorDeLaPortada(unittest.TestCase):
    """Tres preguntas jugables en la portada.

    El profesor lo dijo dos veces: la página «se ve muy aburrida» y «le falta
    interactividad al comienzo». Tenía razón en el sitio exacto: el curso es
    interactivo por dentro —audio, huecos que se rellenan, pruebas de unidad—
    pero la portada solo se leía.

    No se escribió ni una pregunta nueva: son las del test de nivel."""

    def setUp(self):
        self.t = construir_sitio.cargar_textos()["ru"]
        self.preguntas = yaml.safe_load(
            (RAIZ / "programa" / "test-nivel.yaml").read_text(encoding="utf-8"))

    def test_las_tres_salen_del_banco_del_test_de_nivel(self):
        """Del banco y no de una lista aparte: una copia se queda vieja el día
        que el profesor corrija una pregunta, y además esas ya traen la
        explicación del error en ruso, que es lo único que esta página tiene
        que demostrar."""
        bloque = construir_sitio._probador(self.t, self.preguntas, ".", "./x.html")
        datos = json.loads(re.search(r"window\.CURSO_PROBADOR=(\{.*?\});\(function",
                                     bloque, re.S).group(1))
        self.assertEqual(construir_sitio.PROBADOR_PREGUNTAS, len(datos["grupos"]))
        banco = {q["pregunta"] for q in self.preguntas["preguntas"]}
        for grupo in datos["grupos"]:
            self.assertTrue(grupo, "un grupo vacío dejaría la portada sin pregunta")
            for q in grupo:
                self.assertIn(q["pregunta"], banco)
                self.assertTrue(q["error"], "sin explicación no enseña nada")

    def test_son_las_tres_primeras_unidades(self):
        """Lo bastante fáciles para que un principiante acierte y siga, y lo
        bastante rápidas para que quien ya sabe español llegue al final y pulse
        «hacer el test completo»."""
        grupos = construir_sitio.grupos_por_unidad(self.preguntas["preguntas"])
        tomados = grupos[:construir_sitio.PROBADOR_PREGUNTAS]
        self.assertEqual([1, 2, 3], [g[0]["unidad"] for g in tomados])

    def test_sin_banco_suficiente_no_sale_nada(self):
        """Como la vitrina y la baraja: el sitio se construye con todo y sin
        nada. Media partida es peor que ninguna."""
        corto = {"preguntas": self.preguntas["preguntas"][:1]}
        self.assertEqual("", construir_sitio._probador(self.t, corto, ".", "./x.html"))
        self.assertEqual("", construir_sitio._probador(self.t, {}, ".", "./x.html"))

    def test_los_dos_destinos_del_final_existen(self):
        """Termina con dos botones —la lección 1 y el test completo— y los dos
        viven dentro de un `<script>`, así que `revisar_adsense.enlaces_rotos`
        no los mira desde el 2026-10-26: o se comprueban aquí o no los
        comprueba nadie."""
        docs = RAIZ / "docs"
        for pagina in ("index.html", "es/index.html", "en/index.html"):
            carpeta = (docs / pagina).parent
            texto = (docs / pagina).read_text(encoding="utf-8")
            datos = json.loads(re.search(r"window\.CURSO_PROBADOR=(\{.*?\});\(function",
                                         texto, re.S).group(1))
            for clave in ("leccion", "test"):
                destino = (carpeta / datos[clave]).resolve()
                self.assertTrue(destino.exists(), f"{pagina}: {clave} → {datos[clave]}")

    def test_el_boton_nace_oculto_y_lo_enciende_el_navegador(self):
        """Sin JavaScript sería un botón que no hace nada. El párrafo de
        contraste que hay encima ya explica lo mismo en texto, así que quien
        llegue sin guion no se pierde nada."""
        texto = (RAIZ / "docs" / "index.html").read_text(encoding="utf-8")
        arranque = re.search(r'<div class="botones" id="probador-arranque"([^>]*)>', texto)
        self.assertIsNotNone(arranque)
        self.assertIn("hidden", arranque.group(1))
        self.assertIn("arranque.hidden=false", texto)

    def test_el_siguiente_no_sale_de_la_palabra_de(self):
        """Los textos de los dos botones son suyos y no un apaño con los del
        test («de» + flecha daba «из →», que en ruso significa «de»). Hay tres
        idiomas y los tres tienen que decirlo entero."""
        todos = construir_sitio.cargar_textos()
        for idioma in ("ru", "es", "en"):
            p = todos[idioma]["portada"]
            with self.subTest(idioma=idioma):
                for clave in ("probador_siguiente", "probador_ver", "probador_titulo",
                              "probador_entrada", "probador_bien", "probador_mal",
                              "probador_final", "probador_test", "oir"):
                    self.assertTrue(p.get(clave, "").strip(), f"falta {clave}")
                self.assertNotEqual(p["probador_siguiente"].strip(" →"),
                                    todos[idioma]["test"]["de"])


class TestLaTarjetaSocial(unittest.TestCase):
    """La imagen de la vista previa al compartir, hecha con los dibujos.

    Los botones de compartir son del 2026-10-27 y el enlace llegaba sin
    imagen: Telegram, WhatsApp, Facebook y VK pintan la vista previa con
    `og:image`, y no había ninguno."""

    def test_la_medida_es_la_que_piden_las_plataformas(self):
        self.assertEqual((1200, 630), (tarjeta_social.ANCHO, tarjeta_social.ALTO))

    def test_son_las_mismas_palabras_que_la_portada(self):
        """Quien llega por el enlace ve primero la tarjeta y enseguida la
        página: que sean las mismas doce hace que el sitio se reconozca."""
        indice = {generar_imagenes.limpiar(p): "x.webp"
                  for p in construir_sitio.PORTADA_DIBUJOS}
        self.assertEqual(list(construir_sitio.PORTADA_DIBUJOS),
                         tarjeta_social.palabras_con_dibujo(indice))
        self.assertEqual([], tarjeta_social.palabras_con_dibujo({}))

    def test_sin_dominio_no_se_declara(self):
        """`og:image` se descarga desde el servidor de la plataforma, así que
        tiene que ser una URL absoluta: sin dominio no sirve de nada."""
        self.assertEqual("", construir_sitio._tarjeta_social({"dominio": ""}, "x"))

    def test_sin_imagen_no_se_declara(self):
        """Prometer una imagen que da 404 es peor que no declarar ninguna."""
        antes = construir_sitio.TARJETA_SOCIAL
        construir_sitio.TARJETA_SOCIAL = "img/no-existe-esta-tarjeta.png"
        try:
            self.assertEqual("", construir_sitio._tarjeta_social(
                {"dominio": "https://ejemplo.com"}, "x"))
        finally:
            construir_sitio.TARJETA_SOCIAL = antes

    def test_la_imagen_esta_en_las_paginas_y_en_disco(self):
        docs = RAIZ / "docs"
        if not (docs / construir_sitio.TARJETA_SOCIAL).exists():
            self.skipTest("todavía no se ha compuesto la tarjeta")
        dominio = construir_sitio.cargar_config().get("dominio", "")
        if not dominio:
            self.skipTest("sin dominio configurado")
        from PIL import Image
        with Image.open(docs / construir_sitio.TARJETA_SOCIAL) as im:
            self.assertEqual((tarjeta_social.ANCHO, tarjeta_social.ALTO), im.size)
        for pagina in ("index.html", "es/index.html", "kurs.html",
                       "semana-01/dia-1.html"):
            texto = (docs / pagina).read_text(encoding="utf-8")
            self.assertIn(f'property="og:image" content="{dominio}/'
                          f'{construir_sitio.TARJETA_SOCIAL}"', texto, pagina)
            self.assertIn('name="twitter:card" content="summary_large_image"', texto, pagina)


class TestLaClaveDeLosEjercicios(unittest.TestCase):
    """Dónde se ven las respuestas y cuándo.

    Lo preguntó el profesor: «¿y las respuestas a los ejercicios? ¿dónde ver si
    es correcto?». Estaban abiertas al final de la página, DEBAJO de la tabla
    de vocabulario, y eso fallaba por los dos lados: quien las buscaba no las
    encontraba y quien no las buscaba se las encontraba de paso, con las
    respuestas a la vista antes de hacer el ejercicio."""

    @classmethod
    def setUpClass(cls):
        cls.destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(cls.destino, construir_sitio.cargar_config(),
                                  construir_sitio.cargar_textos())
        cls.dias = [d for d in construir_sitio.escritas(CAL)]

    def _pagina(self, d):
        return (self.destino / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html").read_text(encoding="utf-8")

    def test_toda_leccion_con_clave_la_pliega_y_la_enlaza(self):
        """El enlace donde se acaban los ejercicios, la clave plegada al final.
        Y las cuatro formas del curso cuentan: lección, repaso, cultura y
        simulacro.

        Los simulacros de la fase final estrenaron el caso que el generador no
        contemplaba: su apartado de corrección **menciona** un ejercicio
        («Задание 2, номер 11»), así que el corte caía en la clave misma y el
        enlace **no se ponía**, sin que nada fallara. Esta prueba lo cazó en
        tres días; el generador se arregló buscando el último corte que esté de
        verdad antes de la clave."""
        mirados = 0
        for d in self.dias:
            # Los tres tipos sin ejercicios quedan fuera, cada uno por su
            # motivo (ver `CON_CLAVE_DE_EJERCICIOS`). La lista se lee del
            # generador y no se copia aquí: dos copias de la misma regla es
            # como se descubre tarde que una de las dos se quedó vieja.
            if d.tipo not in construir_sitio.CON_CLAVE_DE_EJERCICIOS:
                continue
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            if "## Ответы" not in cuerpo:
                continue
            mirados += 1
            p = self._pagina(d)
            with self.subTest(dia=d.numero):
                self.assertIn('<div id="clave">', p)
                self.assertIn('id="clave-boton"', p)
                self.assertIn('<a href="#clave">', p)
                self.assertLess(p.index('<a href="#clave">'), p.index('<div id="clave">'),
                                "el enlace tiene que ir ANTES de la clave")
        self.assertGreater(mirados, 80, "casi todas las lecciones llevan clave")

    def test_los_dias_sin_ejercicios_no_pliegan_la_clave(self):
        """Un `examen` lleva la clave dentro de su apartado de corrección y un
        `proyecto` no tiene ejercicios: su `## Ответы` es un modelo, no una
        respuesta. Plegarlos dejaría un botón que abre algo a lo que no apunta
        ningún enlace, porque el enlace no se coloca donde no hay ejercicios.

        Lo cazó la suite al estrenarse los tres tipos en la unidad 11, y otra
        vez al estrenarse `reserva` en el día 365 — que es para lo que el
        conjunto está fijado: un tipo nuevo no puede colarse sin que alguien
        decida si su clave se pliega. El día 365 no tiene `## Ответы`, así que
        no hay nada que plegar."""
        vistos = []
        for d in self.dias:
            if d.tipo in construir_sitio.CON_CLAVE_DE_EJERCICIOS:
                continue
            p = self._pagina(d)
            vistos.append(d.tipo)
            with self.subTest(dia=d.numero, tipo=d.tipo):
                if d.tipo != "prueba":
                    self.assertNotIn('<div id="clave">', p)
                self.assertNotIn('<a href="#clave">', p)
        self.assertEqual({"prueba", "examen", "proyecto", "reserva"}, set(vistos))

    def test_el_enlace_cae_donde_se_acaban_los_ejercicios(self):
        """Y no al final del todo. Se busca por el CONTENIDO y no por el nombre
        del apartado, porque son tres: «Практика», «Мини-тест» y «Задание»."""
        casos = [(15, 2, "4. Практика", "5. Выход"),
                 (15, 6, "3. Мини-тест", "4. Разбор ошибок"),
                 (1, 6, "3. Мини-тест", "4. Разбор ошибок"),
                 (13, 7, "4. Задание", "5. Итог")]
        for semana, dia, ejercicios, siguiente in casos:
            p = self._pagina(plan.dia(CAL, semana, dia))
            with self.subTest(dia=f"{semana}/{dia}"):
                i = p.index('<p class="a-la-clave">')
                self.assertLess(p.index(ejercicios), i,
                                f"el enlace tiene que ir DESPUÉS de «{ejercicios}»")
                self.assertLess(i, p.index(siguiente),
                                f"y ANTES de «{siguiente}»")

    def test_el_titulo_del_apartado_cuenta_como_marca(self):
        """Un repaso titula «3. Мини-тест» y dentro solo dice «выберите
        правильный ответ»: mirando solo el cuerpo, el enlace caía antes del
        mini-test, y en la semana 1 no caía en ninguna parte."""
        for d in self.dias:
            if d.tipo != "repaso":
                continue
            p = self._pagina(d)
            with self.subTest(dia=d.numero):
                self.assertIn('<p class="a-la-clave">', p)
                self.assertLess(p.index("Мини-тест"), p.index('<p class="a-la-clave">'))

    def test_el_dia_de_prueba_no_pasa_por_aqui(self):
        """Tiene su propio envoltorio: el test contestable y la clave al
        terminar. Dos mecanismos sobre la misma clave se pisarían."""
        for d in self.dias:
            if d.tipo != "prueba":
                continue
            p = self._pagina(d)
            with self.subTest(dia=d.numero):
                self.assertNotIn('<div id="clave">', p)
                self.assertIn('id="prueba-clave"', p)

    def test_sin_javascript_la_clave_sigue_estando(self):
        """La versión sin guion tiene que ser la que sirve: una clave escondida
        que no se puede abrir sería una lección sin respuestas. Por eso nace
        visible y es el navegador quien la pliega, al revés que el resto del
        sitio."""
        p = self._pagina(plan.dia(CAL, 15, 2))
        self.assertNotIn('<div id="clave" hidden>', p)
        self.assertIn("pon(false); zona.hidden=false;", construir_sitio.CLAVE_SCRIPT)
        # Y el contenido de la clave sigue entero en el HTML.
        self.assertIn("два инфинитива", p)

    def test_el_enlace_abre_la_clave(self):
        """Un ancla que apunta a algo escondido no hace nada, y el lector se
        queda mirando la misma pantalla creyendo que está roto. Comprobado
        además en navegador en las tres formas de día."""
        self.assertIn('a[href="#clave"]', construir_sitio.CLAVE_SCRIPT)
        self.assertIn("location.hash==='#clave'", construir_sitio.CLAVE_SCRIPT)

    def test_una_pagina_sin_clave_no_se_toca(self):
        textos = construir_sitio.cargar_textos()["ru"]
        html_ = "<h2>1. Разминка (0–3 мин)</h2><p>Упражнение</p>"
        self.assertEqual(html_, construir_sitio._envolver_clave(html_, textos))

    def test_el_boton_lleva_los_dos_textos(self):
        """Los dos van en el HTML y no en el guion: traducirlos no toca código,
        y el botón dice la verdad desde el primer pintado."""
        L = construir_sitio.cargar_textos()["ru"]["leccion"]
        p = self._pagina(plan.dia(CAL, 15, 2))
        self.assertIn(f'data-ver="{html.escape(L["clave_ver"])}"', p)
        self.assertIn(f'data-ocultar="{html.escape(L["clave_ocultar"])}"', p)


class TestElAnuncioLateral(unittest.TestCase):
    """El bloque del margen derecho, en escritorio.

    Vive fuera de la columna de lectura, así que lo que se vigila es que no
    se meta dentro: ni en el flujo del texto (empujaría la lección) ni
    encima de él en una pantalla donde no quepa."""

    BLOQUE = "R-A-20290424-4"

    def test_no_va_en_las_paginas_que_se_salen_de_la_columna(self):
        """La portada y el mapa de unidades no lo llevan.

        Medido en Chromium a 1512 px antes de arreglarlo: el anuncio caía
        ENCIMA del contenido por 172 px en la portada y por 108 en el mapa,
        en los tres idiomas. El profesor lo vio en la portada; el mapa salió
        al barrer los demás tipos de página y nadie lo había reportado."""
        cfg = self._cfg(self.BLOQUE)
        for clase in construir_sitio.ANCHAS:
            with self.subTest(clase=clase):
                self.assertEqual(
                    "", construir_sitio.anuncio_lateral(cfg, f'<div class="{clase}">x</div>'),
                    f"una página con class={clase} no puede llevar el lateral")
        self.assertIn(
            self.BLOQUE, construir_sitio.anuncio_lateral(cfg, "<p>una lección normal</p>"),
            "una página de columna normal sí lo lleva")

    def test_se_va_al_bajar_y_no_se_queda_clavado(self):
        """`absolute` y no `fixed`, para que el lector lo deje atrás.

        Lo preguntó el profesor: «¿por qué la barra derecha no tiene para
        cerrar?». La X de la barra de abajo la pone Yandex, porque Floor Ad
        es un formato suyo para ir encima del contenido; un Banner no la
        lleva porque se va solo al bajar. Estando `fixed` le habíamos dado
        el comportamiento de una capa encima SIN su salida.

        Medido en Chromium a 1512 px: con `fixed` seguía en `top:66` tras
        bajar 2.500 px; con `absolute` pasa a -2.434 y desaparece."""
        css = construir_sitio.CSS
        regla = re.search(r"\.lateral\{display:block;([^}]*)\}", css)
        self.assertIsNotNone(regla, "no se encontró la regla del lateral en escritorio")
        self.assertIn("position:absolute", regla.group(1))
        self.assertNotIn(
            "position:fixed", regla.group(1),
            "clavado en la esquina y sin X, el lector no puede quitárselo en toda la lección")

    def test_la_clase_se_compara_entera(self):
        """`class="mapa anima"` cuenta y `class="mapamundi"` no.

        Con un `in` a secas, una clase futura que EMPIECE por una de éstas
        se quedaría sin anuncio y nadie lo notaría: el lateral no sale, y no
        salir es justamente lo normal en 6 de las 377 páginas."""
        cfg = self._cfg(self.BLOQUE)
        for cuerpo, lo_lleva in [('<div class="mapa anima">x</div>', False),
                                 ('<div class="anima mapa">x</div>', False),
                                 ('<div class="mapamundi">x</div>', True),
                                 ('<div class="portadas">x</div>', True)]:
            with self.subTest(cuerpo=cuerpo):
                hay = bool(construir_sitio.anuncio_lateral(cfg, cuerpo))
                self.assertEqual(lo_lleva, hay)

    def test_toda_clase_mas_ancha_que_la_columna_esta_declarada(self):
        """La guarda que mira al futuro, y la que de verdad importa.

        `ANCHAS` es una lista escrita a mano, así que el día que alguien
        ensanche un tercer bloque el lateral volvería a caerle encima. Esto
        lee el CSS, busca lo que se sale de `--ancho` y exige que esté
        declarado. No se puede medir al construir: aquí no hay navegador."""
        css = construir_sitio.CSS
        ancho = float(re.search(r"--ancho:\s*([\d.]+)rem", css).group(1))
        culpables = set()
        # (a) lo que ensancha el envoltorio de la pagina
        for m in re.finditer(r"(\w*)\.([a-z-]+)\)?\s*>?\s*\.envoltorio\{([^{}]*)\}", css):
            # La CABECERA es ancha a proposito desde el 2026-10-26 y el lateral
            # arranca por debajo de ella (`top:calc(--alto-cabecera + 1.2rem)`),
            # asi que no se tocan. Lo que importa es el cuerpo de la pagina.
            if m.group(1) == "header":
                continue
            mx = re.search(r"max-width:\s*([\d.]+)rem", m.group(3))
            if mx and float(mx.group(1)) > ancho:
                culpables.add(m.group(2))
        # (b) lo que se centra sobre la VENTANA y no sobre su padre
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            cuerpo = m.group(2)
            if "left:50%" in cuerpo and "translate:-50%" in cuerpo \
                    and "position:fixed" not in cuerpo:
                mx = re.search(r"width:min\(([\d.]+)rem", cuerpo)
                if mx and float(mx.group(1)) > ancho:
                    for sel in m.group(1).split(","):
                        hoja = sel.strip().split()[-1]
                        if hoja.startswith("."):
                            culpables.add(hoja.lstrip(".").split(":")[0])
        self.assertTrue(culpables, "la búsqueda no encontró nada: el patrón se quedó viejo")
        self.assertLessEqual(
            culpables, set(construir_sitio.ANCHAS),
            f"estas clases se salen de la columna de {ancho}rem y no están en ANCHAS: "
            f"{sorted(culpables - set(construir_sitio.ANCHAS))}. El lateral les caería encima.")

    def _cfg(self, lateral):
        cfg = copy.deepcopy(construir_sitio.cargar_config())
        cfg["adsense"] = {"cliente": "", "bloques": {}}
        cfg["analitica"] = {"google": ""}
        cfg["yandex"] = {"bloques": {"pie": "R-A-x", "lateral": lateral}, "flotantes": []}
        return cfg

    def _con(self, lateral):
        cfg = self._cfg(lateral)
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, construir_sitio.cargar_textos())
        return destino

    def test_va_fuera_del_cuerpo_y_solo_donde_hay_anuncios(self):
        destino = self._con(self.BLOQUE)
        leccion = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn(f'<aside class="lateral" aria-hidden="true">', leccion)
        self.assertIn(self.BLOQUE, leccion)
        # Fuera de <main>: dentro empujaría la lección hacia abajo.
        self.assertGreater(leccion.index('class="lateral"'), leccion.index("</main>"))
        for limpia in ("privacy.html", "kontakt.html"):
            self.assertNotIn(self.BLOQUE, (destino / limpia).read_text(encoding="utf-8"), limpia)

    def test_sin_bloque_no_queda_un_aside_vacio(self):
        leccion = (self._con("") / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertNotIn('class="lateral"', leccion)

    def test_nace_oculto_y_el_corte_deja_sitio_de_verdad(self):
        """La cuenta que decide si el lateral se monta encima del texto.

        Por debajo del corte no se dibuja; justo en el corte tiene que quedar
        un ancho utilizable. Si alguien baja el umbral o ensancha la columna
        sin mirar, el anuncio se comería el margen y después la lección — y
        eso no se ve hasta abrirlo en una pantalla de ese tamaño."""
        css = construir_sitio.CSS
        self.assertIn(".lateral{display:none}", css,
                      "tiene que nacer oculto: sin el corte se dibuja en el móvil")
        ancho = float(re.search(r"--ancho:(\d+(?:\.\d+)?)rem", css).group(1))
        corte = float(re.search(r"@media\(min-width:(\d+(?:\.\d+)?)rem\)[^{]*\{\s*\.lateral\{display:block",
                                css).group(1))
        aire = float(re.search(r"width:min\(300px,calc\(50vw - var\(--ancho\)/2 - (\d+(?:\.\d+)?)rem\)\)",
                               css).group(1))
        libre = (corte / 2 - ancho / 2 - aire) * 16   # px disponibles en el corte
        self.assertGreaterEqual(libre, 160,
                                f"en el corte quedan {libre:.0f}px: no entra ni un rascacielos")

    def test_el_corte_es_solo_por_ancho_para_que_entre_el_ipad(self):
        """El iPad apaisado (1133 a 1366px) tiene que ver el lateral: lo pidió
        el profesor y ahí el margen existe igual que en un portátil.

        Se probó con `pointer:fine` para dejarlo fuera —porque ahí se junta
        con el Floor Ad de `touch`— y se descartó: los dos conviven a
        propósito, ninguno tapa texto. Esta prueba está para que el corte no
        vuelva a estrecharse sin que esa decisión se relea."""
        regla = re.search(r"@media([^{]*)\{\s*\.lateral\{display:block", construir_sitio.CSS).group(1)
        self.assertNotIn("pointer", regla, "el iPad apaisado tiene que entrar")
        corte = float(re.search(r"min-width:(\d+(?:\.\d+)?)rem", regla).group(1))
        self.assertLessEqual(corte * 16, 1133, "el iPad mini apaisado mide 1133px")


class TestElAnuncioFlotante(unittest.TestCase):
    """El Floor Ad: la barra fija al borde de la pantalla.

    No es una ranura del texto, así que lo que se vigila es distinto: que la
    llamada lleve `type` y `platform` y NO un contenedor, que aparezca solo
    donde ya hay anuncios, y que un valor inventado en el YAML no acabe
    dentro de un `<script>`."""

    BLOQUE = "R-A-20290424-3"

    def _con(self, flotantes, bloques=None):
        cfg = copy.deepcopy(construir_sitio.cargar_config())
        cfg["adsense"] = {"cliente": "", "bloques": {}}
        cfg["analitica"] = {"google": ""}
        cfg["yandex"] = {"bloques": bloques or {}, "flotantes": flotantes}
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, construir_sitio.cargar_textos())
        return destino

    def _flotante(self, **cambios):
        base = {"id": self.BLOQUE, "tipo": "floorAd", "plataforma": "touch"}
        base.update(cambios)
        return [base]

    def test_la_llamada_lleva_tipo_y_plataforma_y_no_contenedor(self):
        """Un Floor Ad se posiciona solo: con `renderTo` Yandex lo metería en
        un hueco del texto, y un `<div>` vacío dejaría un agujero."""
        p = (self._con(self._flotante(), {"pie": "R-A-20290424-2"})
             / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn(f'"blockId":"{self.BLOQUE}","type":"floorAd","platform":"touch"', p)
        self.assertNotIn(f"yandex_rtb_{self.BLOQUE}", p)

    def test_sale_donde_hay_anuncios_y_no_donde_no(self):
        """La privacidad, el contacto y los documentos del programa no llevan
        publicidad; una barra fija encima sería publicidad igual."""
        destino = self._con(self._flotante(), {"pie": "R-A-20290424-2"})
        self.assertIn(self.BLOQUE, (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8"))
        for limpia in ("privacy.html", "kontakt.html", "test.html"):
            self.assertNotIn(self.BLOQUE, (destino / limpia).read_text(encoding="utf-8"), limpia)

    def test_un_flotante_solo_tambien_trae_el_cargador(self):
        """Sin `context.js` la barra no se dibuja, y no avisa."""
        p = (self._con(self._flotante()) / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn("ads/system/context.js", p)
        self.assertEqual(p.count("ads/system/context.js"), 1)

    def test_un_valor_inventado_no_llega_al_script(self):
        """Va dentro de un `<script>`, donde html.escape no protege: una
        comilla cerraría la llamada. Ante la duda no se escribe nada."""
        cfg = copy.deepcopy(construir_sitio.cargar_config())
        for malo in (self._flotante(tipo="popup"),
                     self._flotante(plataforma="tv"),
                     self._flotante(id=""),
                     ["no soy un diccionario"],
                     []):
            cfg["yandex"] = {"bloques": {}, "flotantes": malo}
            self.assertEqual(construir_sitio.anuncios_flotantes(cfg), "", repr(malo))
        # Lo que importa no es que desaparezcan ciertas palabras —las letras
        # sueltas dentro de una cadena JSON son inertes— sino que no se pueda
        # SALIR de la cadena: sin comillas, espacios ni paréntesis no hay
        # forma de cerrar el valor y escribir código detrás.
        cfg["yandex"] = {"bloques": {}, "flotantes": self._flotante(id='x" onload="alert(1)')}
        salida = construir_sitio.anuncios_flotantes(cfg)
        cfg["yandex"] = {"bloques": {}, "flotantes": self._flotante(id="limpio")}
        limpia = construir_sitio.anuncios_flotantes(cfg)
        self.assertIn('"blockId":"xonloadalert1"', salida)
        self.assertEqual(salida.count('"'), limpia.count('"'),
                         "el veneno no puede añadir ni una comilla")
        self.assertEqual(salida.replace("xonloadalert1", "limpio"), limpia,
                         "la llamada tiene que quedar idéntica salvo el id saneado")

    def test_no_hay_dos_bloques_para_la_misma_plataforma(self):
        """`touch` no sale en escritorio y `desktop` no sale en móvil, así que
        los dos conviven sin pisarse — pero DOS de la misma plataforma sí se
        pisarían, y serían dos barras al mismo borde de la pantalla.

        Cada plataforma necesita su propio bloque creado en el panel: el id
        es lo que Yandex mira, no el `platform` que le mandemos."""
        flotantes = (construir_sitio.cargar_config().get("yandex") or {}).get("flotantes") or []
        plataformas = [f["plataforma"] for f in flotantes]
        self.assertEqual(len(plataformas), len(set(plataformas)), plataformas)
        self.assertEqual(len({f["id"] for f in flotantes}), len(flotantes),
                         "el mismo id en dos plataformas no es una colocación válida")


class TestElAdsTxt(unittest.TestCase):
    """Las líneas con las que cada red cobra el inventario del sitio.

    Lo que se vigila es que un renglón mal escrito no se publique: acá un
    error no rompe la página —hace algo peor, deja el archivo inválido y
    entonces NO PAGA NINGUNA red, en silencio—."""

    def _cfg(self, **cambios):
        cfg = copy.deepcopy(construir_sitio.cargar_config())
        cfg.update(cambios)
        return cfg

    def test_sin_nada_no_se_escribe_el_archivo(self):
        """Un ads.txt vacío es peor que ninguno."""
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir_ads_txt(
            self._cfg(adsense={"cliente": "", "bloques": {}}, ads_txt=[]), destino)
        self.assertFalse((destino / "ads.txt").exists())

    def test_las_lineas_de_otra_red_se_suman_a_la_de_adsense(self):
        """Conviven en el mismo archivo: no es «una red, un ads.txt»."""
        lineas = construir_sitio.lineas_de_ads_txt(self._cfg(
            adsense={"cliente": "ca-pub-123", "bloques": {}},
            ads_txt=["ezoic.com, 99999, DIRECT, 8a85b64e4e6b0e67"]))
        self.assertEqual(lineas, ["google.com, pub-123, DIRECT, f08c47fec0942fa0",
                                  "ezoic.com, 99999, DIRECT, 8a85b64e4e6b0e67"])

    def test_una_linea_rota_no_llega_al_archivo(self):
        """Sale de un fichero que edita una persona a mano. Lo que no tenga la
        forma de una línea de ads.txt se descarta; las buenas siguen."""
        malas = ["basura sin comas", "ezoic.com, 1", "ezoic.com, 1, QUIZAS",
                 "<script>alert(1)</script>", ""]
        lineas = construir_sitio.lineas_de_ads_txt(self._cfg(
            adsense={"cliente": "", "bloques": {}},
            ads_txt=malas + ["ezoic.com, 77, RESELLER, abc123"]))
        self.assertEqual(lineas, ["ezoic.com, 77, RESELLER, abc123"])

    def test_no_se_repite_una_linea(self):
        lineas = construir_sitio.lineas_de_ads_txt(self._cfg(
            adsense={"cliente": "ca-pub-123", "bloques": {}},
            ads_txt=["google.com, pub-123, DIRECT, f08c47fec0942fa0",
                     "ezoic.com, 5, DIRECT", "ezoic.com, 5, DIRECT"]))
        self.assertEqual(lineas, ["google.com, pub-123, DIRECT, f08c47fec0942fa0",
                                  "ezoic.com, 5, DIRECT"])

    def test_el_archivo_publicado_hoy_sigue_igual(self):
        """Con `ads_txt` vacío —como está hoy— el archivo no cambia ni un byte
        respecto de lo que AdSense ya tiene rastreado."""
        self.assertEqual(
            (RAIZ / "docs" / "ads.txt").read_text(encoding="utf-8"),
            "google.com, pub-6339208855562328, DIRECT, f08c47fec0942fa0\n")


class TestLaVerificacionDeLosBuscadores(unittest.TestCase):
    """La etiqueta con la que Yandex Webmaster y Search Console comprueban que
    el sitio es tuyo.

    Es la puerta de entrada al buscador de Yandex, que para un curso escrito
    en ruso pesa más que Google. Lo que se vigila son las tres cosas que se
    rompen sin avisar: que la etiqueta no llegue a la portada (y la
    verificación falle sin decir por qué), que se repita en las 394 páginas, y
    que una cadena mal escrita en el YAML rompa el <head> entero."""

    def _con(self, **verificacion):
        cfg = copy.deepcopy(construir_sitio.cargar_config())
        cfg["adsense"] = {"cliente": "", "bloques": {}}
        cfg["yandex"] = {"bloques": {}}
        cfg["analitica"] = {"google": ""}
        cfg["verificacion"] = verificacion
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, construir_sitio.cargar_textos())
        return destino

    def test_sin_codigo_no_se_escribe_ninguna_etiqueta(self):
        portada = (self._con() / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("yandex-verification", portada)
        self.assertNotIn("google-site-verification", portada)

    def test_el_codigo_llega_a_la_portada_de_los_tres_idiomas(self):
        """Yandex mira la raíz del sitio, pero la portada en español y en
        inglés son portadas igual: si alguien verifica `/es/`, tiene que
        encontrarla."""
        destino = self._con(yandex="a1b2c3d4e5f6a7b8")
        for carpeta in ("", "es", "en"):
            portada = (destino / carpeta / "index.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="yandex-verification" content="a1b2c3d4e5f6a7b8">',
                          portada, carpeta or "ru")

    def test_no_se_repite_en_las_lecciones(self):
        """Son 394 páginas y los buscadores solo miran la portada: repetirla
        serían 394 copias de una etiqueta que ningún lector lee."""
        destino = self._con(yandex="a1b2c3d4e5f6a7b8")
        for hoja in ("semana-01/dia-1.html", "kurs.html", "privacy.html"):
            self.assertNotIn("yandex-verification",
                             (destino / hoja).read_text(encoding="utf-8"), hoja)

    def test_los_dos_buscadores_conviven(self):
        destino = self._con(yandex="a1b2c3d4e5f6a7b8", google="ZZZ_codigo-de-google")
        portada = (destino / "index.html").read_text(encoding="utf-8")
        self.assertIn('name="yandex-verification" content="a1b2c3d4e5f6a7b8"', portada)
        self.assertIn('name="google-site-verification" content="ZZZ_codigo-de-google"', portada)

    def test_un_codigo_con_comillas_no_rompe_la_portada(self):
        """Sale de un fichero que edita una persona a mano y se escribe dentro
        de un atributo. Ante la duda no se escribe la etiqueta: una
        verificación que falla se repite, un <head> roto se lleva la portada."""
        for veneno in ('" onload="alert(1)', "a b", "<script>", "x" * 200, ""):
            portada = (self._con(yandex=veneno) / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("yandex-verification", portada, repr(veneno))

    def test_no_carga_nada_de_terceros(self):
        """Es texto dentro del HTML, no un script: no toca la política de
        privacidad ni enciende el aviso de cookies."""
        portada = (self._con(yandex="a1b2c3d4e5f6a7b8") / "index.html").read_text(encoding="utf-8")
        for rastro in ("googlesyndication", "context.js", "googletagmanager", 'id="cookies"'):
            self.assertNotIn(rastro, portada, rastro)


class TestLaRedDeYandex(unittest.TestCase):
    """РСЯ, la otra mitad del público.

    AdSense no sirve anuncios a usuarios dentro de Rusia desde marzo de 2022 y
    este curso está escrito en ruso, así que una parte grande de los lectores
    cae justo en ese hueco. Lo que estas pruebas vigilan no es el dinero sino
    las dos cosas que se rompen en silencio: que se cargue algo de terceros
    cuando la política de privacidad dice que no, y que dos redes se peleen por
    el mismo hueco."""

    BLOQUE = "R-A-20290424-1"

    def setUp(self):
        self.textos = construir_sitio.cargar_textos()
        self.cfg = construir_sitio.cargar_config()

    def _con(self, yandex=None, adsense=None):
        cfg = copy.deepcopy(self.cfg)
        cfg["adsense"] = adsense or {"cliente": "", "bloques": {}}
        cfg["analitica"] = {"google": ""}
        cfg["yandex"] = {"bloques": yandex or {}}
        destino = pathlib.Path(tempfile.mkdtemp())
        construir_sitio.construir(destino, cfg, self.textos)
        return destino

    def test_apagado_no_carga_nada_de_yandex(self):
        """Vacío = cero scripts de terceros, que es lo que deja que la política
        de privacidad diga la verdad."""
        p = (self._con() / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        for rastro in ("context.js", "yaContextCb", "yandex_rtb"):
            self.assertNotIn(rastro, p, rastro)

    def test_el_cargador_va_una_sola_vez_aunque_haya_tres_bloques(self):
        """`context.js` se instala una vez por página y sirve para todos los
        huecos. Tres copias serían tres descargas del mismo guion."""
        p = (self._con({"cabecera": self.BLOQUE, "dentro": self.BLOQUE,
                        "pie": self.BLOQUE}) / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertEqual(p.count("ads/system/context.js"), 1)
        self.assertEqual(p.count('class="anuncio"'), 3)

    def test_el_contenedor_y_el_render_apuntan_al_mismo_id(self):
        """Si el `renderTo` no casa con el id del `<div>`, Yandex no pinta nada
        y la página se queda con un hueco mudo: no falla, no avisa."""
        p = (self._con({"pie": self.BLOQUE}) / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        destino = f"yandex_rtb_{self.BLOQUE}"
        self.assertIn(f'<div id="{destino}"></div>', p)
        self.assertIn(f'"renderTo":"{destino}"', p)
        self.assertIn(f'"blockId":"{self.BLOQUE}"', p)

    def test_un_hueco_una_red(self):
        """Dos anuncios en el mismo contenedor no es una opción. Con los dos
        identificadores puestos manda Yandex, porque AdSense funciona en
        anuncios automáticos y no usa estas tres ranuras."""
        destino = self._con({"pie": self.BLOQUE},
                            adsense={"cliente": "ca-pub-1", "bloques": {"pie": "333"}})
        p = (destino / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertIn("yandex_rtb", p)
        self.assertNotIn('data-ad-slot="333"', p)

    def test_enciende_el_aviso_de_cookies_y_la_politica(self):
        """Cargar una red de publicidad y no decirlo es exactamente la forma de
        que la política de privacidad mienta."""
        destino = self._con({"pie": self.BLOQUE})
        self.assertIn('id="cookies"', (destino / "index.html").read_text(encoding="utf-8"))
        priv = (destino / "es" / "privacy.html").read_text(encoding="utf-8")
        self.assertIn(self.textos["es"]["privacidad"]["anuncios_yandex"][:40], priv)
        self.assertIn("yandex.ru/support", priv, "hace falta el enlace para desactivar")
        sin = (self._con() / "es" / "privacy.html").read_text(encoding="utf-8")
        self.assertNotIn(
            "Yandex", sin,
            "sin la red configurada no se la nombra en ninguna parte de la página, "
            "ni en un comentario del CSS: el CSS va en línea en las 377")

    def test_el_identificador_no_puede_inyectar_codigo(self):
        """El identificador sale de un YAML que edita una persona a mano y se
        escribe DENTRO de un `<script>`, donde `html.escape` no protege de
        nada: una comilla cerraría la llamada. Por eso se limpia a lo que un
        bloque de РСЯ puede ser."""
        sucio = construir_sitio._anuncio_yandex('R-A-1"});alert(1);//<script>')
        # Las letras sobreviven y no pasa nada: lo que no puede sobrevivir es
        # un carácter que cierre la cadena, la llamada o la etiqueta.
        for malo in ('"', "'", "}", ")", ";", "/", "<", ">", " "):
            self.assertNotIn(malo, sucio.split('"blockId":"')[1].split('"')[0],
                             f"el identificador deja pasar {malo!r}")
        self.assertEqual(sucio.count("<script>"), 1, "no se puede abrir un segundo script")

    def test_los_tres_idiomas_tienen_el_texto_de_la_politica(self):
        for i in ("ru", "es", "en"):
            self.assertTrue(self.textos[i]["privacidad"]["anuncios_yandex"].strip(), i)


class TestLaTipografia(unittest.TestCase):
    """Literata y Onest, servidas desde este dominio.

    El profesor preguntó si la fuente no era aburrida, y lo era por una razón
    concreta: el sitio no cargaba NINGUNA. El cuerpo decía `ui-serif, Georgia,
    "Times New Roman"` y los títulos `ui-sans-serif, system-ui`, así que en
    Windows y en Android el cirílico caía en Times o en una fallback mediocre
    —la cara de un libro de texto de 1998— mientras que en iPhone caía en New
    York y se veía bien. El sitio se veía peor justo en los aparatos del
    público al que va dirigido, y eso no se ve desde un Mac.

    Estas pruebas no construyen el sitio: `caras()` es una función pura y las
    rutas se resuelven contra el disco. Así son baratas y se pueden correr sin
    esperar una construcción entera."""

    FUENTES = RAIZ / "docs" / "fonts"

    def test_cada_cara_nombra_un_fichero_que_existe(self):
        nombres = re.findall(r"url\(\{raiz\}/fonts/([^)]+)\)", construir_sitio.CARAS)
        self.assertTrue(nombres, "CARAS no declara ninguna @font-face")
        for n in nombres:
            self.assertTrue((self.FUENTES / n).exists(), f"falta docs/fonts/{n}")

    def test_las_rutas_resuelven_desde_las_tres_profundidades(self):
        """Es el fallo que esta suite ya cazó TRES veces por el mismo motivo:
        una ruta escrita sin tener en cuenta en qué carpeta está la página —el
        conmutador de idioma, las tarjetas del mapa de unidades y los destinos
        del probador—. Y aquí no lo cazaría nadie más: `revisar_adsense.py`
        mira `href=` y `src=`, no los `url()` de una hoja de estilo."""
        for pagina, raiz in (("docs/index.html", "."),
                             ("docs/es/index.html", ".."),
                             ("docs/en/index.html", ".."),
                             ("docs/semana-01/dia-1.html", "..")):
            base = (RAIZ / pagina).parent
            for u in re.findall(r"url\(([^)]+)\)", construir_sitio.caras(raiz)):
                self.assertTrue((base / u).resolve().exists(),
                                f"desde {pagina} la fuente {u} no resuelve")

    def test_cada_cara_trae_su_unicode_range(self):
        """Sin `unicode-range` el navegador se baja las diez caras en cuanto
        pinta la página. Con él, una lección rusa no toca el latino hasta que
        encuentra el primer ejemplo español."""
        for bloque in construir_sitio.CARAS.split("@font-face")[1:]:
            self.assertIn("unicode-range", bloque)
            self.assertIn("font-display:swap", bloque)

    def test_hay_cursiva_de_verdad(self):
        """El curso pone TODOS los ejemplos españoles en <em>. Sin cursiva
        real el navegador inclina la redonda y deja medio curso sucio."""
        self.assertIn("font-style:italic", construir_sitio.CARAS)

    def test_no_se_enlaza_a_google_fonts(self):
        """Dos razones y ninguna es manía: la política de privacidad de este
        sitio promete que sin anuncios no se carga nada de terceros, y un
        enlace a fonts.googleapis.com la volvería mentira; y hay sentencias
        alemanas que multan por incrustar Google Fonts, porque manda la IP del
        visitante a Google. Alemania es uno de los países del público."""
        for dominio in ("fonts.googleapis.com", "fonts.gstatic.com"):
            self.assertNotIn(dominio, construir_sitio.CARAS)
            self.assertNotIn(dominio, construir_sitio.CSS)

    def test_las_pilas_empiezan_por_la_fuente_propia(self):
        self.assertIn("font:400 17px/1.65 Literata,", construir_sitio.CSS)
        self.assertIn("h1,h2,h3{font-family:Onest,", construir_sitio.CSS)

    def test_la_hoja_no_se_queda_con_el_marcador_sin_resolver(self):
        """`CSS` no puede pasar por `.format()` —está llena de llaves de CSS—,
        así que las caras se concatenan con `caras(raiz)`. Si alguien las
        metiera dentro de `CSS`, el `{raiz}` llegaría literal al navegador y
        ninguna fuente cargaría, sin que nada fallara."""
        self.assertNotIn("{raiz}", construir_sitio.CSS)
        self.assertNotIn("{raiz}", construir_sitio.caras(".."))



class TestElIcono(unittest.TestCase):
    """La eñe de la pestaña: existe, se declara bien y resuelve desde todas.

    El sitio no tuvo ninguna marca hasta el 2026-10-29. Al quitar el nombre del
    autor el 27 se quedó sin firma, y en la pestaña salía el globo gris; lo
    destapó el editor del CMP de AdSense, que pide un logotipo.

    Estas pruebas no construyen el sitio: `_iconos()` es una función pura y las
    rutas se resuelven contra el disco."""

    IMG = RAIZ / "docs" / "img"
    PAGINAS = (("docs/index.html", "."),
               ("docs/es/index.html", ".."),
               ("docs/en/index.html", ".."),
               ("docs/semana-01/dia-1.html", ".."),
               ("docs/semana-53/dia-1.html", ".."))

    def test_los_tres_cuadrados_estan_y_son_cuadrados(self):
        from PIL import Image
        for nombre, lado in construir_sitio_iconos_esperados().items():
            ruta = self.IMG / nombre
            self.assertTrue(ruta.exists(), f"falta docs/img/{nombre}: corre scripts/icono.py")
            with Image.open(ruta) as im:
                self.assertEqual(im.size, (lado, lado), nombre)

    def test_el_sizes_declarado_es_el_tamano_de_verdad(self):
        """Un `sizes="32x32"` sobre un PNG de 64 hace que el navegador elija
        mal entre los dos iconos, y no falla nada: solo sale borroso."""
        from PIL import Image
        for nombre, medida in construir_sitio.ICONOS:
            with Image.open(self.IMG / nombre) as im:
                ancho, alto = im.size
            self.assertEqual(f"{ancho}x{alto}", medida, nombre)

    def test_las_rutas_resuelven_desde_todas_las_profundidades(self):
        """Es el fallo que esta suite ya cazó CUATRO veces por el mismo motivo
        —el conmutador de idioma, las tarjetas del mapa, los destinos del
        probador y las fuentes—: una ruta escrita sin tener en cuenta en qué
        carpeta está la página."""
        for pagina, raiz in self.PAGINAS:
            base = (RAIZ / pagina).parent
            enlaces = re.findall(r'href="([^"]+icono[^"]*)"', construir_sitio._iconos(raiz))
            self.assertTrue(enlaces, raiz)
            for u in enlaces:
                self.assertTrue((base / u).resolve().exists(),
                                f"desde {pagina} el icono {u} no resuelve")

    def test_las_paginas_publicadas_lo_llevan(self):
        """Lo anterior prueba el ayudante; esto prueba que está enchufado. Es
        lo que de verdad sirve el dominio."""
        for pagina, raiz in self.PAGINAS:
            html_ = (RAIZ / pagina).read_text(encoding="utf-8")
            self.assertIn(f'<link rel="icon" type="image/png" sizes="32x32" href="{raiz}/img/icono-32.png">',
                          html_, pagina)
            self.assertIn(f'<link rel="apple-touch-icon" href="{raiz}/img/icono-180.png">',
                          html_, pagina)

    def test_sin_los_archivos_no_se_declara_nada(self):
        """Un icono que da 404 deja la pestaña igual de gris y de paso mete una
        petición fallida en cada una de las 391 páginas."""
        with tempfile.TemporaryDirectory() as vacio:
            antes = construir_sitio.DOCS
            try:
                construir_sitio.DOCS = pathlib.Path(vacio)
                self.assertEqual(construir_sitio._iconos("."), "")
            finally:
                construir_sitio.DOCS = antes

    def test_la_elle_se_lee_a_32_px(self):
        """Lo que distingue una eñe de una ene es la tilde, y a 32 px son dos
        filas de píxeles. Dibujar el icono DIRECTAMENTE a ese lado la aplana
        hasta ser un guión —el cuerpo de letra es un entero y el ajuste cae por
        debajo del que toca—, así que los tres salen del mismo dibujo grande.

        Se mide donde la tilde tiene que estar: el tercio de arriba del glifo
        trae crema, y la fila de en medio trae DOS trazos con un hueco."""
        from PIL import Image
        import icono as modulo_icono
        with Image.open(self.IMG / "icono-32.png") as abierta:
            im = abierta.convert("RGB")
        claro = [[sum(im.getpixel((x, y))) > 450 for x in range(32)] for y in range(32)]
        filas = [y for y, f in enumerate(claro) if any(f)]
        self.assertTrue(filas, "el icono de 32 px está vacío")
        arriba, abajo = filas[0], filas[-1]
        # Medido: 0,69 del alto. El suelo va por debajo de eso y no en el
        # 0,72 de `PARTE`, porque el umbral deja fuera las filas del borde
        # suavizado; lo que se fija es que no se encoja, no el número exacto.
        self.assertGreater(len(filas) / 32, 0.6, "la letra ocupa menos de medio cuadrado")
        tercio = claro[arriba + (abajo - arriba) // 6]
        self.assertTrue(any(tercio), "no hay tilde en el tercio de arriba")
        medio = claro[(arriba + abajo) // 2 + (abajo - arriba) // 4]
        trazos = sum(1 for x in range(1, 32) if medio[x] and not medio[x - 1])
        self.assertEqual(trazos, 2, "la ene no enseña sus dos trazos")
        self.assertEqual(modulo_icono.ACENTO, (176, 63, 38))


def construir_sitio_iconos_esperados():
    import icono
    return dict(icono.TAMANOS)



class TestLaFirmaDelProfesor(unittest.TestCase):
    """`revisado:` es una FIRMA, no una medición, y el sitio le hace caso.

    La regla 6 dice que el generador escribe `revisado: false` y que lo pone en
    `true` el profesor al leer la lección. Nada mide que alguien la haya leído
    y nada puede; lo que sí se puede cuidar es que firmar sea barato y que la
    firma signifique algo en la página. Si el aviso de «Черновик» dejara de
    salir del frontmatter, marcar lecciones no cambiaría nada y nadie se
    enteraría: la lección seguiría viéndose igual."""

    def setUp(self):
        self.cal = plan.cargar()

    def test_marcar_toca_una_linea_y_nada_mas(self):
        """No se usa `yaml.dump`: reordenaría las claves y se llevaría por
        delante las comillas de `tema_es`. Es la razón por la que
        `poner_dominio.py` edita con una expresión regular."""
        import revisado
        with tempfile.TemporaryDirectory() as tmp:
            # Se parte de una lección de verdad —para que el frontmatter tenga
            # sus comillas y su orden— pero la bandera se pone en `false` aquí,
            # y no se da por hecho que alguna lo esté. La primera versión leía
            # el archivo tal cual y se puso en rojo el mismo día, cuando el
            # profesor firmó las 365: medía el CONTENIDO del curso en vez del
            # código, que es justo lo que esta prueba existe para no hacer.
            ruta = pathlib.Path(tmp) / "dia-1.md"
            ruta.write_text((RAIZ / "curso" / "semana-04" / "dia-1.md")
                            .read_text(encoding="utf-8"), encoding="utf-8")
            revisado.marcar(ruta, False)
            original = ruta.read_text(encoding="utf-8")
            self.assertIn("revisado: false", original)

            self.assertTrue(revisado.marcar(ruta, True))
            self.assertFalse(revisado.marcar(ruta, True), "marcar dos veces no cambia nada")
            tocado = ruta.read_text(encoding="utf-8")
            distintas = [(a, b) for a, b in zip(original.split("\n"), tocado.split("\n")) if a != b]
            self.assertEqual(distintas, [("revisado: false", "revisado: true")])

            revisado.marcar(ruta, False)
            self.assertEqual(ruta.read_text(encoding="utf-8"), original,
                             "deshacer tiene que dejar el archivo igual byte a byte")

    def test_entiende_las_tres_formas_de_nombrar_un_dia(self):
        """`15-3` y `101-120` se escriben igual y significan cosas distintas."""
        import revisado
        self.assertEqual(revisado._numeros(["105"], self.cal), [105])
        self.assertEqual(revisado._numeros(["15-3"], self.cal), [101])
        self.assertEqual(revisado._numeros(["101-104"], self.cal), [101, 102, 103, 104])
        # El caso que obliga a decidir: «1-7» es la semana 1 día 7 y no el
        # tramo del 1 al 7. Da igual cuál se elija —los dos acaban en el 7—
        # pero elegir el tramo marcaría SEIS lecciones que nadie pidió.
        self.assertEqual(revisado._numeros(["1-7"], self.cal), [7])
        with self.assertRaises(SystemExit):
            revisado._numeros(["400"], self.cal)
        with self.assertRaises(SystemExit):
            revisado._numeros(["lunes"], self.cal)

    def test_la_siguiente_sin_revisar_es_la_primera_sin_revisar(self):
        """Es lo único que hay que contestar para seguir leyendo, y por eso el
        informe la nombra con su dirección en el sitio."""
        import revisado
        escritas = [d for d in plan.dias(self.cal)
                    if revisado._leer(d.ruta) is not None]
        self.assertTrue(escritas)
        pendientes = [d for d in escritas if not revisado._leer(d.ruta)]
        if pendientes:
            self.assertEqual(pendientes[0].numero,
                             min(d.numero for d in pendientes))

    def test_el_aviso_de_borrador_sigue_a_la_bandera(self):
        """El contrato entero: sin esto, firmar no cambia la página."""
        import revisado
        aviso = self.textos_ru["borrador"]
        miradas = 0
        for d in plan.dias(self.cal):
            estado = revisado._leer(d.ruta)
            publicada = RAIZ / "docs" / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html"
            if estado is None or not publicada.exists():
                continue
            html_ = publicada.read_text(encoding="utf-8")
            if estado:
                self.assertNotIn(aviso, html_, f"{d.etiqueta} está revisada y sale como borrador")
            else:
                self.assertIn(aviso, html_, f"{d.etiqueta} es borrador y no lo dice")
            miradas += 1
        self.assertGreater(miradas, 300)

    @property
    def textos_ru(self):
        return construir_sitio.cargar_textos()["ru"]["leccion"]



class TestElDibujoYElProgresoDelMapa(unittest.TestCase):
    """Lo que el mapa de unidades ganó el 2026-10-29: un dibujo por tarjeta,
    la barra midiendo lo del LECTOR y el efecto al aparecer.

    Se llamaba `TestElMapaDeUnidades`, igual que la clase de más arriba, y en
    Python la segunda definición gana: las SIETE pruebas de aquella —una
    tarjeta por unidad, su episodio, el enlace a la primera lección, las
    apagadas, el mapa saliéndose de la columna de prosa, el pie alineado y los
    tres idiomas— llevaban desde entonces sin ejecutarse, con la suite en
    verde. Es el mismo accidente que el formato `receta` en el proyecto
    hermano, y el síntoma es el peor que hay: nada se pone en rojo."""
    """Las 24 tarjetas: su dibujo, y qué va antes y qué después.

    El profesor miró `kurs.html` en el móvil y dijo dos cosas: que la parte de
    arriba estaba muy apretada y que faltaban imágenes. Lo primero era un
    margen negativo escrito para la portada que en esta página metía la frase
    del test de nivel ENCIMA del botón de restaurar el progreso."""

    DOCS = RAIZ / "docs"
    PAGINAS = (("kurs.html", "."), ("es/kurs.html", ".."), ("en/kurs.html", ".."))

    def test_la_tabla_nombra_palabras_que_de_verdad_tienen_dibujo(self):
        """Una palabra mal escrita no rompe nada: la unidad cae al automatismo
        y enseña otra cosa. Es justo la clase de fallo que no se ve."""
        dibujos = construir_sitio.indice_de_imagenes(self.DOCS)
        if not dibujos:
            self.skipTest("no hay dibujos generados")
        for unidad, palabra in construir_sitio.DIBUJO_DE_UNIDAD.items():
            self.assertIn(generar_imagenes.limpiar(palabra), dibujos,
                          f"unidad {unidad}: «{palabra}» no tiene dibujo")

    def test_las_veinticuatro_unidades_tienen_el_suyo_y_ninguno_se_repite(self):
        """Veinticuatro puertas con la misma manzana no son veinticuatro
        puertas."""
        cal = plan.cargar()
        unidades = [u["numero"] for u in cal["unidades"]]
        self.assertEqual(sorted(construir_sitio.DIBUJO_DE_UNIDAD), sorted(unidades))
        elegidos = list(construir_sitio.DIBUJO_DE_UNIDAD.values())
        self.assertEqual(len(set(elegidos)), len(elegidos))
        dibujos = construir_sitio.indice_de_imagenes(self.DOCS)
        if not dibujos:
            self.skipTest("no hay dibujos generados")
        mapa = construir_sitio.dibujo_por_unidad(cal, dibujos)
        self.assertEqual(sorted(mapa), sorted(unidades))
        self.assertEqual(len(set(mapa.values())), len(mapa))

    def test_las_rutas_del_mapa_resuelven_en_los_tres_idiomas(self):
        """La cuarta vez que esta suite mira una ruta relativa, y por el mismo
        motivo de siempre: desde `/es/kurs.html` un `img/…` sin prefijo apunta
        a `/es/img/`, que no existe."""
        for pagina, _raiz in self.PAGINAS:
            ruta = self.DOCS / pagina
            if not ruta.exists():
                self.skipTest(f"falta docs/{pagina}")
            base = ruta.parent
            fuentes = re.findall(r'class="u-dibujo" src="([^"]+)"',
                                 ruta.read_text(encoding="utf-8"))
            if not fuentes:
                self.skipTest("el sitio se construyó sin dibujos")
            self.assertEqual(len(fuentes), 24, pagina)
            for u in fuentes:
                self.assertTrue((base / u).resolve().exists(),
                                f"desde {pagina} el dibujo {u} no resuelve")

    def test_la_baraja_va_despues_de_la_lista_dia_a_dia(self):
        """Esta página es un CAMINO —el mapa de las 24 unidades y después los
        365 días— y la baraja es un recurso de al lado. Entre los dos cortaba
        el camino justo antes del contenido. Lo pidió el profesor usando el
        sitio."""
        for pagina, _raiz in self.PAGINAS:
            ruta = self.DOCS / pagina
            if not ruta.exists():
                self.skipTest(f"falta docs/{pagina}")
            h = ruta.read_text(encoding="utf-8")
            if "baraja" not in h:
                self.skipTest("el sitio se construyó sin baraja")
            self.assertLess(h.index('class="mapa"'), h.index('<ul class="dias">'), pagina)
            self.assertLess(h.index('<ul class="dias">'), h.index('class="baraja"'), pagina)

    def test_cada_tarjeta_declara_el_tramo_de_dias_de_su_unidad(self):
        """De ahí saca el navegador TU progreso: cuántas de esas catorce
        llevas hechas. Un tramo mal puesto contaría las de otra unidad."""
        cal = plan.cargar()
        ruta = self.DOCS / "kurs.html"
        if not ruta.exists():
            self.skipTest("falta docs/kurs.html")
        tramos = re.findall(r'data-desde="(\d+)" data-hasta="(\d+)"',
                            ruta.read_text(encoding="utf-8"))
        unidades = [u["numero"] for u in cal["unidades"]]
        self.assertEqual(len(tramos), len(unidades))
        dias = plan.dias(cal)
        for (desde, hasta), numero in zip(tramos, unidades):
            suyos = [d.numero for d in dias if d.unidad == numero]
            self.assertEqual((int(desde), int(hasta)), (min(suyos), max(suyos)), numero)

    def test_el_html_servido_nunca_trae_la_clase_que_esconde(self):
        """La invariante del efecto, y la única que puede dejar la página en
        blanco: `.anima` la pone el GUION. Servida en el HTML, quien no tenga
        JavaScript —o tenga `prefers-reduced-motion`— vería veinticuatro
        tarjetas invisibles y ninguna forma de encenderlas."""
        for pagina, _raiz in self.PAGINAS:
            ruta = self.DOCS / pagina
            if not ruta.exists():
                continue
            self.assertNotIn('class="mapa anima"', ruta.read_text(encoding="utf-8"), pagina)
        self.assertIn("mapa.classList.add('anima')", construir_sitio.EFECTOS_JS)

    def test_el_efecto_se_rinde_antes_de_esconder_nada(self):
        """Las tres salidas, y las tres ANTES de añadir la clase: sin
        `IntersectionObserver`, con «menos movimiento» pedido por el sistema, y
        sin tarjetas. Más la red del temporizador: una tarjeta invisible para
        siempre sería peor que no tener efecto."""
        js = construir_sitio.EFECTOS_JS
        antes = js.index("mapa.classList.add('anima')")
        for salida in ("!window.IntersectionObserver", "prefers-reduced-motion", "!tarjetas.length"):
            self.assertIn(salida, js)
            self.assertLess(js.index(salida), antes, salida)
        self.assertIn("setTimeout(", js[antes:])

    def test_el_pie_de_la_tarjeta_lo_puede_reescribir_el_navegador(self):
        """El servidor pone lo ESCRITO —que hoy son las catorce en las
        veinticuatro, o sea una barra que no dice nada— y el guion lo cambia
        por lo tuyo. La palabra viaja en un atributo porque está traducida a
        tres idiomas y el guion no puede inventarla."""
        for pagina, _raiz in self.PAGINAS:
            ruta = self.DOCS / pagina
            if not ruta.exists():
                continue
            h = ruta.read_text(encoding="utf-8")
            pies = re.findall(r'<span class="hechas" data-palabra="([^"]*)">([^<]*)</span>', h)
            self.assertEqual(len(pies), 24, pagina)
            for palabra, texto in pies:
                # El servidor pone el TAMAÑO de la unidad («14 lecciones») y
                # el guion lo cambia por lo del lector («7/14 hechas»). Son
                # dos frases distintas a propósito, así que el texto servido
                # NO puede acabar en la palabra del progreso.
                self.assertTrue(palabra.strip(), pagina)
                self.assertRegex(texto.strip(), r"^14 \S+$", (pagina, texto))
                self.assertFalse(texto.strip().endswith(palabra), (pagina, texto))
                self.assertNotIn("/", texto, (pagina, texto))
            # Y la barra nace oculta: llena mentiría y vacía desanima.
            self.assertEqual(len(re.findall(r'<span class="mini" hidden>', h)), 24, pagina)
            self.assertNotIn('<i style="width:100%"></i>', h, pagina)
        js = construir_sitio.PROGRESO_JS
        self.assertIn(".u-tarjeta[data-desde]", js)
        self.assertIn("barra.hidden=false", js)
        # Solo si ya hay progreso: veinticuatro barras en cero en la primera
        # visita desaniman, que es la regla que ya tiene escrita `#mio`.
        self.assertIn("tarjetas.length&&hechasAhora.length", js)

    def test_todas_las_unidades_miden_catorce(self):
        """La tarjeta escribe «14 уроков», y 14 en ruso pide el genitivo
        plural. Con otro número haría falta declinar —como ya hace
        `meses_de`— así que lo que esta prueba protege no es el reparto del
        calendario sino que esa frase siga estando bien escrita."""
        cal = plan.cargar()
        dias = plan.dias(cal)
        for u in cal["unidades"]:
            suyos = [d for d in dias if d.unidad == u["numero"]]
            self.assertEqual(len(suyos), 14, u["numero"])

    def test_la_frase_del_test_no_se_mete_encima_de_lo_de_arriba(self):
        """El margen negativo era de la portada, donde `.puerta` va pegada a
        los dos botones del héroe. Suelto, en `kurs.html` se subía encima del
        botón de restaurar el progreso: los dos renglones se tocaban."""
        css = construir_sitio.CSS
        base = re.search(r"\.puerta\{[^}]*margin:([^;}]+)", css)
        self.assertIsNotNone(base, "no encuentro el margen de .puerta")
        self.assertNotIn("-", base.group(1), "el recorte no puede ser global")
        self.assertIn(".botones+.puerta{margin-top:-", css,
                      "el recorte tiene que colgar del hermano anterior")


    def test_una_construccion_en_otra_carpeta_se_lleva_el_icono(self):
        """Es el caso que puso en rojo `test_sin_fichero_de_preguntas…`, y el
        fallo era de diseño: el `<link>` es RELATIVO, así que lo que tiene que
        existir es el fichero del sitio que se construye, no el de `docs/`.
        Media suite construye en un temporal, y ahí los tres enlaces del icono
        no llevaban a ninguna parte."""
        with tempfile.TemporaryDirectory() as tmp:
            otro = pathlib.Path(tmp)
            construir_sitio.construir(otro, construir_sitio.cargar_config(),
                                      construir_sitio.cargar_textos())
            for nombre, _medida in construir_sitio.ICONOS:
                self.assertTrue((otro / "img" / nombre).exists(), nombre)
            self.assertTrue((otro / "img" / construir_sitio.ICONO_IOS).exists())
            self.assertEqual(revisar_adsense.enlaces_rotos(otro), [])



class TestElSaludoYLaRacha(unittest.TestCase):
    """El nombre y los días seguidos, que el profesor pidió el 2026-10-29.

    Lo que pidió fue «que la página le envíe un mensaje con su nombre». Un
    sitio estático no envía nada —ni correo ni notificación: eso necesita
    servidor y una dirección, que es lo que se decidió no tener— así que lo
    que hace es saludar AQUÍ, al marcar la lección."""

    def setUp(self):
        self.js = construir_sitio.PROGRESO_JS
        self.textos = construir_sitio.cargar_textos()

    def test_el_nombre_no_sale_del_navegador(self):
        """Es la promesa que la política de privacidad hace por escrito, y la
        única de este bloque que no se puede arreglar después: un nombre que
        se escapó ya se escapó."""
        self.assertIn("CLAVE_NOMBRE='curso.nombre'", self.js)
        for fuga in ("fetch(", "XMLHttpRequest", "navigator.sendBeacon", "new Image("):
            self.assertTrue(fuga not in self.js, f"el guion usa {fuga}")
        # El nombre solo se toca con localStorage. La línea que DECLARA la
        # clave no cuenta: ahí todavía no se hace nada con ella.
        for linea in self.js.split("\n"):
            if "CLAVE_NOMBRE" in linea and "CLAVE_NOMBRE=" not in linea.replace(" ", ""):
                self.assertIn("localStorage", linea, linea.strip())

    def test_la_fecha_de_la_racha_es_la_LOCAL(self):
        """`toISOString()` da UTC: quien estudia a las once de la noche en
        Moscú vería el día contado como el siguiente, y quien estudia de
        madrugada en México lo perdería. La racha es lo único del sitio donde
        un día de diferencia se nota."""
        # Sin los comentarios: el propio código explica POR QUÉ no se usa
        # `toISOString`, así que buscarlo en el texto entero se encuentra a sí
        # mismo. Es el mismo tropiezo que el barrido de `publicar_varias` en
        # el proyecto hermano, que acusaba a los docstrings que lo nombraban
        # para decir que no lo usan.
        codigo = "\n".join(l.split("//")[0] for l in self.js.split("\n"))
        self.assertNotIn("toISOString", codigo)
        self.assertIn("function hoy()", self.js)
        self.assertIn("getFullYear()", self.js)

    def test_el_nombre_se_pide_DESPUES_de_la_primera_leccion(self):
        """Un formulario en la puerta, antes de que el visitante haya visto
        nada, es la forma más fiable de perderlo. Por eso no hay ninguna
        ventana al entrar: el campo nace oculto y lo enciende el marcado."""
        self.assertIn("pedirNombre.hidden=true", self.js)
        self.assertIn("pedirNombre.hidden=!!quien", self.js)

    def test_las_tres_formas_del_plural_ruso(self):
        """1 день · 2 дня · 5 дней. Sin las tres, la racha delata que el sitio
        no lo escribió nadie, que es el mismo motivo por el que la portada
        declina «месяц»."""
        for i in ("ru", "es", "en"):
            formas = self.textos[i]["progreso"]["racha_dias"]
            self.assertEqual(len(formas), 3, i)
            self.assertTrue(all(str(f).strip() for f in formas), i)
        self.assertNotEqual(self.textos["ru"]["progreso"]["racha_dias"][0],
                            self.textos["ru"]["progreso"]["racha_dias"][2],
                            "en ruso las tres formas no pueden ser la misma")
        self.assertIn("function plural(", self.js)

    def test_la_racha_no_se_rompe_por_madrugar(self):
        """Cuenta hacia atrás desde hoy, y si hoy aún no hay nada, desde
        ayer: una racha no se puede romper porque sean las diez de la mañana
        y todavía no hayas estudiado."""
        self.assertIn("ultima===h||ultima===h-DIA", self.js.replace(" ", ""))

    def test_el_saludo_dice_cuanto_lleva_y_cuanto_falta(self):
        """Era el pedido entero: felicitarlo, decirle cuánto lleva y cuánto
        le falta."""
        for clave in ("cuantas", "faltan", "racha", "primera", "primera_con", "vuelta"):
            for i in ("ru", "es", "en"):
                self.assertTrue(self.textos[i]["progreso"][clave].strip(), (i, clave))
        for marca in ("T.cuantas", "T.faltan", "T.racha", "T.bravo_con", "T.primera"):
            self.assertIn(marca, self.js, marca)


    def test_el_nombre_se_puede_poner_desde_la_primera_visita(self):
        """Lo pidió el profesor el 2026-10-29: poder escribir el nombre en la
        portada.

        El campo ya existía ahí, pero DENTRO de `#mio`, que se enciende solo
        cuando ya hay lecciones marcadas. O sea que era invisible justo para
        quien acaba de llegar, que es a quien se le quería preguntar. Vive
        fuera, y esta prueba es la que impide que vuelva a meterse dentro."""
        for rel in ("index.html", "es/index.html", "en/index.html"):
            pag = (RAIZ / "docs" / rel).read_text(encoding="utf-8")
            self.assertIn('id="nombre-portada"', pag, rel)
            # Fuera de `#mio`: el hueco aparece ANTES de que `#mio` abra.
            self.assertLess(pag.index('id="nombre-portada"'), pag.index('id="mio"'), rel)

    def test_el_campo_del_nombre_lo_monta_el_navegador(self):
        """Nace vacío y oculto, como el resto del sitio: sin JavaScript no
        habría dónde guardarlo y sería un formulario que no hace nada."""
        pag = (RAIZ / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<p class="pide-nombre" id="nombre-portada" hidden></p>', pag)
        for marca in ("getElementById('nombre-portada')", "hueco.hidden=false"):
            self.assertIn(marca, self.js, marca)

    def test_desde_la_portada_se_puede_cambiar_el_nombre(self):
        """Quien ya lo dio ve un saludo y un botón, no un campo abierto
        ocupando sitio para siempre."""
        self.assertIn("T.nombre_cambiar", self.js)
        self.assertIn("removeItem(CLAVE_NOMBRE)", self.js)
        for i in ("ru", "es", "en"):
            self.assertTrue(self.textos[i]["progreso"]["nombre_cambiar"].strip(), i)
        # Enter guarda: en el móvil el teclado tapa el botón.
        self.assertIn("e.key==='Enter'", self.js)

    def test_las_dos_listas_de_aliento_van_emparejadas(self):
        """Los mensajes variados los pidió el profesor el 2026-10-29: «los
        mensajes deben ser variados».

        Son DOS listas y no una frase con el nombre pegado detrás, porque el
        nombre no siempre va al final —«Иван, ещё один урок позади!»—. El
        precio de eso es que se emparejan por índice, así que una lista más
        larga que la otra daría la frase de otro mensaje con el nombre de
        éste, y nada fallaría."""
        for i in ("ru", "es", "en"):
            p = self.textos[i]["progreso"]
            sin, con = p["bravo"], p["bravo_con"]
            self.assertIsInstance(sin, list, i)
            self.assertIsInstance(con, list, i)
            self.assertEqual(len(sin), len(con), i)
            self.assertGreaterEqual(len(sin), 5, f"{i}: con menos de cinco no hay variedad")
            for a, b in zip(sin, con):
                self.assertTrue(a.strip() and b.strip(), (i, a, b))
                # El de la versión con nombre tiene que NOMBRARLO, y el otro
                # no puede: sin el nombre, un «{nombre}» suelto se imprime
                # tal cual y con él sale «Отлично, !».
                self.assertIn("{nombre}", b, (i, b))
                self.assertNotIn("{nombre}", a, (i, a))
            self.assertIn("{nombre}", p["primera_con"], i)
            self.assertNotIn("{nombre}", p["primera"], i)
            self.assertIn("{nombre}", p["vuelta"], i)

    def test_el_mensaje_no_se_repite_dos_lecciones_seguidas(self):
        """La propiedad que el profesor pidió, medida con la misma aritmética
        que corre en el navegador.

        Es por lo que no hay aquí un `n % largo` ni un hash: el hash repite la
        frase en 15 a 40 de las 365 lecciones —o sea dos días seguidos la
        misma, que es justo la queja— y el resto es un ciclo visible, la
        frase de hoy es la de hace nueve lecciones. El reparto por bloques da
        las dos cosas, y es el mismo que el de la letra correcta de los
        tests."""
        largo = len(self.textos["ru"]["progreso"]["bravo"])
        M, A = 2147483647, 48271

        def permutacion(bloque):
            s = ((bloque + 1) * A) % M
            p = list(range(largo))
            for k in range(largo - 1, 0, -1):
                s = (s * A) % M
                j = (s >> 8) % (k + 1)
                p[k], p[j] = p[j], p[k]
            return p

        def variante(n):
            bloque, pos = (n - 1) // largo, (n - 1) % largo
            p = permutacion(bloque)
            if bloque > 0 and p[0] == permutacion(bloque - 1)[largo - 1]:
                p[0], p[1] = p[1], p[0]
            return p[pos]

        serie = [variante(n) for n in range(1, 366)]
        seguidas = [n for n, (a, b) in enumerate(zip(serie, serie[1:]), 1) if a == b]
        self.assertEqual(seguidas, [], f"se repite al pasar de la lección {seguidas[:3]}")
        self.assertEqual(len(set(serie)), largo, "alguna frase no sale nunca")
        # Y que el navegador haga ESTA cuenta: con el multiplicador del LCG de
        # libro (1103515245) el producto se sale de los enteros exactos de
        # JavaScript y la mezcla deja de ser la que se acaba de medir.
        #
        # Se miran los comentarios FUERA, porque el código NOMBRA ese número
        # para explicar por qué no lo usa: buscándolo en el archivo entero, la
        # prueba acusa al comentario que cuenta el error. Es la tercera vez que
        # pasa aquí —el `grep` de formas prohibidas y el de `TMPDIR`— y por eso
        # ya no se busca sobre el texto crudo.
        codigo = "\n".join(l.split("//")[0] for l in self.js.split("\n"))
        self.assertIn("48271", codigo)
        self.assertNotIn("1103515245", codigo)

    def test_la_portada_no_felicita_por_algo_que_no_paso(self):
        """En el recuadro de la portada el lector LLEGA: no acaba de terminar
        ninguna lección. Una frase de la rotación ahí diría algo que no ha
        ocurrido —«una lección más» sin haber hecho ninguna— así que ese sitio
        lleva un saludo de vuelta, fijo."""
        self.assertIn("conPlantilla(T.vuelta,{nombre:quien})", self.js)
        # La rotación, en cambio, solo puede colgar del número de LECCIÓN.
        self.assertIn("variante(n,quien?T.bravo_con:T.bravo)", self.js)
        self.assertNotIn("variante(hechasAhora", self.js)


class TestLaPalabraDelDia(unittest.TestCase):
    """El canal de Telegram, alimentado de lo que ya hay (2026-10-30).

    El 2026-10-27 se decidió que Telegram es el canal y se anotó que el curso
    ya tiene con qué alimentarlo sin escribir nada. Esto lo hace: 2.984
    publicaciones —ocho años y 64 días— con la palabra, su traducción, su
    frase, su voz y el enlace a la lección que la enseña.

    **El envío no se puede probar desde aquí**: `api.telegram.org` da `000`,
    como Google y el Cervantes. Lo que estas guardas fijan es todo lo demás,
    que es lo comprobable: qué palabra toca, qué texto sale, qué se adjunta y
    qué forma tiene el pedido."""

    DOCS = RAIZ / "docs"

    @classmethod
    def setUpClass(cls):
        cls.lista = palabra_del_dia.palabras()
        cls.t = construir_sitio.cargar_textos()["canal"]
        cls.cfg = construir_sitio.cargar_config()

    # --- qué palabra toca ---

    def test_van_en_el_orden_del_curso(self):
        """Quien siga el canal está haciendo una versión lenta del curso, y el
        enlace de cada día apunta a la lección que toca. Alfabéticas —que es
        como las quiere el diccionario— el primer día sería «los / las», de la
        lección 87."""
        numeros = [p["dia"].numero for p in self.lista]
        self.assertEqual(numeros, sorted(numeros), "las palabras no van en orden de lección")
        self.assertEqual(1, self.lista[0]["dia"].numero)
        self.assertEqual("hola", self.lista[0]["es"])

    def test_son_las_del_diccionario_menos_las_que_no_son_pareja(self):
        """La MISMA lista que la página del vocabulario, en otro orden: un
        segundo recorrido de las 365 lecciones para lo mismo es como se
        descubre tarde que uno de los dos se quedó viejo."""
        audio = construir_sitio.indice_de_audio(self.DOCS)
        dicc = construir_sitio.palabras_del_curso(CAL, audio)
        fuera = {p["es"] for p in dicc} - {p["es"] for p in self.lista}
        self.assertEqual(1, len(fuera), f"se descartan {len(fuera)}: {sorted(fuera)[:5]}")

    def test_una_fila_que_no_es_una_pareja_se_descarta(self):
        """Una publicación promete «palabra — traducción». Si la columna rusa
        repite la palabra española, es una aclaración y no una traducción."""
        mala = {"es": "tomar = и пить, и есть", "ru": "tomar = прежде всего пить"}
        self.assertFalse(palabra_del_dia.es_una_pareja(mala))
        # Y las glosas legítimas se quedan: llevan latino en la columna rusa
        # —la variante americana, una aclaración— y son material bueno.
        for buena in ({"es": "el aguacate", "ru": "la palta (Арг., Чили, Перу)"},
                      {"es": "la piscina", "ru": "бассейн (🌎 la alberca, la pileta)"},
                      {"es": "dormirse", "ru": "заснуть (≠ dormir — спать)"},
                      {"es": "sería · estaría", "ru": "был бы (ser) · был бы (estar)"}):
            self.assertTrue(palabra_del_dia.es_una_pareja(buena), buena["es"])

    def test_la_frontera_de_palabra_hace_falta(self):
        """Sin ella una entrada corta casaría dentro de cualquier paréntesis
        y se perdería material bueno por una coincidencia."""
        self.assertTrue(palabra_del_dia.es_una_pareja(
            {"es": "ser", "ru": "быть (не путать с serio)"}))
        self.assertFalse(palabra_del_dia.es_una_pareja(
            {"es": "ser", "ru": "ser — это быть"}))

    # --- qué día sale cuál ---

    def test_el_numero_sale_de_la_fecha_y_no_de_un_contador(self):
        """Correrlo dos veces el mismo día publica lo mismo: un cron que se
        dispara dos veces no puede adelantar el canal. Y no hay ningún estado
        en disco que se pueda perder."""
        desde = dt.date(2026, 11, 1)
        self.assertEqual(1, palabra_del_dia.numero_del_dia(desde, desde))
        self.assertEqual(1, palabra_del_dia.numero_del_dia(desde, desde))
        self.assertEqual(2, palabra_del_dia.numero_del_dia(dt.date(2026, 11, 2), desde))
        self.assertEqual(366, palabra_del_dia.numero_del_dia(dt.date(2027, 11, 1), desde))

    def test_al_acabarse_no_vuelve_a_empezar_en_silencio(self):
        """Volver al principio haría que el canal dijera «la palabra de hoy»
        de algo que ya salió hace ocho años. Si algún día llega, es una
        decisión y no un efecto."""
        self.assertIsNotNone(palabra_del_dia.del_dia(self.lista, len(self.lista)))
        self.assertIsNone(palabra_del_dia.del_dia(self.lista, len(self.lista) + 1))
        self.assertIsNone(palabra_del_dia.del_dia(self.lista, 0))

    # --- qué sale publicado ---

    def test_el_texto_trae_la_palabra_su_traduccion_y_su_leccion(self):
        p = self.lista[0]
        cuerpo = palabra_del_dia.texto(p, self.t, "https://ejemplo.com")
        self.assertIn(f"<b>{p['es']}</b>", cuerpo)
        self.assertIn(p["ru"], cuerpo)
        self.assertIn(f"semana-{p['dia'].semana:02d}/dia-{p['dia'].dia}.html", cuerpo)
        self.assertIn(str(p["dia"].numero), cuerpo)

    def test_el_enlace_de_cada_publicacion_existe(self):
        """Un canal que manda a un 404 es peor que uno que no enlaza."""
        if not (self.DOCS / "index.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for p in self.lista[::97]:
            d = p["dia"]
            self.assertTrue((self.DOCS / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html").exists(),
                            f"{p['es']} manda a una lección que no está")

    def test_el_texto_escapa_el_html(self):
        """Va con `parse_mode=HTML`, así que un `<` sin escapar rompe el
        mensaje entero y Telegram lo rechaza."""
        p = dict(self.lista[0])
        p["es"], p["ru"], p["ejemplo"] = "a < b", "a & b", "<i>x</i>"
        cuerpo = palabra_del_dia.texto(p, self.t, "")
        self.assertIn("a &lt; b", cuerpo)
        self.assertIn("a &amp; b", cuerpo)
        self.assertIn("&lt;i&gt;x&lt;/i&gt;", cuerpo)

    def test_sin_dominio_no_se_inventa_un_enlace(self):
        cuerpo = palabra_del_dia.texto(self.lista[0], self.t, "")
        self.assertNotIn("http", cuerpo)

    # --- qué se adjunta ---

    def test_sin_taller_sale_como_antes_de_la_tarjeta(self):
        """La red, y no un camino muerto: si la tarjeta no se puede dibujar
        —sin fuentes con cirílico, sin PIL— la publicación sale igual. Un
        canal mudo es peor que un canal sin tarjeta.

        Ésta era la guarda de cuando la voz mandaba sobre el dibujo. No se
        aflojó: describe el mismo reparto, que ahora es el de reserva.
        """
        con_ambos = next(p for p in self.lista if p["mp3"] and p["dibujo"])
        metodo, campos, archivos = palabra_del_dia._pedido(con_ambos, "x", "@c")
        self.assertEqual("sendAudio", metodo)
        self.assertEqual({"audio", "thumbnail"}, set(archivos))
        self.assertEqual("x", campos["caption"])

        solo_dibujo = dict(con_ambos, mp3="")
        metodo, campos, archivos = palabra_del_dia._pedido(solo_dibujo, "x", "@c")
        self.assertEqual("sendPhoto", metodo)
        self.assertEqual({"photo"}, set(archivos))

        pelada = dict(con_ambos, mp3="", dibujo="")
        metodo, campos, archivos = palabra_del_dia._pedido(pelada, "x", "@c")
        self.assertEqual("sendMessage", metodo)
        self.assertEqual({}, archivos)
        self.assertEqual("x", campos["text"])

    def test_la_tarjeta_con_voz_sale_siempre_en_video(self):
        """Antes iba día por medio y media mitad del canal no sonaba.

        Hay que elegir formato porque Telegram no deja imagen grande y
        sonido en el mismo mensaje: `sendPhoto` no admite audio y
        `sendAudio` reduce la tarjeta a una carátula de 320 px. El vídeo
        —la tarjeta quieta con la voz encima— enseña las dos cosas.

        Se prueban un número PAR y uno IMPAR a propósito: son justo los dos
        que antes se repartían, así que si alguien vuelve a meter una
        alternancia esto se pone en rojo."""
        import tempfile

        con_voz = next(p for p in self.lista if p["mp3"])
        with tempfile.TemporaryDirectory() as tmp:
            taller = pathlib.Path(tmp)
            for n in (2, 3):
                with self.subTest(n=n):
                    metodo, campos, archivos = palabra_del_dia._pedido(
                        con_voz, "x", "@c", n, taller)
                    self.assertEqual("sendVideo", metodo)
                    self.assertEqual({"video"}, set(archivos))
                    self.assertEqual("x", campos["caption"])

    def test_una_palabra_sin_voz_nunca_sale_en_video(self):
        """Son 101 de 2.984. Un vídeo mudo es una foto que pesa diez veces
        más y que Telegram reproduce sin que suene nada."""
        import tempfile

        sin_voz = dict(next(p for p in self.lista if p["dibujo"]), mp3="")
        with tempfile.TemporaryDirectory() as tmp:
            metodo, _, archivos = palabra_del_dia._pedido(
                sin_voz, "x", "@c", 2, pathlib.Path(tmp))
        self.assertEqual("sendPhoto", metodo)
        self.assertEqual({"photo"}, set(archivos))

    def test_el_cron_y_el_ritmo_dicen_las_mismas_horas(self):
        """Un cron sin turno no publica nada; un turno sin cron no sale nunca.

        Las dos listas viven en sitios distintos —el flujo de GitHub y
        `web/sitio.yaml`— y nada las ata salvo esto. El guion busca la hora
        del cron entre los turnos del día y, si no está, se va sin publicar:
        o sea que un desajuste cuesta una publicación por turno y por día,
        en silencio."""
        flujo = (RAIZ / ".github/workflows/palabra-del-dia.yml").read_text(encoding="utf-8")
        cron = sorted(int(m) for m in re.findall(r'cron:\s*"\d+\s+(\d+)\s', flujo))
        tg = construir_sitio.cargar_config()["telegram"]
        tramos = palabra_del_dia.tramos_de_ritmo(
            tg, dt.date.fromisoformat(tg["ilustradas_desde"]))
        self.assertEqual(sorted(tramos[-1][1]), cron,
                         "el cron del flujo y el último tramo de `telegram.ritmo` "
                         "no dicen las mismas horas")

    # Los tramos del ritmo que YA CORRIERON. Son un registro de lo que salió
    # de verdad, no una preferencia: el índice de hoy se calcula sumando lo
    # que aportó cada tramo anterior, así que cambiarle las horas a uno
    # pasado mueve la cuenta entera y el canal se salta o repite palabras.
    #
    # Para cambiar el ritmo SE AÑADE un tramo; el que ya corrió no se toca.
    RITMO_YA_PUBLICADO = ((dt.date(2026, 11, 30), (8, 13, 19)),)

    def test_no_se_reescribe_el_ritmo_que_ya_salio(self):
        """Subir el ritmo editando el tramo en curso cuesta palabras.

        Medido el 2026-12-15: pasar de 3 a 4 de golpe llevaba el índice del
        día 15 de 45 a 60, o sea **doce palabras que no saldrían nunca**,
        sin error y sin aviso. Por tramos no pasa — pero solo mientras nadie
        edite uno viejo, que es justo lo que esto vigila."""
        tg = construir_sitio.cargar_config()["telegram"]
        tramos = palabra_del_dia.tramos_de_ritmo(
            tg, dt.date.fromisoformat(tg["ilustradas_desde"]))
        n = len(self.RITMO_YA_PUBLICADO)
        self.assertGreaterEqual(len(tramos), n)
        self.assertEqual(
            [(d, tuple(h)) for d, h in self.RITMO_YA_PUBLICADO],
            [(d, tuple(h)) for d, h in tramos[:n]],
            "se cambió un tramo que ya corrió: el canal se saltaría o "
            "repetiría palabras. Para cambiar el ritmo se AÑADE un tramo.")

    def test_la_serie_de_indices_es_continua(self):
        """La aritmética de los tramos, de punta a punta: ni salta ni repite."""
        tg = construir_sitio.cargar_config()["telegram"]
        il = dt.date.fromisoformat(tg["ilustradas_desde"])
        tramos = palabra_del_dia.tramos_de_ritmo(tg, il)
        vistos, dia = [], il
        fin = tramos[-1][0] + dt.timedelta(days=3)
        while dia <= fin:
            horas = palabra_del_dia.horas_del_dia(tramos, dia)
            vistos += [palabra_del_dia.indice_social(tramos, dia, i)
                       for i in range(len(horas))]
            dia += dt.timedelta(days=1)
        self.assertEqual(list(range(len(vistos))), vistos)

    def test_todas_llevan_la_voz(self):
        """Antes alternaba par/impar y media mitad del canal no sonaba.

        Lo pidió el profesor el 2026-12-15 («incluye el audio en telegram»).
        Un mensaje de Telegram no puede tener imagen grande y sonido a la
        vez, así que la única forma de que se vean las dos es el vídeo: la
        tarjeta quieta con la voz encima."""
        self.assertTrue(all(palabra_del_dia.toca_video(n) for n in range(1, 101)),
                        "alguna publicación saldría muda")

    def test_la_variable_de_foto_sigue_apagandolo(self):
        """Facebook e Instagram piden una IMAGEN —Instagram ni siquiera
        admite un archivo subido— así que sus pasos del flujo la ponen."""
        import unittest.mock
        with unittest.mock.patch.dict(os.environ, {"TARJETA_SOCIAL_FOTO": "1"}):
            self.assertFalse(palabra_del_dia.toca_video(2))

    def test_la_caratula_es_lo_que_telegram_admite(self):
        """JPEG, 320 px de lado como mucho y menos de 200 kB: está en su
        documentación. Los dibujos son `.webp` de 512, así que hay que
        convertirlos — mandados tal cual, Telegram rechaza el envío ENTERO y
        las 263 publicaciones con dibujo se quedarían mudas sin decir por
        qué. No se puede comprobar contra Telegram desde aquí; lo que se
        comprueba es que el archivo que se le entrega cumpla sus límites."""
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("sin Pillow")
        con_dibujo = [p for p in self.lista if p["dibujo"]][:6]
        self.assertTrue(con_dibujo, "ninguna palabra trae dibujo")
        with tempfile.TemporaryDirectory() as tmp:
            for i, p in enumerate(con_dibujo):
                origen = self.DOCS / "img" / p["dibujo"]
                if not origen.exists():
                    continue
                salida = palabra_del_dia.miniatura(origen, pathlib.Path(tmp) / f"{i}.jpg")
                with Image.open(salida) as im:
                    self.assertEqual("JPEG", im.format, p["es"])
                    self.assertLessEqual(max(im.size), palabra_del_dia.MINIATURA, p["es"])
                self.assertLess(salida.stat().st_size, 200 * 1024, p["es"])

    def test_la_caratula_no_se_queda_en_disco(self):
        """Es un archivo temporal del envío: dejarlo sería media copia más de
        263 dibujos cada vez que publica."""
        fuente = (RAIZ / "scripts" / "palabra_del_dia.py").read_text(encoding="utf-8")
        self.assertIn("tempfile.TemporaryDirectory()", fuente)

    def test_los_archivos_que_se_adjuntan_existen(self):
        """Un adjunto que falta hace que Telegram rechace la publicación
        entera, y el canal se queda mudo ese día sin decir por qué."""
        if not (self.DOCS / "audio").exists():
            self.skipTest("el audio todavía no está generado")
        faltan = []
        for p in self.lista[::53]:
            _, _, archivos = palabra_del_dia._pedido(p, "x", "@c")
            faltan += [str(r) for r in archivos.values() if not r.exists()]
        self.assertEqual([], faltan[:5])

    def test_un_adjunto_que_falta_se_dice_antes_de_pedir_nada(self):
        """Un adjunto que no existe tiene que cortar ANTES de hablar con
        Telegram: mandado a medias, el canal se queda mudo ese día y el
        motivo sale en la respuesta de Telegram, que nadie lee.

        Se finge el reparto en vez de romper el mp3, que es lo que hacía
        antes: desde que la publicación lleva tarjeta, una voz que falta ya
        no deja ningún adjunto roto —se dibuja la foto igual—, así que
        aquella versión pasaba sin ejercitar nada.
        """
        antes = palabra_del_dia._pedido
        fantasma = pathlib.Path("/no/existe/jamas.mp3")

        def roto(*a, **k):
            return "sendAudio", {"chat_id": "@c"}, {"audio": fantasma}

        palabra_del_dia._pedido = roto
        try:
            with self.assertRaises(FileNotFoundError):
                palabra_del_dia.enviar(self.lista[0], "x", "token", "@c",
                                       pedir=lambda *a: {"ok": True})
        finally:
            palabra_del_dia._pedido = antes

    def test_el_multipart_lleva_los_campos_y_los_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "x.mp3"
            f.write_bytes(b"ID3datos")
            datos, tipo = palabra_del_dia._multipart({"chat_id": "@c", "caption": "hola"},
                                                     {"audio": f})
        self.assertTrue(tipo.startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="chat_id"', datos)
        self.assertIn(b"hola", datos)
        self.assertIn(b"ID3datos", datos)
        self.assertIn(b'filename="x.mp3"', datos)

    # --- a dónde se publica ---

    def test_el_canal_se_escribe_en_un_solo_sitio(self):
        """El pie de las 394 páginas enlaza `redes.telegram` y el publicador
        necesita `@handle`: son el mismo canal."""
        self.assertEqual("@curso", palabra_del_dia.canal_de(
            {"redes": {"telegram": "https://t.me/curso"}}))
        self.assertEqual("@curso", palabra_del_dia.canal_de(
            {"redes": {"telegram": "t.me/curso"}}))
        # Un canal privado es un id numérico, que ningún enlace da.
        self.assertEqual("-100123", palabra_del_dia.canal_de(
            {"telegram": {"canal": "-100123"}, "redes": {"telegram": "https://t.me/otro"}}))
        self.assertEqual("", palabra_del_dia.canal_de({"redes": {"telegram": ""}}))
        self.assertEqual("", palabra_del_dia.canal_de({"redes": {"telegram": "https://x.com/a"}}))

    def test_el_token_no_vive_en_el_repositorio(self):
        """Es la llave del bot: quien la tenga publica en el canal. Sale del
        entorno, que en GitHub Actions es un secreto del repositorio."""
        fuente = (RAIZ / "scripts" / "palabra_del_dia.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get(VAR_TOKEN)', fuente)
        self.assertRegex(fuente, r'VAR_TOKEN\s*=\s*"TELEGRAM_TOKEN"')
        # Y la URL lleva el token dentro, así que no puede imprimirse nunca.
        for linea in fuente.split("\n"):
            if "print(" in linea and "bot" in linea:
                self.fail(f"una línea imprime la URL con el token: {linea.strip()}")
        # Y no hay ninguno escrito en el repositorio. Se busca por la FORMA
        # de un token de Telegram —«1234567890:AA…», 35 caracteres detrás de
        # los dos puntos— y no por la palabra «bot»: la primera versión de
        # esta guarda buscaba «bot» en `sitio.yaml` y lo encontró dentro de
        # «botón», que es prosa de un comentario.
        # El tramo de detrás de los dos puntos son 35 caracteres en los
        # tokens de hoy, pero aquí se admiten de 30 a 45 A PROPÓSITO: una
        # guarda de seguridad que falla por un carácter no sirve de nada, y
        # un «dígitos:letras» de esa longitud no existe en prosa. La primera
        # versión pedía 35 exactos y el token de prueba tenía 34: dijo que
        # todo estaba bien con un token pegado en el fichero.
        TOKEN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,45}\b")
        for ruta in (RAIZ / "web" / "sitio.yaml", RAIZ / "web" / "textos.yaml",
                     RAIZ / "scripts" / "palabra_del_dia.py",
                     RAIZ / ".github" / "workflows" / "palabra-del-dia.yml"):
            self.assertIsNone(TOKEN.search(ruta.read_text(encoding="utf-8")),
                              f"hay algo con forma de token en {ruta.name}")

    # --- el automatismo ---

    def test_lo_que_el_guion_necesita_esta_en_requirements(self):
        """GitHub Actions instala SOLO lo que diga `requirements.txt`, así que
        un paquete que aquí está por casualidad allí no existe. Pillow entró
        por esto: la carátula lo necesita y faltaba, o sea que las 263
        publicaciones con dibujo habrían reventado el día que salieran."""
        req = (RAIZ / "requirements.txt").read_text(encoding="utf-8").lower()
        for paquete in ("pyyaml", "markdown", "pillow"):
            self.assertIn(paquete, req, f"falta {paquete} en requirements.txt")

    def test_el_trabajo_diario_existe_y_apunta_al_guion(self):
        """Un canal diario que depende de que alguien encienda el portátil no
        es diario."""
        ruta = RAIZ / ".github" / "workflows" / "palabra-del-dia.yml"
        self.assertTrue(ruta.exists(), "falta el trabajo de GitHub Actions")
        w = yaml.safe_load(ruta.read_text(encoding="utf-8"))
        # `on:` lo lee PyYAML como el booleano True, que es la trampa vieja
        # del YAML 1.1 y no un fallo del fichero.
        disparos = w.get("on") or w.get(True)
        self.assertIn("schedule", disparos)
        self.assertIn("workflow_dispatch", disparos,
                      "sin botón manual no hay forma de probarlo: el envío no "
                      "se puede comprobar desde este contenedor")
        pasos = w["jobs"]["publicar"]["steps"]
        corridas = " ".join(p.get("run", "") for p in pasos)
        self.assertIn("scripts/palabra_del_dia.py", corridas)
        self.assertIn("--telegram", corridas)
        # El token viaja como secreto y nunca como texto.
        self.assertIn("secrets.TELEGRAM_TOKEN", ruta.read_text(encoding="utf-8"))

    def test_los_textos_del_canal_estan_y_son_rusos(self):
        """En ruso y solo en ruso, como el test de nivel: es el idioma del que
        lee el canal."""
        for clave in ("urok", "abrir", "etiquetas"):
            self.assertIn(clave, self.t)
        self.assertTrue(re.search(r"[А-Яа-яЁё]", self.t["urok"]))
        self.assertTrue(all(e.startswith("#") for e in self.t["etiquetas"]))


class TestLaBarraDeArriba(unittest.TestCase):
    """Los cinco destinos en la barra, y la eñe cuando el título no cabe.

    Lo pidió el profesor —«Словарь курса · Тест на уровень deberían estar en
    la parte de arriba»—: estaban en el pie, o sea abajo del todo de las 394
    páginas. Medido en Chromium ANTES de tocar nada, porque esta barra ya
    falló una vez por cuatro píxeles. El alto de la cabecera (46 px es una
    fila):

                             360  414  600  700  768  900 1024
        antes, 3 enlaces     111  111   78   82   46   46   46
        ahora, 5 + la eñe    107  107   78   46   46   46   46

    O sea que no es un apaño para meter dos enlaces: cabe en una fila desde
    700 px en los tres idiomas —el ruso necesitaba 768— y en el móvil la
    cabecera encoge. Lo que ocupaba sitio era el título: «Испанский с нуля для
    русскоговорящих» son 304 px de una barra de 768, más que los cinco
    enlaces juntos."""

    DOCS = RAIZ / "docs"

    def setUp(self):
        self.css = construir_sitio.CSS
        self.t = construir_sitio.cargar_textos()

    def test_la_barra_lleva_los_cinco_destinos(self):
        if not (self.DOCS / "index.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina in ("index.html", "kurs.html", "slovar.html", "test.html",
                       "es/index.html", "en/kurs.html", "semana-01/dia-1.html"):
            texto = (self.DOCS / pagina).read_text(encoding="utf-8")
            barra = texto.split('nav class="paginas">', 1)[1].split("</nav>", 1)[0]
            enlaces = re.findall(r'href="([^"]+)"', barra)
            self.assertEqual(5, len(enlaces), f"{pagina}: {enlaces}")
            for destino in ("kurs.html", "slovar.html", "test.html",
                            "o-kurse.html", "kontakt.html"):
                self.assertTrue(any(h.endswith(destino) for h in enlaces),
                                f"{pagina} no enlaza {destino}")

    def test_los_cinco_destinos_existen_desde_cualquier_profundidad(self):
        """La OCTAVA vez que esta suite mira una ruta relativa por el mismo
        motivo: una ruta escrita sin tener en cuenta en qué carpeta está la
        página. Aquí sería un menú roto en 365 de las 394."""
        if not (self.DOCS / "index.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina in ("index.html", "es/index.html", "en/index.html",
                       "semana-01/dia-1.html", "semana-53/dia-1.html",
                       "programa/metodologia.html"):
            ruta = self.DOCS / pagina
            barra = ruta.read_text(encoding="utf-8").split(
                'nav class="paginas">', 1)[1].split("</nav>", 1)[0]
            for destino in re.findall(r'href="([^"]+)"', barra):
                self.assertTrue((ruta.parent / destino).resolve().exists(),
                                f"{pagina}: «{destino}» no existe")

    def test_los_rotulos_no_son_textos_nuevos(self):
        """El del diccionario y el del test salen de donde ya vivían, así que
        cada uno se escribe en UN solo sitio. Dos copias de la misma palabra
        es como se descubre tarde que una de las dos se quedó vieja."""
        if not (self.DOCS / "index.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina, idioma in (("index.html", "ru"), ("es/index.html", "es"),
                               ("en/index.html", "en")):
            barra = (self.DOCS / pagina).read_text(encoding="utf-8").split(
                'nav class="paginas">', 1)[1].split("</nav>", 1)[0]
            self.assertIn(html.escape(self.t[idioma]["diccionario"]["enlace"]), barra, pagina)
            self.assertIn(html.escape(self.t[idioma]["test"]["titulo"]), barra, pagina)

    # --- la marca ---

    def test_la_marca_nunca_se_queda_sin_nombre(self):
        """El título se esconde por CSS en pantallas medianas, así que el
        nombre accesible va en el `aria-label` del enlace: ahí está esté el
        texto a la vista o no."""
        if not (self.DOCS / "index.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina, idioma in (("index.html", "ru"), ("es/index.html", "es"),
                               ("semana-01/dia-1.html", "ru")):
            texto = (self.DOCS / pagina).read_text(encoding="utf-8")
            marca = re.search(r'<a class="marca[^>]*>', texto)
            self.assertTrue(marca, f"{pagina} no trae la marca")
            self.assertIn(f'aria-label="{html.escape(self.t[idioma]["titulo_sitio"])}"',
                          marca.group(0), pagina)
            # Y el icono es decorativo: el nombre ya lo da el enlace.
            self.assertIn('class="marca-icono"', texto, pagina)
            self.assertRegex(texto, r'class="marca-icono"[^>]*alt=""')

    def test_sin_el_archivo_del_icono_el_titulo_no_se_esconde(self):
        """La clase `con-icono` es lo que enciende el cambio. Sin ella el CSS
        no esconde el título nunca, porque esconderlo sin nada que poner en su
        lugar dejaría la barra sin marca ninguna."""
        self.assertIn(".marca.con-icono .marca-texto{display:none}", self.css)
        self.assertNotIn(".marca .marca-texto{display:none}", self.css)
        # Y la clase se pone MIRANDO el archivo, no siempre: con el icono
        # ausente la página sale sin `con-icono`, o sea con el título a la
        # vista a cualquier ancho. Es la misma regla que los <link> del icono.
        vacio = pathlib.Path(tempfile.mkdtemp())
        (vacio / "img").mkdir()
        antes = construir_sitio.DOCS
        try:
            construir_sitio.DOCS = vacio
            sin = construir_sitio.pagina(
                construir_sitio.cargar_config(), self.t["ru"],
                self.t["idiomas"], "ru", "x", "<p>x</p>")
        finally:
            construir_sitio.DOCS = antes
        # Se mira la ETIQUETA de la marca y no la página entera: `con-icono`
        # sale también en el CSS —es el selector de la regla— y un buscador de
        # texto sobre todo el HTML acusaría a la hoja de estilo. Es el mismo
        # error que acababa de cometer la guarda del audio.
        def etiqueta(pag):
            return re.search(r'<a class="marca[^>]*>', pag).group(0)

        self.assertNotIn("con-icono", etiqueta(sin),
                         "sin el archivo no puede encenderse el cambio")
        self.assertNotIn("marca-icono", etiqueta(sin))
        # Y con el archivo puesto, sí.
        if (self.DOCS / "img" / construir_sitio.ICONO_MARCA).exists():
            con = construir_sitio.pagina(
                construir_sitio.cargar_config(), self.t["ru"],
                self.t["idiomas"], "ru", "x", "<p>x</p>")
            self.assertIn("con-icono", etiqueta(con))

    def test_el_titulo_vuelve_justo_cuando_la_barra_da_para_el(self):
        """La invariante, y no el número: el corte de la eñe tiene que ser el
        ANCHO de la barra. Medido con la barra en 60rem, el ruso se partía en
        dos filas a 1024 y a 1280 con trescientos píxeles libres al lado:
        «Испанский с нуля для русскоговорящих» más los cinco enlaces no caben
        en 960 px. Si alguien ensancha la barra y no mueve el corte —o al
        revés— vuelve esa franja rota."""
        barra = float(re.search(
            r"header\.sitio \.envoltorio\{max-width:([\d.]+)rem\}", self.css).group(1))
        corte = float(re.search(
            r"@media\(max-width:([\d.]+)rem\)\{\s*header\.sitio \.marca\.con-icono",
            self.css).group(1))
        self.assertAlmostEqual(barra, corte + 0.01, places=2,
                               msg=f"la barra mide {barra}rem y la eñe se va en {corte}rem")

    def test_en_el_movil_el_menu_se_parte_y_no_esconde_nada(self):
        """Con tres enlaces cabían en una línea y el desplazamiento no se
        notaba; con cinco, los dos últimos quedaban detrás de un deslizamiento
        y sin ninguna señal —`scrollbar-width:none` esconde hasta la barra—,
        que es la forma más fiable de que nadie los encuentre."""
        self.assertRegex(self.css, r"header\.sitio nav\.paginas\{[^}]*flex-wrap:wrap")


class TestElDiccionario(unittest.TestCase):
    """La página con las 2.985 palabras del curso, buscable (2026-10-29).

    Sirve al alumno —«¿cómo se dice X?»— y es lo único de esta tanda que
    además puede traer visitas: la gente busca palabras sueltas, y esto es
    UNA página y no 2.985 páginas finas, que es lo que AdSense rechaza."""

    DOCS = RAIZ / "docs"

    @classmethod
    def setUpClass(cls):
        cls.audio = (construir_sitio.indice_de_audio(cls.DOCS)
                     if (cls.DOCS / "audio" / construir_sitio.INDICE_AUDIO).exists() else {})
        cls.palabras = construir_sitio.palabras_del_curso(CAL, cls.audio)

    # --- qué entra en el diccionario ---

    def test_la_traduccion_siempre_trae_ruso(self):
        """A veces la segunda columna no es una traducción sino la variante
        americana —«el zumo → el jugo», por la regla 8— y en un diccionario
        eso se lee como que «zumo» significa «jugo» en ruso."""
        for p in self.palabras:
            self.assertTrue(quiz_lexico.CIRILICA.search(p["ru"]),
                            f"«{p['es']}» se traduce por «{p['ru']}»")

    def test_cada_palabra_sale_una_vez_y_en_su_primera_leccion(self):
        """De las 3.155 filas de las dos tablas salen 2.985 palabras: una que
        se glosa en un domingo y se enseña el lunes es la misma palabra. Se
        conserva la PRIMERA, que es donde el curso la introduce."""
        vistas = [p["es"].lower() for p in self.palabras]
        self.assertEqual(len(vistas), len(set(vistas)))
        self.assertGreater(len(self.palabras), 2900)
        por_palabra = {}
        for d in construir_sitio.escritas(CAL):
            _, filas = exportar_anki.filas_de(d.ruta)
            for fila in filas or []:
                if len(fila) >= 2:
                    es = quiz_lexico.limpiar(fila[0]).lower()
                    por_palabra.setdefault(es, d.numero)
        for p in self.palabras:
            self.assertEqual(p["dia"].numero, por_palabra[p["es"].lower()], p["es"])

    def test_se_ordena_por_la_palabra_y_no_por_el_articulo(self):
        """Un diccionario busca «casa» y no «la casa». Y hay que pelar por
        TURNOS: «el / la cantante» pierde el «el», y entonces hay que quitar
        la barra para llegar a «la» y el artículo otra vez para llegar a
        «cantante». De una pasada se quedaba en «/ la cantante» y abría la
        lista entera."""
        orden = [p["es"] for p in self.palabras]
        # Una cadena alfabética de verdad: banco < cantante < casa < zapatos.
        # Solo se cumple si se pelan los artículos Y los separadores, y
        # «el / la cantante» es el caso que obliga a hacerlo por turnos: de
        # una pasada se quedaba en «/ la cantante» y abría la lista entera.
        cadena = ["el banco", "el / la cantante", "la casa", "los zapatos"]
        sitios = []
        for entrada in cadena:
            self.assertIn(entrada, orden, f"«{entrada}» ya no está en el curso")
            sitios.append(orden.index(entrada))
        self.assertEqual(sitios, sorted(sitios),
                         f"el orden no es alfabético por la palabra: {list(zip(cadena, sitios))}")

    # --- la página ---

    def test_las_tres_paginas_traen_la_lista_entera(self):
        if not (self.DOCS / "slovar.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina in ("slovar.html", "es/slovar.html", "en/slovar.html"):
            texto = (self.DOCS / pagina).read_text(encoding="utf-8")
            self.assertEqual(len(self.palabras), texto.count("<li data-l="), pagina)
            # La caja nace oculta: sin JavaScript no filtraría nada.
            self.assertIn('class="dicc-caja" hidden', texto, pagina)
            self.assertIn('id="dicc-vacio" hidden', texto, pagina)

    def test_la_pagina_carga_el_reproductor_aunque_no_sirva_ningun_boton(self):
        """Los ▶ los pone el guion al llegar las voces, así que el HTML
        servido no trae ni un `.suena` y `pagina()` lo deducía mirando el
        cuerpo: eran botones que no sonaban. Se vio pulsándolos en el
        navegador, no leyendo el código."""
        if not (self.DOCS / "slovar.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina in ("slovar.html", "es/slovar.html", "en/slovar.html"):
            texto = (self.DOCS / pagina).read_text(encoding="utf-8")
            self.assertNotIn('class="suena"', texto, f"{pagina}: el HTML ya trae botones")
            self.assertIn("var sonando=null, reproductor=new Audio()", texto,
                          f"{pagina}: sin reproductor los ▶ no suenan")

    def test_las_voces_van_aparte_y_en_el_mismo_orden(self):
        """Veinte caracteres al azar por palabra no los comprime nadie: con
        los hashes dentro la página pesaba 142 KB comprimidos y sin ellos 83.
        Y solo le sirven a quien tiene JavaScript, que es el único que puede
        oírlos."""
        fichero = self.DOCS / construir_sitio.VOCES
        if not fichero.exists():
            self.skipTest("el sitio todavía no está construido")
        voces = json.loads(fichero.read_text(encoding="utf-8"))
        self.assertEqual(len(voces), len(self.palabras),
                         "el fichero de voces y la lista no miden lo mismo")
        for p, v in zip(self.palabras, voces):
            self.assertEqual(p["mp3"], v, p["es"])
            if v:
                self.assertTrue((self.DOCS / "audio" / f"{v}.mp3").exists(),
                                f"falta docs/audio/{v}.mp3")
        self.assertGreater(sum(1 for v in voces if v), 2800)

    def test_la_pagina_no_se_vuelve_a_engordar(self):
        """El tope existe porque la primera versión traía el ▶ y el enlace
        escritos en cada fila y pesaba 142 KB comprimidos, que es lo que un
        lector se descarga. Hoy son 83, y de esos la mayor parte son las
        palabras mismas: el contenido, que no se puede encoger."""
        pagina = self.DOCS / "slovar.html"
        if not pagina.exists():
            self.skipTest("el sitio todavía no está construido")
        import gzip
        comprimida = len(gzip.compress(pagina.read_bytes())) / 1024
        self.assertLess(comprimida, 100,
                        f"la página del diccionario pesa {comprimida:.0f} KB comprimida")

    def test_el_enlace_del_pie_resuelve_desde_todas_las_profundidades(self):
        """Es la SÉPTIMA vez que esta suite mira una ruta relativa por el
        mismo motivo —el conmutador de idioma, las tarjetas del mapa, los
        destinos del probador, las fuentes, los iconos y la portada de
        compartir—: una ruta escrita sin tener en cuenta en qué carpeta está
        la página."""
        if not (self.DOCS / "slovar.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina in ("index.html", "kurs.html", "es/index.html", "en/kurs.html",
                       "semana-01/dia-1.html", "test.html"):
            ruta = self.DOCS / pagina
            texto = ruta.read_text(encoding="utf-8")
            m = re.search(r'href="([^"]*slovar\.html)"', texto)
            self.assertTrue(m, f"{pagina} no enlaza el diccionario")
            destino = (ruta.parent / m.group(1)).resolve()
            self.assertTrue(destino.exists(), f"{pagina}: «{m.group(1)}» no existe")

    def test_esta_en_el_sitemap_en_los_tres_idiomas(self):
        mapa = self.DOCS / "sitemap.xml"
        if not mapa.exists():
            self.skipTest("el sitio todavía no está construido")
        texto = mapa.read_text(encoding="utf-8")
        for prefijo in ("", "es/", "en/"):
            self.assertIn(f"/{prefijo}slovar.html<", texto, prefijo or "ru")

    def test_los_tres_idiomas_traen_los_textos(self):
        t = construir_sitio.cargar_textos()
        claves = ("titulo", "subtitulo", "entrada", "buscar", "nada", "cuantas",
                  "encontradas", "urok", "enlace", "meta",
                  "sentido_es", "sentido_ru", "cuantas_ru")
        for idioma in ("ru", "es", "en"):
            for c in claves:
                self.assertTrue(str(t[idioma]["diccionario"].get(c, "")).strip(),
                                f"falta diccionario.{c} en {idioma}")
            for clave in ("cuantas", "cuantas_ru", "encontradas", "meta"):
                self.assertIn("{n}", t[idioma]["diccionario"][clave], f"{idioma}.{clave}")


class TestElSentidoRuso(unittest.TestCase):
    """El diccionario y la baraja al revés: ruso → español (2026-10-30).

    No escribe una palabra nueva ni cuesta un céntimo: son las mismas 2.985
    entradas agrupadas por su columna rusa. Lo que este sentido puede enseñar
    y el otro no es que «автобус» tiene cinco formas en español.

    La muestra con los datos de verdad encontró lo que decide si funciona:
    1.080 celdas rusas traen una glosa y en 7 va DELANTE —«(космический)
    корабль»—, así que sin quitarla esas siete se van al principio de la lista
    bajo el paréntesis y no las encuentra nadie."""

    DOCS = RAIZ / "docs"

    @classmethod
    def setUpClass(cls):
        audio = (construir_sitio.indice_de_audio(cls.DOCS)
                 if (cls.DOCS / "audio" / construir_sitio.INDICE_AUDIO).exists() else {})
        cls.palabras = construir_sitio.palabras_del_curso(CAL, audio)
        cls.grupos = exportar_anki.agrupar_por_ruso([p["ru"] for p in cls.palabras])

    # --- la clave: bajo qué palabra se ordena una entrada rusa ---

    def test_la_glosa_no_cuenta_vaya_delante_o_detras(self):
        """Las siete con la glosa delante son las que lo destaparon."""
        for ru, clave in (("(космический) корабль", "корабль"),
                          ("«хорошо» (7–8,9)", "хорошо"),
                          ("(следующие) выходные", "выходные"),
                          ("их (о вещах)", "их"),
                          ("мо́та", "мота")):
            self.assertEqual(exportar_anki.clave_rusa(ru), clave, ru)

    def test_la_barra_corta_y_la_coma_no(self):
        """Medido sobre las 3.001 entradas, no elegido a ojo: la barra separa
        FORMAS de una entrada («его / её») y la coma y el punto volado separan
        VARIAS entradas en una celda («идти, ходить, ехать»). Cortando por la
        coma salía una tarjeta que preguntaba «идти, ходить, ехать» y
        respondía «ir · quedar bien / mal · tardar · nevar»."""
        self.assertEqual(exportar_anki.clave_rusa("его / её (уточнение)"), "его")
        self.assertEqual(exportar_anki.clave_rusa("идти, ходить, ехать"),
                         "идти, ходить, ехать")
        self.assertEqual(exportar_anki.clave_rusa("аккаунт · пароль"),
                         "аккаунт · пароль")

    def test_una_entrada_que_no_empieza_en_ruso_se_queda_fuera(self):
        """Una entrada de un diccionario ruso empieza por una palabra rusa.
        Hoy es una sola fila, la misma que descarta el canal de Telegram."""
        g = exportar_anki.agrupar_por_ruso(
            ["tomar = прежде всего пить", "стул", "", "кот"])
        self.assertEqual([len(x) for x in g], [1, 1])
        self.assertEqual(sorted(i for x in g for i in x), [1, 3])

    # --- el reparto ---

    def test_cada_palabra_cae_en_una_entrada_y_solo_en_una(self):
        puestos = [i for g in self.grupos for i in g]
        self.assertEqual(len(puestos), len(set(puestos)))
        # Lo que se queda fuera es lo que no empieza por una letra rusa, y hoy
        # son cuatro de 2.985: si eso crece, algo se está perdiendo en
        # silencio.
        self.assertLessEqual(len(self.palabras) - len(puestos), 10)

    def test_las_entradas_van_en_orden_ruso(self):
        claves = [exportar_anki.clave_rusa(self.palabras[g[0]]["ru"])
                  for g in self.grupos]
        self.assertEqual(claves, sorted(claves))

    def test_autobus_junta_sus_cinco_formas(self):
        """La entrada que justifica este sentido entero."""
        for g in self.grupos:
            if exportar_anki.clave_rusa(self.palabras[g[0]]["ru"]) == "автобус":
                dichos = [self.palabras[i]["es"] for i in g]
                self.assertGreaterEqual(len(dichos), 4, dichos)
                self.assertTrue(any("guagua" in d for d in dichos), dichos)
                return
        self.fail("«автобус» no está en el diccionario")

    def test_hay_menos_entradas_que_palabras_y_no_muchas_menos(self):
        """2.985 palabras dan unas 2.800 entradas. Si dieran 2.985 es que no
        se agrupa nada; si dieran 2.000, que se está juntando lo que no va
        junto."""
        self.assertLess(len(self.grupos), len(self.palabras))
        self.assertGreater(len(self.grupos), len(self.palabras) * 0.85)

    # --- la página ---

    def test_la_pagina_NO_escribe_las_palabras_dos_veces(self):
        """El sentido ruso se arma en el navegador con las filas que ya están.
        Servirlo doblaría el peso de la página, que es lo que se evitó sacando
        los nombres de los MP3 a su propio fichero."""
        js = construir_sitio.DICCIONARIO_JS
        self.assertIn("montarRuso", js)
        self.assertIn("dicc-ruso", js)
        pagina = self.DOCS / "slovar.html"
        if not pagina.exists():
            self.skipTest("el sitio todavía no está construido")
        texto = pagina.read_text(encoding="utf-8")
        hueco = re.search(r'<ul class="dicc-lista" id="dicc-ruso"[^>]*>(.*?)</ul>',
                          texto, re.S)
        self.assertTrue(hueco, "falta la lista del sentido ruso")
        self.assertEqual(hueco.group(1).strip(), "",
                         "el sentido ruso viene servido y debería armarlo el guion")

    def test_el_fichero_del_sentido_ruso_son_solo_numeros(self):
        ruta = self.DOCS / construir_sitio.RUSO
        if not ruta.exists():
            self.skipTest("el sitio todavía no está construido")
        grupos = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual(grupos, self.grupos)
        for g in grupos:
            for i in g:
                self.assertIsInstance(i, int)
        # Y pesa lo que pesan unos números: con los textos dentro serían las
        # 2.985 palabras escritas por segunda vez.
        self.assertLess(ruta.stat().st_size, 60_000)

    def test_sin_el_fichero_no_sale_el_boton(self):
        """Un botón que abre una lista vacía es peor que no tener el botón:
        `mando.hidden=false` solo puede vivir dentro del `then` del fetch, y
        detrás de la guarda que descarta una respuesta vacía."""
        js = construir_sitio.DICCIONARIO_JS
        i_guarda = js.find("if(!g||!g.length)return;")
        i_boton = js.find("mando.hidden=false")
        self.assertGreater(i_guarda, 0, "falta la guarda de la respuesta vacía")
        self.assertGreater(i_boton, i_guarda,
                           "el botón se enseña antes de saber si hay entradas")

    def test_el_play_de_una_entrada_rusa_se_anuncia_en_espanol(self):
        """Lo que suena es la palabra española, así que leerle al lector de
        pantalla el <b> —que ahí es el ruso— sería mentirle."""
        js = construir_sitio.DICCIONARIO_JS
        self.assertIn("data-voz", js)
        self.assertIn("li.getAttribute('data-voz')", js)

    # --- la baraja ---

    def test_solo_una_nota_de_cada_entrada_saca_la_tarjeta_de_vuelta(self):
        """171 palabras rusas tienen varios españoles. Si cada nota sacara su
        tarjeta habría anversos repetidos con respuestas distintas, que en
        repaso espaciado es ruido puro."""
        tarjetas = exportar_apkg.tarjetas_del_curso(CAL)
        vuelta = exportar_apkg.reversos(tarjetas)
        grupos = exportar_anki.agrupar_por_ruso([t[1] for t in tarjetas])
        self.assertEqual(len(vuelta), len(grupos))
        for g in grupos:
            self.assertIn(g[0], vuelta)
            for otro in g[1:]:
                self.assertNotIn(otro, vuelta)
            # Y la que la saca las lleva TODAS.
            for i in g:
                self.assertIn(tarjetas[i][0], vuelta[g[0]])

    def test_la_tarjeta_de_vuelta_cuelga_de_un_campo_condicional(self):
        """Es la misma forma que `{{#Imagen}}`: Anki no crea la tarjeta cuando
        el campo está vacío, y es lo que deja una por palabra rusa."""
        plantillas = {p["name"]: p for p in exportar_apkg.PLANTILLAS}
        self.assertIn("русский → español", plantillas)
        p = plantillas["русский → español"]
        self.assertIn("{{#Todos}}", p["qfmt"])
        self.assertIn("{{/Todos}}", p["qfmt"])
        self.assertIn("{{Todos}}", p["afmt"])

    def test_el_campo_nuevo_va_al_FINAL(self):
        """El modelo tiene un id fijo para que volver a importar actualice la
        baraja del alumno en vez de crearle otra al lado. Moviendo los campos
        que ya existen, sus notas se reordenarían solas."""
        self.assertEqual(exportar_apkg.CAMPOS[:6],
                         ["Espanol", "Ruso", "Ejemplo", "Imagen", "Audio", "Leccion"])
        self.assertEqual(exportar_apkg.CAMPOS[-1], "Todos")

    def test_el_manifiesto_dice_cuantas_entradas_rusas_hay(self):
        ruta = self.DOCS / "vocabulario" / exportar_apkg.MANIFIESTO
        if not ruta.exists():
            self.skipTest("la baraja todavía no está generada")
        m = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual(m["entradas_rusas"], len(self.grupos))


class TestGrabarseYOirse(unittest.TestCase):
    """El botón de grabarse, del 2026-10-29.

    El curso pide grabarse en 77 lecciones —«запишите себя»— y el sitio no
    ofrecía dónde. Nada sale del navegador: la grabación vive en memoria y
    muere con la pestaña."""

    DOCS = RAIZ / "docs"

    def setUp(self):
        self.js = construir_sitio.GRABAR_JS
        self.t = construir_sitio.cargar_textos()

    def test_la_grabacion_no_sale_del_navegador(self):
        """Es la promesa que hacen el propio bloque y la política de
        privacidad, y la única de aquí que no se puede arreglar después: una
        grabación que se escapó ya se escapó."""
        for fuga in ("fetch(", "XMLHttpRequest", "sendBeacon", "FormData",
                     "localStorage", "indexedDB", "showSaveFilePicker"):
            self.assertNotIn(fuga, self.js, f"el grabador usa {fuga}")

    def test_sin_microfono_el_bloque_NO_sale(self):
        """Un botón que no puede hacer nada es peor que ningún botón, y aquí
        además pediría un permiso para nada. Las dos salidas van ANTES de
        encender el bloque."""
        antes = self.js.split("caja.hidden=false")[0]
        for guarda in ("!navigator.mediaDevices", "typeof MediaRecorder==='undefined'"):
            self.assertIn(guarda, antes, f"falta la salida por {guarda}")
        # Y el hueco nace oculto: lo enciende el guion.
        hueco = construir_sitio._bloque_de_grabar(self.t["ru"], True)
        self.assertIn('id="grabar" hidden', hueco)

    def test_solo_donde_hay_audio_con_que_compararse(self):
        """Sin un ▶ en la página el ejercicio es grabarse contra nada."""
        self.assertEqual("", construir_sitio._bloque_de_grabar(self.t["ru"], False))

    def test_el_microfono_se_apaga_al_parar(self):
        """Sin `stop()` en cada pista, la pestaña se queda con el punto rojo
        encendido hasta que se cierra, y eso se lee como que el sitio sigue
        escuchando."""
        self.assertIn("flujo.getTracks().forEach", self.js)
        self.assertIn(".stop()", self.js)

    def test_no_se_fija_el_formato_de_grabacion(self):
        """Cada navegador graba en lo suyo —Safari en mp4, el resto en webm—
        y fijar un `mimeType` aquí dejaría a uno de los dos fuera."""
        self.assertIn("new MediaRecorder(flujo)", self.js)
        self.assertNotIn("mimeType:", self.js)

    def test_la_grabacion_anterior_se_tira(self):
        """Si no, cada toma deja su blob en memoria y la página de una sesión
        larga acaba cargando con todas."""
        self.assertIn("URL.revokeObjectURL", self.js)

    def test_la_politica_de_privacidad_declara_el_microfono(self):
        """Lo único que una política no puede hacer es describir mal lo que el
        sitio hace. Aquí no se recoge nada, pero el lector ve una petición de
        micrófono y merece saber por qué."""
        for idioma in ("ru", "es", "en"):
            pr = self.t[idioma]["privacidad"]
            self.assertTrue(str(pr.get("micro", "")).strip(), f"falta micro en {idioma}")
            texto = pr["micro_texto"]
            self.assertGreater(len(texto), 80, f"{idioma}: el apartado no explica nada")
        if not (self.DOCS / "privacy.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina, idioma in (("privacy.html", "ru"), ("es/privacy.html", "es"),
                               ("en/privacy.html", "en")):
            texto = (self.DOCS / pagina).read_text(encoding="utf-8")
            self.assertIn(html.escape(self.t[idioma]["privacidad"]["micro"]), texto, pagina)

    def test_sale_exactamente_donde_hay_un_boton_de_audio(self):
        """Y no en las 365. Diez días —tests y exámenes— no tienen un solo ▶
        en su cuerpo, así que ahí grabarse sería compararse con nada y el
        micrófono se pediría para eso. La guarda mira la relación y no un
        número: si mañana una lección pierde su audio, el bloque la sigue."""
        if not (self.DOCS / "semana-01" / "dia-1.html").exists():
            self.skipTest("el sitio todavía no está construido")
        con = sin = 0
        for d in DIAS:
            pagina = self.DOCS / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html"
            if not pagina.exists():
                continue
            texto = pagina.read_text(encoding="utf-8")
            hay_audio = 'class="suena"' in texto
            self.assertEqual(hay_audio, 'id="grabar"' in texto, str(pagina))
            con += hay_audio
            sin += not hay_audio
        self.assertGreater(con, 300)
        self.assertGreater(sin, 0, "ninguna lección se queda fuera: la regla no se ejercita")

    def test_los_tres_idiomas_traen_los_textos(self):
        claves = ("titulo", "entrada", "grabar", "parar", "oir", "otra",
                  "sin_permiso", "grabando")
        for idioma in ("ru", "es", "en"):
            for c in claves:
                self.assertTrue(str(self.t[idioma]["grabar"].get(c, "")).strip(),
                                f"falta grabar.{c} en {idioma}")
            # La entrada DICE que no sale del navegador: es la mitad de la
            # función, porque un micrófono sin explicación da miedo.
            self.assertGreater(len(self.t[idioma]["grabar"]["entrada"]), 80, idioma)


class TestElQuizDeVocabulario(unittest.TestCase):
    """Las cinco palabras del día, al cerrar la lección (2026-10-29).

    El profesor echaba en falta un test al final de cada lección. Se le dijo
    que serían unas 1.100 preguntas nuevas de trabajo de contenido y **eso era
    falso**: las palabras ya están escritas y traducidas en la tabla
    `Словарь дня`, así que las preguntas se arman de lo que hay. Cero
    contenido nuevo, 1.198 preguntas en 244 de los 365 días.

    El contrato es el de `pruebas.py` y el de `huecos.py`: a la mínima duda
    sobre una entrada se descarta, y si no quedan cuatro limpias esa lección
    se queda exactamente como está. Decirle a alguien que falló cuando acertó
    es lo que este proyecto no hace."""

    DOCS = RAIZ / "docs"

    # --- qué entrada sirve y cuál no ---

    def test_una_entrada_sucia_se_descarta_sola(self):
        """Cada marca significa que la celda no es una traducción limpia de
        una palabra, y las seis salen de entradas reales del curso."""
        casos = [
            (["el conductor (✗ не «кондуктор»)", "водитель"], "aviso entre paréntesis"),
            (["hay que + инф.", "нужно"], "una construcción, no una palabra"),
            (["sí / no", "да / нет"], "dos palabras en una"),
            (["igual 🌎", "одинаковый"], "marca de variante"),
            (["el zumo", "el jugo"], "la columna rusa trae español"),
            (["Спокойной ночи", "спокойной ночи"], "la columna española trae ruso"),
        ]
        for fila, por_que in casos:
            self.assertEqual([], quiz_lexico.usables([fila]), por_que)

    def test_una_traduccion_repetida_se_cae_entera(self):
        """Dos entradas con la misma traducción harían una pregunta con DOS
        respuestas correctas, y dos con la misma palabra, dos opciones
        iguales. Las dos vienen de la tabla, así que se descartan: no se
        arreglan."""
        filas = [["la casa", "дом"], ["el hogar", "дом"], ["el libro", "книга"]]
        self.assertEqual([("el libro", "книга")], quiz_lexico.usables(filas))
        filas = [["la carta", "письмо"], ["la carta", "меню"], ["el libro", "книга"]]
        self.assertEqual([("el libro", "книга")], quiz_lexico.usables(filas))

    def test_la_tonica_no_llega_a_la_pagina(self):
        """`la **ca**sa` es la entrada y `la casa` la palabra. Sin limpiar,
        el alumno leería los asteriscos."""
        self.assertEqual([("la casa", "дом")], quiz_lexico.usables([["la **ca**sa", "дом"]]))

    def test_con_menos_de_cuatro_limpias_no_hay_quiz(self):
        """La página se queda exactamente como está hoy."""
        with tempfile.TemporaryDirectory() as tmp:
            ruta = pathlib.Path(tmp) / "dia-1.md"
            ruta.write_text(
                "---\ntipo: leccion\nnumero: 1\n---\n\n"
                "## Словарь дня\n\n"
                "| Español | Русский | Пример |\n|---|---|---|\n"
                "| la casa | дом | x |\n| el libro | книга | y |\n",
                encoding="utf-8")
            self.assertEqual([], quiz_lexico.preguntas_de(ruta, 1))

    # --- lo que de verdad importa: que la respuesta sea la respuesta ---

    def test_la_correcta_es_la_palabra_de_esa_traduccion_en_las_365(self):
        """La comprobación de fondo, y mira la RELACIÓN y no un número: para
        cada pregunta de cada lección, la opción marcada como correcta tiene
        que ser la palabra que el profesor puso al lado de esa traducción en
        la tabla. Si algún día el lector se desalinea, esto se pone en rojo
        aunque el reparto de letras siga pareciendo sano."""
        revisadas = 0
        for d in DIAS:
            if not d.ruta.exists():
                continue
            preguntas = quiz_lexico.preguntas_de(d.ruta, d.numero)
            if not preguntas:
                continue
            _, filas = exportar_anki.filas_de(d.ruta)
            pares = {ru: es for es, ru in quiz_lexico.usables(filas)}
            for q in preguntas:
                self.assertIn(q["ru"], pares, f"{d.ruta}: «{q['ru']}» no está en la tabla")
                self.assertEqual(q["opciones"][q["correcta"]], pares[q["ru"]],
                                 f"{d.ruta}: «{q['ru']}»")
            revisadas += 1
        self.assertGreater(revisadas, 200, "casi ninguna lección trae quiz")

    def test_ninguna_pregunta_trae_dos_opciones_iguales(self):
        """Es el defecto que esta suite ya cazó dos veces en los tests
        escritos a mano (unidad 14 y semana 21): una pregunta con dos
        respuestas correctas."""
        for d in DIAS:
            if not d.ruta.exists():
                continue
            for q in quiz_lexico.preguntas_de(d.ruta, d.numero):
                self.assertEqual(len(set(q["opciones"])), len(q["opciones"]),
                                 f"{d.ruta}: {q['opciones']}")
                self.assertEqual(len(q["opciones"]), quiz_lexico.OPCIONES)
                self.assertTrue(0 <= q["correcta"] < len(q["opciones"]))

    def test_los_distractores_son_palabras_del_MISMO_dia(self):
        """Así el ejercicio es «reconozca las palabras de hoy» y no una mezcla
        con material de hace seis meses. De paso, construir una lección no
        necesita leer el curso entero."""
        for d in DIAS[:120]:
            if not d.ruta.exists():
                continue
            preguntas = quiz_lexico.preguntas_de(d.ruta, d.numero)
            if not preguntas:
                continue
            _, filas = exportar_anki.filas_de(d.ruta)
            suyas = {es for es, _ in quiz_lexico.usables(filas)}
            for q in preguntas:
                for o in q["opciones"]:
                    self.assertIn(o, suyas, f"{d.ruta}: «{o}» no es de esta lección")

    def test_los_dias_con_su_propio_test_no_llevan_este(self):
        """Dos tests en la misma página son ruido, y un `repaso` no tiene
        `Словарь дня` siquiera."""
        for d in DIAS:
            if d.ruta.exists() and d.tipo in quiz_lexico.SIN_QUIZ:
                self.assertEqual([], quiz_lexico.preguntas_de(d.ruta, d.numero), str(d.ruta))

    # --- el reparto de la respuesta correcta ---

    def test_la_correcta_esta_repartida_y_sin_ciclo(self):
        """Dos cosas a la vez, y las dos están aprendidas aquí:

        - REPARTIDA, porque el 2026-10-27 se midió que catorce de quince
          respuestas de un test de unidad eran la б) y marcando todo б se
          aprobaba la unidad sin saber nada.
        - SIN CICLO: una escalera а-б-в-а-б reparte igual de bien en el
          recuento y se adivina en dos lecciones. Es el mismo defecto con otra
          cara que tuvieron la letra de los tests y los mensajes de ánimo."""
        cuenta = Counter()
        escaleras = tres_iguales = lecciones = 0
        for d in DIAS:
            if not d.ruta.exists():
                continue
            preguntas = quiz_lexico.preguntas_de(d.ruta, d.numero)
            if not preguntas:
                continue
            lecciones += 1
            sitios = [q["correcta"] for q in preguntas]
            cuenta.update(sitios)
            paso = (sitios[1] - sitios[0]) % quiz_lexico.OPCIONES
            if all((sitios[i + 1] - sitios[i]) % quiz_lexico.OPCIONES == paso
                   for i in range(len(sitios) - 1)):
                escaleras += 1
            if any(sitios[i] == sitios[i + 1] == sitios[i + 2]
                   for i in range(len(sitios) - 2)):
                tres_iguales += 1
        self.assertEqual(0, escaleras, "hay lecciones con la secuencia en escalera")
        self.assertEqual(0, tres_iguales, "hay lecciones con tres respuestas iguales seguidas")
        total = sum(cuenta.values())
        for sitio in range(quiz_lexico.OPCIONES):
            parte = cuenta[sitio] / total
            self.assertGreater(parte, 0.28, f"la opción {sitio} sale el {parte:.0%}")
            self.assertLess(parte, 0.39, f"la opción {sitio} sale el {parte:.0%}")

    def test_reconstruir_el_sitio_no_mueve_ninguna_respuesta(self):
        """Determinista a propósito: si no, cada publicación cambiaría el test
        de 244 lecciones y el alumno vería otras preguntas al recargar."""
        for d in DIAS[:40]:
            if d.ruta.exists():
                self.assertEqual(quiz_lexico.preguntas_de(d.ruta, d.numero),
                                 quiz_lexico.preguntas_de(d.ruta, d.numero))

    # --- cómo queda en la página ---

    def test_el_bloque_nace_con_el_boton_oculto(self):
        """Como el resto del sitio: sin JavaScript sería un botón muerto, y el
        vocabulario ya está en su tabla más arriba con su traducción."""
        t = construir_sitio.cargar_textos()["ru"]
        bloque = construir_sitio._bloque_del_quiz(t, [{"ru": "дом", "opciones": ["a", "b", "c"], "correcta": 0}])
        self.assertIn('id="quiz-arranque" hidden', bloque)
        self.assertIn('<div id="quiz"></div>', bloque)
        # Y sin preguntas no se escribe nada en absoluto.
        self.assertEqual("", construir_sitio._bloque_del_quiz(t, []))

    def test_las_paginas_publicadas_lo_traen_donde_toca(self):
        if not (self.DOCS / "semana-01" / "dia-1.html").exists():
            self.skipTest("el sitio todavía no está construido")
        con = sin = 0
        for d in DIAS:
            pagina = self.DOCS / f"semana-{d.semana:02d}" / f"dia-{d.dia}.html"
            if not pagina.exists():
                continue
            texto = pagina.read_text(encoding="utf-8")
            espera = bool(quiz_lexico.preguntas_de(d.ruta, d.numero))
            self.assertEqual(espera, 'id="quiz-empezar"' in texto, str(pagina))
            self.assertEqual(espera, "window.CURSO_QUIZ=" in texto, str(pagina))
            con += espera
            sin += not espera
        self.assertGreater(con, 200)
        self.assertGreater(sin, 50, "los días con su propio test tienen que quedarse fuera")

    def test_la_palabra_fallada_se_puede_OIR(self):
        """Las palabras del quiz están locutadas desde el 2026-10-28, así que
        el ▶ del resultado no cuesta un céntimo. Y el mp3 tiene que existir:
        un botón que no suena es peor que ninguno.

        La única excepción admitida es un audio que volvió MUDO del locutor
        —hay dos: «toma» y «la vela · soplar las velas»—. Ahí no hay ▶ y es
        lo honrado, porque no hay nada que oír. Lo que la prueba no deja
        pasar es una palabra sin audio que NO esté en esa lista: eso sería
        audio perdido y no silencio."""
        if not (self.DOCS / "audio" / construir_sitio.INDICE_AUDIO).exists():
            self.skipTest("todavía no se ha generado el audio")
        indice = construir_sitio.indice_de_audio(self.DOCS)
        mudas = generar_audio.leer_mudos(self.DOCS / "audio")
        total = con_voz = 0
        sin_explicar = []
        for d in DIAS[:60]:
            if not d.ruta.exists():
                continue
            for q in quiz_lexico.preguntas_de(d.ruta, d.numero):
                total += 1
                palabra = q["opciones"][q["correcta"]]
                archivo = indice.get(palabra)
                if archivo:
                    con_voz += 1
                    self.assertTrue((self.DOCS / "audio" / archivo).exists(),
                                    f"falta docs/audio/{archivo}")
                elif palabra not in mudas:
                    sin_explicar.append((d.numero, palabra))
        self.assertGreater(total, 0)
        self.assertEqual([], sin_explicar, "hay palabras del quiz sin locutar")
        self.assertGreaterEqual(con_voz, total - len(mudas))

    def test_el_guion_del_quiz_no_lleva_las_respuestas_a_otro_sitio(self):
        """El quiz no se guarda y no cuenta para nada —lo dice su propia
        entrada— así que no puede escribir en `localStorage` ni salir a la
        red. Si algún día contara, habría que decirlo antes."""
        js = construir_sitio.QUIZ_JS
        for fuga in ("fetch(", "XMLHttpRequest", "sendBeacon", "localStorage"):
            self.assertNotIn(fuga, js, f"el quiz usa {fuga}")

    def test_los_tres_idiomas_traen_los_textos(self):
        t = construir_sitio.cargar_textos()
        claves = ("titulo", "entrada", "empezar", "instruccion", "de", "resultado",
                  "aciertos", "sin_fallos", "errores", "repetir")
        for idioma in ("ru", "es", "en"):
            for c in claves:
                self.assertTrue(str(t[idioma]["quiz"].get(c, "")).strip(),
                                f"falta quiz.{c} en {idioma}")


class TestElCalendarioYElCertificado(unittest.TestCase):
    """El año en casillas y el certificado de nivel, del 2026-10-29.

    El profesor preguntó qué más haría el sitio atractivo. Las dos cosas de
    este bloque salen de datos que YA estaban en el navegador —`curso.fechas`
    desde el saludo por su nombre, y `curso.hechas` desde el principio—: no
    miden nada nuevo, lo hacen visible. La racha era un número («7 дней») y
    ahora se ve dónde están los huecos, que es lo que hace volver.
    """

    DOCS = RAIZ / "docs"

    def setUp(self):
        self.js = construir_sitio.PROGRESO_JS
        self.t = construir_sitio.cargar_textos()

    # --- los niveles, que deciden cuándo hay certificado ---

    def test_los_niveles_salen_del_calendario(self):
        """Y no de dos números escritos a mano: el día que el profesor mueva
        una unidad de nivel, el certificado lo sigue solo."""
        niveles = construir_sitio.niveles_del_curso(CAL)
        esperado = {}
        for d in DIAS:
            esperado[d.nivel] = max(esperado.get(d.nivel, 0), d.numero)
        self.assertEqual({n["nivel"]: n["hasta"] for n in niveles}, esperado)
        # En orden ascendente, porque el guion se queda con el ÚLTIMO que esté
        # entero: desordenados, acabar el curso daría el certificado de A1.
        self.assertEqual([n["hasta"] for n in niveles],
                         sorted(n["hasta"] for n in niveles))

    def test_el_ultimo_nivel_llega_a_la_ultima_leccion(self):
        """`hasta` cuenta desde la lección 1 y no desde donde empieza el
        nivel: terminar A2 incluye haber hecho A1, y un certificado de A2 con
        el A1 a medias no diría la verdad."""
        niveles = construir_sitio.niveles_del_curso(CAL)
        self.assertEqual(niveles[-1]["hasta"], len(DIAS))

    def test_el_guion_exige_el_nivel_ENTERO_desde_la_leccion_1(self):
        """La guarda del bucle. Si alguien la cambiara por «las de este
        nivel», el certificado de A2 saldría sin haber hecho el A1 y nada
        fallaría."""
        self.assertIn("for(var w=1;w<=nv.hasta;w++)", self.js)

    def test_las_paginas_con_progreso_declaran_los_niveles(self):
        """`window.CURSO_NIVELES` es lo único que el navegador tiene para
        saber cuándo ofrecer el certificado."""
        if not (self.DOCS / "kurs.html").exists():
            self.skipTest("el sitio todavía no está construido")
        esperado = construir_sitio.niveles_del_curso(CAL)
        for pagina in ("index.html", "kurs.html", "es/index.html", "es/kurs.html",
                       "en/index.html", "en/kurs.html"):
            texto = (self.DOCS / pagina).read_text(encoding="utf-8")
            m = re.search(r"window\.CURSO_NIVELES=(\[.*?\]);", texto)
            self.assertTrue(m, f"{pagina} no declara CURSO_NIVELES")
            self.assertEqual(json.loads(m.group(1)), esperado, pagina)

    # --- los dos huecos en la página ---

    def test_los_dos_huecos_nacen_ocultos_y_vacios(self):
        """Como `#mio` y las barras del mapa, y por la razón escrita allí: una
        rejilla de 364 casillas en blanco y un botón de certificado que nadie
        ha ganado desaniman en la primera visita."""
        hueco = construir_sitio._calendario_y_diploma()
        for id_ in ("calendario", "diploma"):
            self.assertIn(f'id="{id_}"', hueco)
        self.assertEqual(hueco.count("hidden"), 2)
        # Vacíos de verdad: lo que los llena es el navegador. Un calendario
        # servido con casillas sería una rejilla en blanco para quien llega.
        self.assertNotIn("cal-dia", hueco)
        self.assertNotIn("<button", hueco)

    def test_el_calendario_va_ANTES_del_aviso_de_la_privacidad(self):
        """El orden del recuadro es el dato primero y la letra pequeña al
        final. Puesto detrás, el calendario quedaba debajo de un párrafo de
        cuatro líneas sobre localStorage, que es justo lo contrario de lo que
        se buscaba. Se vio en una captura, no leyendo el HTML."""
        if not (self.DOCS / "kurs.html").exists():
            self.skipTest("el sitio todavía no está construido")
        for pagina in ("index.html", "kurs.html", "es/index.html", "en/kurs.html"):
            texto = (self.DOCS / pagina).read_text(encoding="utf-8")
            mio = texto.split('id="mio"', 1)[1].split("</main>", 1)[0]
            self.assertLess(mio.index('id="calendario"'), mio.index("progreso-nota"), pagina)
            self.assertLess(mio.index('id="calendario"'), mio.index('id="diploma"'), pagina)

    def test_el_saludo_de_la_racha_se_mete_delante_del_calendario(self):
        """Con `appendChild` la racha caía debajo del certificado, o sea al
        final de todo. Es el titular del recuadro."""
        self.assertIn("contador.insertBefore(linea,antesDe)", self.js)

    # --- que las casillas se VEAN ---

    def _medidas(self):
        """Las medidas de la rejilla, leídas del CSS y no escritas aquí."""
        css = construir_sitio.CSS
        filas = re.search(r"\.cal-rejilla\{[^}]*grid-template-rows:repeat\(7,(\d+)px\)", css)
        hueco = re.search(r"\.cal-rejilla\{[^}]*gap:(\d+)px", css)
        celda = re.search(r"\.cal-dia\{[^}]*width:(\d+)px", css)
        relleno = re.search(r"\.cal-rejilla\{[^}]*padding:\d+px (\d+)px", css)
        ancho = re.search(r"--ancho:([\d.]+)rem", css)
        gutter = re.search(r"\.envoltorio\{[^}]*padding:0 (\d+)px", css)
        for nombre, m in (("filas", filas), ("gap", hueco), ("celda", celda),
                          ("padding", relleno), ("--ancho", ancho), ("envoltorio", gutter)):
            self.assertIsNotNone(m, f"no se pudo leer {nombre} del CSS")
        return {"celda": int(celda.group(1)), "fila": int(filas.group(1)),
                "hueco": int(hueco.group(1)), "relleno": int(relleno.group(1)),
                "prosa": float(ancho.group(1)) * 16 - 2 * int(gutter.group(1))}

    def test_las_columnas_del_curso_caben_en_la_columna_de_prosa(self):
        """La rejilla medía 731 px contra los 664 de la columna de texto, así
        que se salía en TODA pantalla y dependía siempre del desplazamiento
        que el guion le pone. El día que ese desplazamiento no llegó, lo que
        se vio fue el principio del curso, con las casillas del lector fuera
        de la pantalla. Ahora cabe, y el desplazamiento se queda para el
        móvil.

        Las columnas son las SEMANAS del curso y salen del calendario, no de
        un número escrito aquí: el día que el curso cambie de largo, esta
        cuenta lo sigue."""
        m = self._medidas()
        columnas = math.ceil(len(DIAS) / 7)
        ancho = columnas * m["celda"] + (columnas - 1) * m["hueco"] + 2 * m["relleno"]
        self.assertLessEqual(
            ancho, m["prosa"],
            f"las {columnas} columnas miden {ancho} px y la prosa {m['prosa']:.0f}")

    def test_hay_una_casilla_por_LECCION_y_el_rotulo_dice_la_fecha(self):
        """Lo que pidió el profesor: «debería marcarse por lección, lección 1
        cuadradito 1, y cuando pongas el ratón diga la fecha».

        Antes era una casilla por DÍA, al estilo del calendario de GitHub, y
        eso tiene un defecto que él encontró usándolo: un día puede llevar
        cinco lecciones, así que al marcar la segunda del día el cuadro ya
        estaba pintado y no cambiaba nada a la vista.

        Esto mira el guion, que es donde vive la decisión: el bucle va de 1 a
        `total` lecciones —no 364 días—, la casilla se pinta mirando las
        lecciones hechas, y el rótulo lleva la fecha guardada cuando la hay.
        """
        js = self.js
        self.assertIn("for(var q=1;q<=total;q++)", js, "el bucle ya no es por lección")
        self.assertIn("if(puestas[q])clases+=' hecho'", js)
        self.assertIn("if(cuando[q])rot+=' · '+cuando[q]", js,
                      "el rótulo no dice la fecha")
        # Y la fecha se apunta al marcar, que es lo único que la puede saber.
        self.assertIn("anotarCuando(n,i<0)", js)
        self.assertIn("if(puesta)c[n]=hoy(); else delete c[n]", js,
                      "desmarcar tiene que borrar su fecha")

    def test_la_fecha_de_cada_leccion_no_entra_en_el_codigo_de_respaldo(self):
        """El código son 46 bytes de lecciones hechas y cabe en 68 caracteres
        pegables. Meterle las fechas lo haría crecer y rompería los códigos
        que la gente ya tiene guardados, que es lo único de este bloque que
        no se puede arreglar después."""
        js = self.js
        codigo = js.split("function aCodigo(")[1].split("function ")[0]
        self.assertNotIn("CLAVE_CUANDO", codigo)
        self.assertNotIn("cuandoSe", codigo)

    def test_una_leccion_sin_fecha_guardada_no_se_inventa_ninguna(self):
        """Las marcadas antes de que esto existiera, y las que vienen de un
        código de respaldo, no tienen fecha. El rótulo dice la lección y nada
        más: una fecha inventada sería peor que ninguna."""
        js = self.js
        # La fecha se añade SOLO si está, y lo único que la puede sustituir es
        # el rótulo de «aquí lo dejó», que no es una fecha.
        cola = js.split("if(cuando[q])")[1].split("c.title=rot")[0]
        self.assertNotIn("hoy()", cola, "se cuela la fecha de hoy en una lección vieja")
        self.assertIn("T.calendario_aqui", cola)
        # Y un `curso.cuando` estropeado cae en vacío en vez de reventar.
        self.assertIn("return (v&&typeof v==='object'&&!Array.isArray(v))?v:{}", js)

    def test_la_casilla_es_cuadrada(self):
        """El alto sale de `grid-template-rows` y el ancho de `.cal-dia`: dos
        sitios para un cuadrado, así que uno puede quedarse viejo."""
        m = self._medidas()
        self.assertEqual(m["celda"], m["fila"])

    def test_el_recuadro_de_donde_vas_no_invade_la_casilla_de_al_lado(self):
        """Un `outline` se dibuja FUERA de la casilla: con el hueco en 2 px,
        un trazo de 2 con desplazamiento de 1 se metería en la vecina."""
        css = construir_sitio.CSS
        m = re.search(r"\.cal-dia\.aqui\{outline:(\d+)px[^}]*outline-offset:(\d+)", css)
        self.assertIsNotNone(m, "no se pudo leer el recuadro de hoy")
        trazo, fuera = int(m.group(1)), int(m.group(2))
        medidas = self._medidas()
        self.assertLessEqual(trazo + fuera, medidas["hueco"] + medidas["relleno"],
                             "el recuadro de hoy se sale por el borde de la rejilla")
        self.assertLessEqual(trazo + fuera, medidas["hueco"] + medidas["celda"])

    def test_el_desplazamiento_hasta_hoy_se_vuelve_a_poner(self):
        """Puesto una sola vez se pierde si la página aún se está componiendo,
        y lo que queda es la rejilla anclada en enero. Se repite en el
        siguiente fotograma y al acabar de cargar, y SOLO si sigue en cero:
        si no, le quitaría la rejilla de las manos a quien la esté moviendo."""
        js = self.js
        self.assertIn("requestAnimationFrame(alFinal)", js)
        self.assertIn("window.addEventListener('load',alFinal)", js)
        cuerpo = js.split("var alFinal=function(){")[1].split("};")[0]
        self.assertIn("if(rejilla.scrollLeft)return", cuerpo,
                      "se repone el desplazamiento aunque el lector lo haya movido")

    # --- los textos ---

    def test_los_tres_idiomas_traen_los_textos_nuevos(self):
        claves = ("calendario", "calendario_nota", "calendario_rotulo",
                  "calendario_aqui", "calendario_lecciones",
                  "diploma_boton", "diploma_pide_nombre", "diploma_titulo",
                  "diploma_sub", "diploma_quien", "diploma_que", "diploma_fecha",
                  "diploma_aviso")
        for idioma in ("ru", "es", "en"):
            pr = self.t[idioma]["progreso"]
            for c in claves:
                self.assertIn(c, pr, f"falta {c} en {idioma}")
                self.assertTrue(str(pr[c]).strip(), f"{idioma}.{c} está vacío")

    def test_los_huecos_de_las_plantillas_son_los_que_el_guion_rellena(self):
        """Un `{n}` que nadie sustituye se imprime tal cual en la página."""
        for idioma in ("ru", "es", "en"):
            pr = self.t[idioma]["progreso"]
            self.assertEqual(set(re.findall(r"\{(\w+)\}", pr["calendario_nota"])),
                             {"n", "total", "lecciones"}, idioma)
            self.assertEqual(set(re.findall(r"\{(\w+)\}", pr["calendario_rotulo"])),
                             {"n", "semana", "dia"}, idioma)
            self.assertEqual(set(re.findall(r"\{(\w+)\}", pr["diploma_boton"])),
                             {"nivel"}, idioma)
            self.assertEqual(set(re.findall(r"\{(\w+)\}", pr["diploma_que"])),
                             {"nivel", "n"}, idioma)
            # El plural de los días lo pone `racha_dias`, que ya existía: el
            # ruso declina (1 день / 2-4 дня / 5+ дней) y un «5 день» en la
            # pantalla delata que el texto no lo escribió nadie.
            self.assertEqual(len(pr["racha_dias"]), 3, idioma)
            # Y el de las lecciones, por lo mismo: «2 урок» en la cabecera de
            # la rejilla delata lo mismo que un «5 день».
            self.assertEqual(len(pr["calendario_lecciones"]), 3, idioma)

    def test_el_certificado_dice_que_NO_es_oficial(self):
        """Es la línea que lo hace honrado, y va en el propio papel y no solo
        en la página: el PNG se comparte suelto."""
        for idioma, marcas in (("ru", ("не официальн",)),
                               ("es", ("No es un documento oficial",)),
                               ("en", ("not an official",))):
            aviso = self.t[idioma]["progreso"]["diploma_aviso"]
            self.assertTrue(any(m.lower() in aviso.lower() for m in marcas),
                            f"{idioma}: «{aviso}»")
        self.assertIn("T.diploma_aviso", self.js, "el aviso no se dibuja en el PNG")

    def test_el_certificado_no_se_atribuye_el_cervantes(self):
        """La decisión del 2026-10-27: el sitio habla del EXAMEN, que es un
        hecho, no de una autoría ni de un aval prestado. Un certificado es
        justo donde eso costaría más caro."""
        for idioma in ("ru", "es", "en"):
            pr = self.t[idioma]["progreso"]
            junto = " ".join(str(v) for k, v in pr.items() if k.startswith("diploma"))
            for palabra in ("Cervantes", "Сервантес", "DELE", "ДЕЛЕ"):
                self.assertNotIn(palabra.lower(), junto.lower(), f"{idioma}: {palabra}")

    # --- el dibujo del certificado ---

    def test_la_paleta_del_certificado_es_la_CLARA_del_sitio(self):
        """Va escrita en el guion y no leída de las variables del CSS: un
        certificado se imprime, así que es siempre la versión clara, y
        leyéndola quien tenga el tema oscuro se descargaría un papel negro.

        El precio de esa copia es que se queda vieja, que es lo que ya le pasa
        a `tarjeta_social.py`. Por eso se compara con el CSS aquí: si alguien
        cambia la paleta, esto se pone en rojo y no se descubre mirando un
        PNG."""
        raiz = construir_sitio.CSS.split(":root{", 1)[1].split("}", 1)[0]
        css = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{3,8})", raiz))
        for variable, nombre in (("papel", "PAPEL"), ("tinta", "TINTA"),
                                 ("acento", "ACENTO"), ("tenue", "TENUE")):
            self.assertIn(variable, css, f"el CSS ya no declara --{variable}")
            self.assertIn(f"{nombre}='{css[variable]}'", self.js,
                          f"el certificado no usa el {variable} del sitio ({css[variable]})")
        self.assertNotIn("getComputedStyle", self.js,
                         "el certificado lee la paleta del tema: de noche saldría negro")

    def test_el_lienzo_solo_pide_grosores_que_existen(self):
        """Las caras del sitio son 400 y 700. Pidiendo 600 el navegador no
        encuentra ninguna y engorda la de 400 por su cuenta, que no es la
        letra del sitio. Salió mirando el PNG, no leyendo el código."""
        grosores = set(re.findall(r"g\.font='(\d+) ", self.js))
        declarados = set(re.findall(r"font-weight:(\d+)", construir_sitio.CARAS))
        self.assertTrue(grosores, "el certificado no fija ningún grosor")
        self.assertTrue(grosores <= declarados,
                        f"pide {sorted(grosores - declarados)} y el sitio solo trae {sorted(declarados)}")

    def test_las_fuentes_se_piden_por_su_nombre_antes_de_dibujar(self):
        """`fonts.ready` NO basta: cada cara lleva `unicode-range`, así que el
        navegador no se baja la cirílica hasta que algo la usa, y dibujar en
        un lienzo no cuenta como usarla."""
        self.assertIn("document.fonts.load('700 46px Onest'", self.js)
        self.assertIn("document.fonts.load('400 56px Literata'", self.js)
        # Y si la carga falla el certificado se dibuja igual, con la letra que
        # haya: quedarse sin papel sería peor que quedarse sin tipografía.
        self.assertIn(").then(pintar,pintar)", self.js)

    def test_la_rejilla_y_el_contador_cuentan_lo_MISMO(self):
        """Las dos miran `hechasAhora`, la lista que el contador ya tiene
        leída. Con una lectura propia, una lección podría salir contada
        arriba y no pintada abajo —o al revés— y las dos cifras de la misma
        caja se contradirían sin que nada fallara.

        Hasta el 2026-10-30 la rejilla era de DÍAS y miraba `curso.fechas`;
        esta guarda decía eso mismo de aquel contrato. La racha sigue
        mirándolo, y por eso cada clave se declara una sola vez."""
        self.assertIn("var puestas={};hechasAhora.forEach", self.js)
        self.assertIn("{n:hechasAhora.length,total:total,", self.js)
        for clave in ("CLAVE_HECHAS='curso.hechas'", "CLAVE_FECHAS='curso.fechas'",
                      "CLAVE_CUANDO='curso.cuando'"):
            self.assertEqual(self.js.count(clave), 1, clave)


class TestElFondoDeLosDibujos(unittest.TestCase):
    """Los 300 dibujos tienen que compartir EXACTAMENTE un crema.

    El generador devuelve cada uno sobre un fondo parecido pero nunca igual, y
    —lo que de verdad se ve— distinto entre un dibujo y otro: medido antes de
    corregirlos, el libro estaba en (242,233,218) y el perro en (255,248,236).
    A 56 px en una tabla no se nota; a 96 px y en fila, que es como salen los
    seis de la portada, se lee como que unas fichas están más sucias que otras.
    Lo vio el profesor comparando el móvil con el escritorio.

    La prueba mira los DOCE de la portada, que son los que se ven grandes."""

    def test_los_doce_de_la_portada_comparten_el_crema(self):
        indice = RAIZ / "docs" / "img" / "indice.json"
        if not indice.exists():
            self.skipTest("no hay dibujos generados")
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("sin Pillow")
        sys.path.insert(0, str(RAIZ / "scripts"))
        import igualar_dibujos
        objetivo = igualar_dibujos.crema_de_la_pagina()
        idx = json.loads(indice.read_text(encoding="utf-8"))
        vistos = 0
        for palabra in construir_sitio.PORTADA_DIBUJOS:
            nombre = idx.get(palabra)
            if not nombre:
                continue
            ruta = RAIZ / "docs" / "img" / nombre
            if not ruta.exists():
                continue
            vistos += 1
            fondo = igualar_dibujos.fondo_de(Image.open(ruta).convert("RGB"))
            peor = max(abs(fondo[c] - objetivo[c]) for c in range(3))
            self.assertLessEqual(peor, 3, f"{palabra}: fondo {fondo}, esperado {objetivo}")
        self.assertEqual(vistos, 12)

    def test_el_objetivo_sale_del_css_y_es_el_de_la_ficha(self):
        """Escrito a mano aquí y en el CSS, el día que cambie la paleta se
        arregla uno y el otro se queda viejo."""
        sys.path.insert(0, str(RAIZ / "scripts"))
        import igualar_dibujos
        m = re.search(r"--tarjeta:\s*#([0-9a-fA-F]{6})", construir_sitio.CSS)
        self.assertIsNotNone(m)
        esperado = tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
        self.assertEqual(igualar_dibujos.crema_de_la_pagina(), esperado)


class TestElArteDelHeroe(unittest.TestCase):
    """Los dibujos suben a la primera pantalla.

    Medida la portada del móvil, lo que se veía antes de hacer scroll eran
    cinco líneas de letra sobre crema y ni una imagen: los doce dibujos
    —lo único que este sitio tiene y nadie más, y que ya está pagado— empezaban
    DEBAJO del pliegue, bajo un `<h2>`. O sea que el mejor activo de la página
    era invisible justo en el segundo en que el visitante decide si se queda."""

    def setUp(self):
        indice = RAIZ / "docs" / "img" / construir_sitio.INDICE_IMG
        self.dibujos = json.loads(indice.read_text(encoding="utf-8")) if indice.exists() else {}

    def test_salen_los_dibujos_y_los_ficheros_estan(self):
        if not self.dibujos:
            self.skipTest("sin dibujos generados")
        arte = construir_sitio._arte_del_heroe(self.dibujos, "..")
        imgs = re.findall(r'src="\.\./img/([^"]+)"', arte)
        self.assertEqual(len(imgs), construir_sitio.HEROE_DIBUJOS)
        for i in imgs:
            self.assertTrue((RAIZ / "docs" / "img" / i).exists(), f"falta docs/img/{i}")

    def test_es_decoracion_y_no_interfaz(self):
        """Lo que se puede pulsar y oír es la vitrina de abajo, que además
        enseña la palabra y su traducción. Esta tira solo pone color: si un
        lector de pantalla la leyera, diría doce veces lo mismo."""
        if not self.dibujos:
            self.skipTest("sin dibujos generados")
        arte = construir_sitio._arte_del_heroe(self.dibujos, ".")
        self.assertIn('aria-hidden="true"', arte)
        self.assertNotIn("<a ", arte)
        self.assertNotIn("<button", arte)
        self.assertEqual(arte.count('alt=""'), construir_sitio.HEROE_DIBUJOS)

    def test_se_cae_sola_y_en_silencio(self):
        """Igual que la vitrina, la baraja y el audio: el sitio se construye
        con todo y sin nada. Y por debajo del mínimo no sale la tira entera,
        porque cuatro dibujos sueltos en una fila pensada para seis se leen
        como una página a medio cargar."""
        self.assertEqual(construir_sitio._arte_del_heroe({}, "."), "")
        pocos = dict(list(self.dibujos.items())[:construir_sitio.HEROE_MINIMO - 1])
        self.assertEqual(construir_sitio._arte_del_heroe(pocos, "."), "")

    def test_no_son_dibujos_nuevos(self):
        """Son los MISMOS ficheros que la vitrina de abajo, así que el
        navegador los sirve de caché y no cuestan un byte más."""
        if not self.dibujos:
            self.skipTest("sin dibujos generados")
        arte = set(re.findall(r'src="\./img/([^"]+)"',
                              construir_sitio._arte_del_heroe(self.dibujos, ".")))
        de_la_vitrina = {self.dibujos[generar_imagenes.limpiar(p)]
                         for p in construir_sitio.PORTADA_DIBUJOS
                         if generar_imagenes.limpiar(p) in self.dibujos}
        self.assertTrue(arte <= de_la_vitrina)


class TestElEnlaceDelTestDeNivel(unittest.TestCase):
    """«¿Ya sabe algo de español? Test de nivel →» eran dos titulares seguidos.

    Lo trajo el profesor: «y esto suena confuso». Tenía razón y el motivo es
    concreto: el enlace reusaba el TÍTULO de la página del test, que es un
    sintagma nominal, no una acción, y no dice para qué sirve. Ahora cada
    idioma tiene su propia etiqueta y dice lo único que importa: que el test
    te coloca en la lección por la que empezar."""

    def setUp(self):
        self.textos = construir_sitio.cargar_textos()

    def test_los_tres_idiomas_tienen_etiqueta_propia(self):
        for codigo in ("ru", "es", "en"):
            p = self.textos[codigo]["portada"]
            self.assertTrue(p.get("ya_sabe_enlace"), f"{codigo} sin ya_sabe_enlace")
            self.assertNotEqual(p["ya_sabe_enlace"], self.textos[codigo]["test"]["titulo"],
                                f"{codigo}: el enlace vuelve a ser el título de la página")

    def test_el_boton_de_restaurar_dice_que_restaura(self):
        """«Restaurar con un código» no significa nada para quien acaba de
        llegar —y ese botón está visible precisamente para él, porque el que
        limpió el navegador no tiene progreso que enseñar—. Ahora nombra lo que
        recupera; de dónde sale el código lo explica la caja al abrirse."""
        for codigo in ("ru", "es", "en"):
            pr = self.textos[codigo]["progreso"]
            self.assertNotIn("код", pr["restaurar"].lower())
            self.assertNotIn("código", pr["restaurar"].lower())
            self.assertNotIn("code", pr["restaurar"].lower())

    def test_el_espanol_trata_de_usted_en_todo_el_bloque_del_progreso(self):
        """El sitio español trata de usted (24 cadenas contra 6), pero el
        bloque del respaldo se había escrito de tú: «pégalo en tus notas»,
        «Pega aquí tu código», «guarda tu código». Mezclar las dos formas en la
        misma pantalla se nota más que una falta de ortografía."""
        # Solo las marcas que no admiten otra lectura: posesivos, pronombres y
        # formas verbales de segunda persona. `guarda`, `pega` y `empieza` se
        # quedan fuera a propósito —son también tercera persona, y «el progreso
        # SE GUARDA solo en este navegador» no trata de tú—. Con los posesivos
        # basta: cazaban cinco de las seis cadenas que había que cambiar.
        TU = re.compile(r"\b(tus?|tú|ti|te|contigo|tienes|sabes|puedes|quieres)\b", re.I)
        # Las LISTAS se recorren, no se saltan. Desde el 2026-10-29 los nueve
        # mensajes de aliento viven en una, o sea que el texto más visible del
        # bloque estaba fuera de esta guarda: un «¡Sigue así!» futuro habría
        # entrado sin que nadie lo notara.
        # Y el bloque del quiz desde el 2026-10-29, que es texto que el
        # alumno lee en las 244 lecciones: si se quedara fuera, la mezcla de
        # tú y usted volvería por la puerta más visible del sitio.
        for bloque in ("progreso", "quiz"):
            for clave, valor in self.textos["es"][bloque].items():
                trozos = valor if isinstance(valor, list) else [valor]
                for texto in trozos:
                    if isinstance(texto, str):
                        self.assertIsNone(TU.search(texto),
                                          f"{bloque}.{clave} trata de tú: {texto!r}")


class TestLaRevisionDelCurso(unittest.TestCase):
    """Los barridos que la revisión del 2026-10-28 dejó automatizados.

    Todos existen porque su defecto es invisible: una letra del otro alfabeto
    dentro de una palabra no se ve a ojo, una entrada repetida dentro de una
    tabla no la ve `revisar_lexico.py` —compara entre lecciones— y una forma
    verbal usada antes de su lección no la mira ningún validador, porque
    `validar.py` comprueba la FORMA de la lección y no su gramática."""

    @classmethod
    def setUpClass(cls):
        cls.cal = plan.cargar()
        cls.dias = [d for d in plan.dias(cls.cal) if d.ruta.exists()]

    CIRILICO = re.compile(r"[\u0400-\u04FF]")
    LATINO = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
    TONICA = set("áéíóúÁÉÍÓÚ")

    def test_ningun_patron_del_revisor_lleva_la_barra_doblada(self):
        """`r"\\\\b(...)"` busca una contrabarra literal y **no encuentra nada
        nunca**. El proyecto hermano tiene esto escrito como el defecto de
        `GRAMOS`, que dejó una comparación sin correr durante semanas, y pasó
        aquí el 2026-10-28 al añadir el pluscuamperfecto: la cola del parche
        era una cadena *raw*, así que escribió `\\\\b` y el patrón del futuro
        dejó de encontrar sus dieciséis formas. **Nada se puso en rojo**: el
        informe salió con menos hallazgos, que es lo que uno espera después de
        arreglar cosas.

        La prueba es tonta a propósito: ningún patrón lleva dos contrabarras
        seguidas, y todos compilan."""
        barra = chr(92)
        for nombre, patron in revisar_progresion.FORMAS.items():
            self.assertNotIn(barra * 2, patron, f"el patrón de {nombre} lleva la barra doblada")
            re.compile(patron)
        for patron in revisar_progresion.DECLARA + (revisar_progresion.UNIDAD,):
            self.assertNotIn(barra * 2, patron.pattern, patron.pattern)

    def test_ninguna_unidad_mezcla_fonetica_y_audicion(self):
        """`metodologia.md` §3: dentro de una unidad las catorce sesiones llevan
        el mismo título en el apartado 2 —Фонетика si la ficha de la unidad trae
        `fonetica`, Аудирование si no—. El documento decía que «el validador
        acepta ambos, así que esto no se pone en rojo solo», y por eso la unidad
        5 estuvo 5-5 desde que se escribió. Ahora sí se pone en rojo.

        Y la condición es doble: no mezclar, y además coincidir con lo que la
        unidad declara. Sin la segunda mitad, una unidad entera titulada
        Аудирование con sus sonidos declarados pasaría por buena."""
        titulos = {"Фонетика", "Аудирование"}
        por_unidad = {}
        for u in self.cal["unidades"]:
            por_unidad[u["numero"]] = Counter()
        for d in self.dias:
            if d.unidad is None:
                continue
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            m = re.search(r"^## 2\.\s*(\S+)", cuerpo, re.M)
            if m and m.group(1) in titulos:
                por_unidad[d.unidad][m.group(1)] += 1
        declara = {u["numero"]: bool(u.get("fonetica")) for u in self.cal["unidades"]}
        for unidad, cuenta in sorted(por_unidad.items()):
            if not cuenta:
                continue
            self.assertEqual(
                1, len(cuenta), f"la unidad {unidad} mezcla los dos títulos: {dict(cuenta)}"
            )
            esperado = "Фонетика" if declara[unidad] else "Аудирование"
            self.assertIn(
                esperado, cuenta,
                f"la unidad {unidad} declara fonetica={declara[unidad]} y titula {dict(cuenta)}",
            )

    def test_ninguna_palabra_se_ensena_dos_veces_como_nueva(self):
        """Cero entradas en el `Словарь дня` de dos lecciones de semana.

        El informe de léxico decía 135 repetidas y la lista de pendientes
        hablaba de «96 que cruzan un domingo con una lección». Separadas por el
        tipo de tabla, de las 135 solo **12** se enseñaban dos veces como
        nuevas; las otras 123 son el artefacto de que haya DOS tablas:
        `Словарь дня` enseña diez palabras y el `3. Слова` de los domingos
        glosa las que usa su texto, nuevas o no. Una palabra glosada el domingo
        y enseñada el lunes es exposición previa, no un defecto.

        Las 12 se quitaron el 2026-10-28 dejando la PRIMERA enseñanza: la
        segunda fila sobraba porque el alumno ya tenía esa tarjeta, así que no
        hubo que inventar ninguna palabra nueva."""
        dos_veces = []
        for clave, apariciones in revisar_lexico.lexico().items():
            if len(apariciones) < 2:
                continue
            if any(d.tipo == "cultura" for d, _ in apariciones):
                continue
            sitios = ", ".join(f"S{d.semana:02d}D{d.dia}" for d, _ in apariciones)
            dos_veces.append(f"{apariciones[0][1]} ({sitios})")
        self.assertEqual([], dos_veces, "entradas enseñadas dos veces como nuevas")

    def test_ninguna_palabra_mezcla_los_dos_alfabetos(self):
        """`Recetа` con а cirílica al final, `proходной`, `nед.`, `нóмин`:
        cuatro veces en esta serie de sesiones, y a ojo no se ve ninguna. Rompe
        cualquier búsqueda y el lector no lo nota.

        La prueba no tiene excepciones, y poder escribirla así costó un
        arreglo: el curso marcaba la sílaba tónica rusa de DOS maneras —una
        vocal latina con tilde dentro de la palabra (`мóта`, 15 lecciones) y el
        acento combinante U+0301 (`мо́та`, 11)—, y la primera produce justo la
        firma del defecto. El 2026-10-28 se unificaron a U+0301, que es lo que
        usa cualquier diccionario ruso, así que ahora una palabra con letras de
        los dos alfabetos es siempre un error."""
        malas = []
        for d in self.dias:
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            for token in re.findall(r"[^\s|·,.;:()\[\]«»\"'*>#—–-]+", cuerpo):
                if self.CIRILICO.search(token) and self.LATINO.search(token):
                    malas.append(f"{d.etiqueta}: {token!r}")
        self.assertEqual([], malas, "palabras con los dos alfabetos")

    def test_la_tonica_rusa_se_marca_de_una_sola_manera(self):
        """Y la otra mitad del mismo arreglo: ninguna lección vuelve a marcar
        la tónica con una vocal latina. Sin esto, la prueba de arriba tendría
        que llevar la excepción de siempre —«vale si TODAS las latinas son
        vocales con tilde»— que es exactamente la que se tragaba los cuatro
        defectos de verdad."""
        latina = re.compile(r"[\u0400-\u04FF][áéíóúÁÉÍÓÚ]|[áéíóúÁÉÍÓÚ][\u0400-\u04FF]")
        malas = []
        for d in self.dias:
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            m = latina.search(cuerpo)
            if m:
                malas.append(f"{d.etiqueta}: {cuerpo[max(0, m.start() - 12):m.end() + 12]!r}")
        self.assertEqual([], malas, "tónica rusa marcada con una vocal latina")

    def test_ningun_patron_del_revisor_lleva_la_barra_doblada(self):
        """`r"\\\\b(...)"` busca una contrabarra literal y **no encuentra nada
        nunca**. El proyecto hermano tiene esto escrito como el defecto de
        `GRAMOS`, que dejó una comparación sin correr durante semanas, y pasó
        aquí el 2026-10-28 al añadir el pluscuamperfecto: la cola del parche
        era una cadena *raw*, así que escribió `\\\\b` y el patrón del futuro
        dejó de encontrar sus dieciséis formas. **Nada se puso en rojo**: el
        informe salió con menos hallazgos, que es lo que uno espera después de
        arreglar cosas.

        La prueba es tonta a propósito: ningún patrón lleva dos contrabarras
        seguidas, y todos compilan."""
        barra = chr(92)
        for nombre, patron in revisar_progresion.FORMAS.items():
            self.assertNotIn(barra * 2, patron, f"el patrón de {nombre} lleva la barra doblada")
            re.compile(patron)
        for patron in revisar_progresion.DECLARA + (revisar_progresion.UNIDAD,):
            self.assertNotIn(barra * 2, patron.pattern, patron.pattern)

    def test_ninguna_unidad_mezcla_fonetica_y_audicion(self):
        """`metodologia.md` §3: dentro de una unidad las catorce sesiones llevan
        el mismo título en el apartado 2 —Фонетика si la ficha de la unidad trae
        `fonetica`, Аудирование si no—. El documento decía que «el validador
        acepta ambos, así que esto no se pone en rojo solo», y por eso la unidad
        5 estuvo 5-5 desde que se escribió. Ahora sí se pone en rojo.

        Y la condición es doble: no mezclar, y además coincidir con lo que la
        unidad declara. Sin la segunda mitad, una unidad entera titulada
        Аудирование con sus sonidos declarados pasaría por buena."""
        titulos = {"Фонетика", "Аудирование"}
        por_unidad = {}
        for u in self.cal["unidades"]:
            por_unidad[u["numero"]] = Counter()
        for d in self.dias:
            if d.unidad is None:
                continue
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            m = re.search(r"^## 2\.\s*(\S+)", cuerpo, re.M)
            if m and m.group(1) in titulos:
                por_unidad[d.unidad][m.group(1)] += 1
        declara = {u["numero"]: bool(u.get("fonetica")) for u in self.cal["unidades"]}
        for unidad, cuenta in sorted(por_unidad.items()):
            if not cuenta:
                continue
            self.assertEqual(
                1, len(cuenta), f"la unidad {unidad} mezcla los dos títulos: {dict(cuenta)}"
            )
            esperado = "Фонетика" if declara[unidad] else "Аудирование"
            self.assertIn(
                esperado, cuenta,
                f"la unidad {unidad} declara fonetica={declara[unidad]} y titula {dict(cuenta)}",
            )

    def test_ninguna_palabra_se_ensena_dos_veces_como_nueva(self):
        """Cero entradas en el `Словарь дня` de dos lecciones de semana.

        El informe de léxico decía 135 repetidas y la lista de pendientes
        hablaba de «96 que cruzan un domingo con una lección». Separadas por el
        tipo de tabla, de las 135 solo **12** se enseñaban dos veces como
        nuevas; las otras 123 son el artefacto de que haya DOS tablas:
        `Словарь дня` enseña diez palabras y el `3. Слова` de los domingos
        glosa las que usa su texto, nuevas o no. Una palabra glosada el domingo
        y enseñada el lunes es exposición previa, no un defecto.

        Las 12 se quitaron el 2026-10-28 dejando la PRIMERA enseñanza: la
        segunda fila sobraba porque el alumno ya tenía esa tarjeta, así que no
        hubo que inventar ninguna palabra nueva."""
        dos_veces = []
        for clave, apariciones in revisar_lexico.lexico().items():
            if len(apariciones) < 2:
                continue
            if any(d.tipo == "cultura" for d, _ in apariciones):
                continue
            sitios = ", ".join(f"S{d.semana:02d}D{d.dia}" for d, _ in apariciones)
            dos_veces.append(f"{apariciones[0][1]} ({sitios})")
        self.assertEqual([], dos_veces, "entradas enseñadas dos veces como nuevas")

    def test_ninguna_palabra_mezcla_los_dos_alfabetos(self):
        """`Recetа` con а cirílica al final, `proходной`, `nед.`: cuatro veces
        en esta serie de sesiones, y a ojo no se ve ninguna. Rompe cualquier
        búsqueda y el lector no lo nota.

        La excepción NO es «alguna letra latina»: es que TODAS las latinas del
        token sean vocales con tilde, que es como el curso marca la sílaba
        tónica rusa (`мóта`) y la española en una transcripción cirílica
        (`грá-сьяс`). Con esa condición el barrido da 33 aciertos y 0 falsos
        positivos; con «alguna letra latina» se tragaría justo los cuatro
        defectos."""
        malas = []
        for d in self.dias:
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            for token in re.findall(r"[^\s|·,.;:()\[\]«»\"'*>#—–-]+", cuerpo):
                if not (self.CIRILICO.search(token) and self.LATINO.search(token)):
                    continue
                latinas = [c for c in token if self.LATINO.match(c)]
                if not all(c in self.TONICA for c in latinas):
                    malas.append(f"{d.etiqueta}: {token!r}")
        self.assertEqual([], malas, "palabras con los dos alfabetos")

    def test_ninguna_tabla_repite_una_entrada_dentro_de_si_misma(self):
        """`revisar_lexico.py` compara ENTRE lecciones, así que una entrada
        puesta dos veces en la MISMA tabla no la ve nadie —está escrito en
        CLAUDE.md desde la unidad 16, donde pasó dos veces—.

        La llave es más estricta que la de `revisar_lexico.normalizar`, y tiene
        que serlo: ahí se quita el artículo porque `el libro` y `libro` son la
        misma entrada en dos lecciones distintas, pero dentro de una tabla
        `la suerte` («удача») y `¡Suerte!` («Удачи!») son dos entradas a
        propósito. Conservando artículo y puntuación: 0 repetidas, sin ninguna
        excepción que mantener."""
        import unicodedata

        def llave(entrada: str) -> str:
            texto = entrada.replace("**", "").replace("<u>", "").replace("</u>", "")
            texto = re.sub(r"\s+", " ", texto).strip().lower()
            return "".join(
                c for c in unicodedata.normalize("NFD", texto)
                if unicodedata.category(c) != "Mn"
            )

        malas = []
        for d in self.dias:
            _, filas = exportar_anki.filas_de(d.ruta)
            cuenta = Counter(llave(f[0]) for f in filas if f and f[0].strip())
            malas += [f"{d.etiqueta}: {e!r} ×{n}" for e, n in cuenta.items() if n > 1]
        self.assertEqual([], malas, "entradas repetidas dentro de una misma tabla")

    def test_las_semanas_de_cada_tiempo_salen_del_calendario(self):
        """Escritas a mano en el guion se quedarían viejas el día que el
        profesor mueva una unidad, y el informe acusaría a lecciones
        correctas. El condicional cuenta dos veces a propósito: la unidad 15
        enseña cinco fórmulas de cortesía como vocabulario y la 20 el
        paradigma."""
        semanas = revisar_progresion.semanas(self.cal)
        self.assertEqual(
            {"perfecto": 18, "indefinido": 23, "imperfecto": 25, "cortesía": 29,
             "futuro": 33, "condicional": 39,
             # El pluscuamperfecto no lo ensena ninguna leccion: es B1.
             "pluscuamperfecto": revisar_progresion.NUNCA},
            semanas,
        )
        for tiempo, semana in semanas.items():
            if semana == revisar_progresion.NUNCA:
                continue
            dias = [d for d in self.dias if d.semana == semana]
            self.assertTrue(dias, f"{tiempo}: la semana {semana} no está escrita")

    def test_ninguna_forma_se_usa_antes_de_su_leccion(self):
        """Cero apariciones sin declarar, en las 365.

        El 2026-10-28 empezaron siendo 90: 72 de los seis tiempos del
        calendario y 18 de pluscuamperfecto, que **no lo ensena ninguna
        leccion** —es B1— y que por tanto nadie habia mirado nunca. Se cerraron
        de tres maneras, y las tres son la convencion del curso:

        - **ensenando la palabra**: una forma con entrada de vocabulario queda
          ensenada desde ese dia (`quería`, `podría`, `me encantaría`);
        - **declarandola**: el texto dice de que tiempo es y en que unidad
          llega, o que no esta en el curso. Los 18 domingos de cultura llevan
          ese aviso desde hoy;
        - **reescribiendola** con lo que el alumno ya sabe, cuando la forma
          estaba en material que produce o copia: `Mañana vas a estar mejor`
          por `estarás`, `va a afectar` por `afectará`, `se perdió` por `se
          había perdido`.

        Por eso esto es una igualdad y no un tope: en cuanto vuelva a haber
        una, hay que elegir una de las tres."""
        sin = [
            f"{d.etiqueta} {tiempo} [{forma}] {linea[:70]}"
            for d, tiempo, forma, estado, linea in revisar_progresion.hallazgos(self.cal)
            if estado == revisar_progresion.SIN_DECLARAR
        ]
        self.assertEqual([], sin, "formas usadas antes de la lección que las enseña")

    def test_el_subjuntivo_no_esta_en_lo_que_el_alumno_produce(self):
        """A2 no cubre el subjuntivo y el curso lo dice. Lo que se permite son
        los chunks declarados (`¡Que aproveche!`, `no me extraña que estés`,
        `le agradecería que`, la columna «en B1» del día 48-7) y el español en
        que están escritas las notas al profesor.

        Lo que no se permite es un subjuntivo de verdad en un ejercicio, en un
        diálogo modelo o en el ejemplo de una entrada de vocabulario, que es de
        donde el alumno copia.

        Los disparadores son `cuando`, `aunque`, `para que`, `antes de que`,
        `hasta que`, `sin que` y `como si`, y NO el `que` a secas, a propósito:
        con él entran los chunks declarados —`no me extraña que estés` sale
        ocho veces en S40D5— y el barrido pasa de seis candidatos a treinta y
        ocho, casi todos legítimos. Un informe que nadie lee no para nada.
        Con esta lista el tope es 6 y con los archivos de antes del 2026-10-28
        era 8."""
        DISPARADOR = re.compile(
            r"\b(cuando|aunque|para que|antes de que|hasta que|sin que|como si)\s+"
            r"(?:no\s+)?(sea|esté|estén|haya|tenga|vaya|pueda|puedas|quiera|sepa|haga|"
            r"diga|venga|ponga|salga|llegue|lleguen|guste|hubiera|tuviera|estuviera|"
            r"pudiera|fuese|estés|blandas?)\b",
            re.I,
        )
        # Una lección que declara la forma como fórmula la puede usar: es la
        # convención de S33D5 («*Cuando sea mayor* es una fórmula, no
        # gramática») y de la unidad 22 con los seis deseos. La declaración
        # está a veces en ruso y con otras palabras —S32D5 enseña `cuando` +
        # subjuntivo diciendo «на A2 его берут как готовую формулу»— así que el
        # patrón tiene que mirar los dos idiomas: buscando solo el español, el
        # barrido acusaba al día que de verdad enseña el conector.
        DECLARA = re.compile(
            r"es una fórmula|fórmula hecha|bloques útiles|chunk|готов\w* формул"
        )
        malas = []
        for d in self.dias:
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            # Buscar y cortar el renglón sobre la MISMA cadena: con el texto
            # sin asteriscos las posiciones no son las del original y el
            # informe citaría el renglón de al lado.
            plano = cuerpo.replace("*", "")
            if DECLARA.search(plano):
                continue
            for m in DISPARADOR.finditer(plano):
                linea = plano[plano.rfind("\n", 0, m.start()) + 1 :].split("\n")[0]
                if "✗" in linea or "пока" in linea or "позже" in linea:
                    continue
                malas.append(f"{d.etiqueta}: {m.group(0)!r} — {linea.strip()[:70]}")
        # Las que quedan son español de las notas al profesor y metalenguaje
        # («la tilde no se cae aunque esté en medio de la frase»), que el
        # alumno no copia. El tope impide que vuelvan a entrar en ejercicios.
        self.assertLessEqual(len(malas), 6, "\n".join(malas))


class TestLasTarjetasDelDia(unittest.TestCase):
    """Las tarjetas que la propia lección pide, enseñadas en la página.

    El profesor lo preguntó mirando la lección 1-2 en el móvil: el apartado
    de calentamiento dice «Карточки: 8 слов» y no había ninguna tarjeta a la
    vista. Lo que faltaba no era contenido —son palabras de los días
    anteriores, ya escritas, traducidas y locutadas—: era enseñarlas.
    """

    VOCAB = {1: [("hola", "привет"), ("adiós", "пока"), ("bien", "хорошо"),
                 ("muy", "очень"), ("gracias", "спасибо")],
             2: [("el libro", "книга"), ("la mesa", "стол")]}

    def test_lee_cuantas_pide_la_leccion(self):
        self.assertEqual(8, tarjetas.cuantas_pide("## 1. Разминка\n\nКарточки: 8 слов."))
        self.assertIsNone(tarjetas.cuantas_pide("Сегодня первый день, карточек ещё нет."))

    def test_las_palabras_son_de_las_lecciones_ANTERIORES(self):
        """Nunca de la suya: el calentamiento repasa lo de ayer, y enseñar hoy
        las palabras que la lección va a dar dentro de veinte minutos sería
        regalar el vocabulario del día."""
        f = tarjetas.del_dia(3, 4, self.VOCAB)
        # En el orden del CURSO —la más vieja primero— y no en el del paseo
        # hacia atrás: el alumno las vio así y las recuerda así.
        self.assertEqual(["muy", "gracias", "el libro", "la mesa"], [x["es"] for x in f])

    def test_se_tira_hacia_atras_hasta_juntar_las_que_pide(self):
        f = tarjetas.del_dia(3, 7, self.VOCAB)
        self.assertEqual(7, len(f))
        self.assertEqual("hola", f[0]["es"])   # las 7 últimas, seguidas

    def test_sin_material_suficiente_no_hay_tarjetas(self):
        """Falla de forma segura, como `pruebas.py` y `huecos.py`: media baraja
        no es un repaso, y es mejor dejar la lección como estaba."""
        self.assertEqual([], tarjetas.del_dia(2, 8, {1: [("hola", "привет")]}))

    def test_las_365_lecciones_que_las_piden_las_tienen(self):
        """285 piden tarjetas y 285 pueden armarlas. Si un día este número baja
        sin que nadie haya tocado el calentamiento de una lección, es que el
        lector del vocabulario dejó de ver una tabla."""
        vocabulario = tarjetas.vocabulario_del_curso(DIAS)
        piden = con = 0
        for d in DIAS:
            if not d.ruta.exists():
                continue
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            if tarjetas.cuantas_pide(cuerpo) is None:
                continue
            piden += 1
            if tarjetas.de_la_leccion(d, vocabulario):
                con += 1
        self.assertEqual(285, piden)
        self.assertEqual(piden, con, "alguna lección pide tarjetas y no puede darlas")

    def test_en_el_sitio_salen_y_nacen_ocultas(self):
        con = [p for p in (RAIZ / "docs").rglob("semana-*/dia-*.html")
               if '<div class="tarjetas-bloque"' in p.read_text(encoding="utf-8")]
        self.assertEqual(285, len(con))
        uno = (RAIZ / "docs" / "semana-01" / "dia-2.html").read_text(encoding="utf-8")
        # Nace oculto y lo enciende el navegador, como el resto del sitio: sin
        # JavaScript una tarjeta no se puede dar la vuelta.
        self.assertIn('id="tarjetas" hidden', uno)
        self.assertIn("CURSO_TARJETAS", uno)

    def test_el_primer_dia_no_lleva_ninguna(self):
        """La lección 1 dice «карточек ещё нет» y es verdad: no hay ningún día
        anterior. Un bloque de tarjetas ahí contradiría su propio texto."""
        uno = (RAIZ / "docs" / "semana-01" / "dia-1.html").read_text(encoding="utf-8")
        self.assertNotIn('<div class="tarjetas-bloque"', uno)

    def test_la_cuenta_es_la_que_pide_cada_leccion(self):
        vocabulario = tarjetas.vocabulario_del_curso(DIAS)
        for d in DIAS[:120]:
            if not d.ruta.exists():
                continue
            cuerpo = validar.frontmatter(d.ruta.read_text(encoding="utf-8"))[1]
            piden = tarjetas.cuantas_pide(cuerpo)
            fichas = tarjetas.de_la_leccion(d, vocabulario)
            if piden is None or not fichas:
                continue
            self.assertEqual(min(piden, tarjetas.TOPE), len(fichas),
                             f"día {d.numero} pide {piden} y salen {len(fichas)}")

    def test_los_mp3_que_nombra_existen(self):
        audio = json.loads((RAIZ / "docs" / "audio" / generar_audio.INDICE)
                           .read_text(encoding="utf-8"))
        vocabulario = tarjetas.vocabulario_del_curso(DIAS)
        vistos = 0
        for d in DIAS[:60]:
            if not d.ruta.exists():
                continue
            for f in tarjetas.de_la_leccion(d, vocabulario, audio):
                if f["mp3"]:
                    vistos += 1
                    self.assertTrue((RAIZ / "docs" / "audio" / f"{f['mp3']}.mp3").exists(),
                                    f"{f['es']} nombra un audio que no está")
        self.assertGreater(vistos, 100)

    def test_los_tres_idiomas_tienen_sus_textos(self):
        textos = construir_sitio.cargar_textos()
        for idioma in ("ru", "es", "en"):
            for clave in ("titulo", "entrada", "girar", "siguiente", "anterior", "de", "otra"):
                self.assertTrue(textos[idioma]["tarjetas"].get(clave),
                                f"{idioma}: falta tarjetas.{clave}")


class TestLaFraseParaGrabar(unittest.TestCase):
    """El bloque de grabarse NOMBRA la frase que hay que decir.

    Lo pidió el profesor mirando la lección 1-2: «no sale la frase que va a
    grabar». Decía «escuche la frase (▶), dígala y compárese» sin ninguna
    frase delante, así que el ejercicio no se podía hacer."""

    def test_toda_leccion_con_bloque_de_grabar_nombra_una_frase(self):
        sin = []
        for p in (RAIZ / "docs").rglob("semana-*/dia-*.html"):
            s = p.read_text(encoding="utf-8")
            if 'id="grabar"' not in s:
                continue
            if 'class="grabar-frase"' not in s:
                sin.append(p.name)
        self.assertEqual([], sin[:5])

    def test_la_frase_viene_con_su_boton_para_oirla(self):
        """Grabarse sin poder oír el modelo no sirve de nada: lo que se compara
        es la propia voz contra la del locutor."""
        s = (RAIZ / "docs" / "semana-01" / "dia-2.html").read_text(encoding="utf-8")
        trozo = re.search(r'<p class="grabar-frase">(.*?)</p>', s, re.S).group(1)
        self.assertIn("class=\"suena\"", trozo)
        self.assertIn("<b>", trozo)

    def test_la_frase_tiene_al_menos_dos_palabras(self):
        """Una palabra suelta no entrena la pronunciación: lo que cuesta es la
        cadena, el enlace entre palabras y la vocal átona que el ruso reduce."""
        audio = json.loads((RAIZ / "docs" / "audio" / generar_audio.INDICE)
                           .read_text(encoding="utf-8"))
        vistas = 0
        for d in DIAS[:80]:
            if not d.ruta.exists():
                continue
            f = construir_sitio.frase_para_grabar(d, audio)
            if f:
                vistas += 1
                self.assertGreaterEqual(len(f["texto"].split()), 2, f"día {d.numero}")
        self.assertGreater(vistas, 50)


class TestElAudioQueNoSuena(unittest.TestCase):
    """Un MP3 que es silencio no puede llevar ▶.

    Lo encontró el profesor pulsando la «y» de la tabla de fonética: «esta
    letra no suena». El archivo existía y pesaba 3.501 bytes, así que pasaba
    las dos guardas de siempre —no está vacío, no es un `.parcial`— y el sitio
    le ponía su botón. Medido sobre el curso entero eran **14**, y al volver a
    pedirlas las 14 volvieron con voz —la «h» y la «y» incluidas—, o sea que
    eran fallos sueltos de la API y no letras sin nada que decir. Por eso esto
    no es una lista de excepciones del idioma: es una red, y lo normal es que
    esté VACÍA."""

    def test_mudo_distingue_el_silencio_de_una_frase(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("sin ffmpeg")
        carpeta = pathlib.Path(tempfile.mkdtemp())
        silencio, tono = carpeta / "s.mp3", carpeta / "t.mp3"
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "anullsrc=r=24000:cl=mono", "-t", "1", str(silencio)], check=True)
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "sine=frequency=440:r=24000:d=1", str(tono)], check=True)
        self.assertTrue(generar_audio.mudo(silencio))
        self.assertFalse(generar_audio.mudo(tono))
        shutil.rmtree(carpeta, ignore_errors=True)

    def test_sin_ffmpeg_no_se_inventa_un_silencio(self):
        """Quitarle el ▶ a una frase que sí suena sería peor que dejar uno
        mudo, así que la duda se resuelve a favor del audio."""
        self.assertFalse(generar_audio.mudo(RAIZ / "no" / "existe.mp3"))

    def test_ningun_mudo_esta_en_el_indice(self):
        """Mira la RELACIÓN y no el número.

        La primera versión exigía que la lista tuviera al menos uno, y se puso
        en rojo el día que se arreglaron los catorce: fijaba el CONTENIDO de
        un fichero de datos, que es el defecto que esta suite ya se corrigió
        dos veces en las claves de los tests. Hoy lo sano es cero."""
        carpeta = RAIZ / "docs" / "audio"
        mudos = generar_audio.leer_mudos(carpeta)
        indice = json.loads((carpeta / generar_audio.INDICE).read_text(encoding="utf-8"))
        self.assertEqual(set(), mudos & set(indice))

    def test_un_mudo_se_queda_fuera_del_indice(self):
        """Y lo de arriba no puede quedarse vacío de sentido: con la lista a
        cero esa comprobación pasa sola, así que aquí se aparta uno a mano."""
        carpeta = pathlib.Path(tempfile.mkdtemp())
        for f in ("suena", "no suena"):
            (carpeta / generar_audio.nombre_de(f)).write_bytes(b"xx")
        self.assertEqual(2, generar_audio.escribir_indice(["suena", "no suena"], carpeta))
        generar_audio.anotar_mudos(carpeta, ["no suena"])
        self.assertEqual(1, generar_audio.escribir_indice(["suena", "no suena"], carpeta))
        indice = json.loads((carpeta / generar_audio.INDICE).read_text(encoding="utf-8"))
        self.assertIn("suena", indice)
        self.assertNotIn("no suena", indice)
        shutil.rmtree(carpeta, ignore_errors=True)

    def test_ninguna_pagina_pone_un_boton_a_un_audio_mudo(self):
        """La comprobación que de verdad importa: el índice puede estar bien y
        la página llevar el botón igual."""
        carpeta = RAIZ / "docs" / "audio"
        prohibidos = {generar_audio.nombre_de(f).removesuffix(".mp3")
                      for f in generar_audio.leer_mudos(carpeta)}
        for p in (RAIZ / "docs").rglob("*.html"):
            for h in re.findall(r'data-audio="[^"]*?/audio/([0-9a-f]+)\.mp3"',
                                p.read_text(encoding="utf-8")):
                self.assertNotIn(h, prohibidos, f"{p.name} ofrece un ▶ que no suena")

    def test_lo_apartado_no_se_vuelve_a_pagar(self):
        """`faltan()` lo salta: si no, cada corrida volvería a pedir —y a
        pagar— las mismas catorce frases para que volvieran mudas otra vez."""
        carpeta = pathlib.Path(tempfile.mkdtemp())
        generar_audio.anotar_mudos(carpeta, ["la h muda"])
        self.assertEqual([], generar_audio.faltan(["la h muda"], carpeta))
        self.assertEqual(["otra"], generar_audio.faltan(["la h muda", "otra"], carpeta))
        shutil.rmtree(carpeta, ignore_errors=True)


class TestLaRecodificacionDelAudio(unittest.TestCase):
    """Los MP3 se publican a 64 kbps, y eso tiene que pasar ANTES del commit.

    git guarda el historial para siempre, así que subir los de 128 y
    encogerlos después deja el repositorio cargando con los dos juegos. El
    paso existía desde el 2026-10-28 y vivía en la memoria de quien corriera
    el guion: se olvidó una vez, con catorce audios ya generados."""

    def _mp3(self, carpeta, nombre, bits):
        ruta = carpeta / nombre
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "sine=frequency=440:r=24000:d=2", "-b:a", str(bits),
                        "-ac", "1", str(ruta)], check=True)
        return ruta

    def test_baja_los_de_128_y_no_toca_los_de_64(self):
        """Idempotente: una corrida cortada a mitad se reanuda sin
        recodificar dos veces y perder calidad."""
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("sin ffmpeg")
        carpeta = pathlib.Path(tempfile.mkdtemp())
        gordo = self._mp3(carpeta, "gordo.mp3", 128_000)
        fino = self._mp3(carpeta, "fino.mp3", generar_audio.BITS)
        antes = fino.read_bytes()

        self.assertTrue(generar_audio.recodificar(gordo))
        self.assertLessEqual(generar_audio.bits_de(gordo), generar_audio.BITS_TOPE)
        self.assertFalse(generar_audio.recodificar(gordo), "lo recodificó dos veces")

        self.assertFalse(generar_audio.recodificar(fino))
        self.assertEqual(antes, fino.read_bytes(), "tocó uno que ya estaba bien")
        shutil.rmtree(carpeta, ignore_errors=True)

    def test_el_umbral_no_es_una_igualdad(self):
        """Un archivo ya recodificado mide unos 64 500 bps y no 64 000
        exactos: con `== BITS` se recodificaría en cada corrida."""
        self.assertGreater(generar_audio.BITS_TOPE, generar_audio.BITS)

    def test_un_fallo_deja_el_original_intacto(self):
        """Escribe aparte y renombra encima, como el `.parcial` del generador:
        un ffmpeg cortado no puede dejar un MP3 truncado que el sitio sirva
        como bueno."""
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("sin ffmpeg")
        carpeta = pathlib.Path(tempfile.mkdtemp())
        roto = carpeta / "roto.mp3"
        roto.write_bytes(b"esto no es un mp3")
        self.assertFalse(generar_audio.recodificar(roto))
        self.assertEqual(b"esto no es un mp3", roto.read_bytes())
        self.assertEqual([], list(carpeta.glob("*.parcial")))
        shutil.rmtree(carpeta, ignore_errors=True)

    def test_el_temporal_lleva_el_formato_escrito(self):
        """El `-f mp3` NO es de adorno: el temporal se llama `.parcial` y de
        esa extensión ffmpeg no deduce el formato. Sin él falla con «Unable to
        choose an output format», que es lo que dejó una tanda entera sin
        recodificar."""
        fuente = (pathlib.Path("scripts/generar_audio.py")).read_text(encoding="utf-8")
        cuerpo = fuente.split("def recodificar(")[1].split("\ndef ")[0]
        self.assertIn('"-f", "mp3"', cuerpo)
        self.assertIn('.parcial', cuerpo)

    def test_la_tanda_nueva_se_recodifica_sola(self):
        """Mira por dónde CORRE y no que la función exista: entre `generar` y
        el índice tiene que pasar por `recodificar`, porque lo que se indexa
        es lo que se publica."""
        fuente = (pathlib.Path("scripts/generar_audio.py")).read_text(encoding="utf-8")
        tras_generar = fuente.split("hechas = generar(")[1]
        recod = tras_generar.find("recodificar(")
        indice = tras_generar.find("escribir_indice(")
        self.assertNotEqual(-1, recod, "la tanda nueva no se recodifica")
        self.assertLess(recod, indice, "se indexa antes de recodificar")


class TestElBotonDeOir(unittest.TestCase):
    """El ▶ se pulsa con el dedo, y medía 17x13 px.

    Lo pidió el profesor: «los botones de play pueden ser un poquito más
    grandes para poder apretar». Lo que crece es la ZONA y no el dibujo:
    agrandar el triángulo dentro de una tabla de vocabulario lo convertiría en
    el protagonista de la celda, cuando lo que enseña es la palabra de al
    lado."""

    CSS = construir_sitio.CSS

    def _px(self, regla, propiedad):
        m = re.search(rf"\.suena::after\{{[^}}]*{propiedad}:(-?[\d.]+)px", self.CSS)
        self.assertIsNotNone(m, f"falta {propiedad} en .suena::after")
        return float(m.group(1))

    def test_la_zona_crece_con_un_pseudoelemento_colocado(self):
        """Colocado y no con `padding`: un `<button>` es `inline-block`, así
        que el relleno vertical SÍ movería la maqueta —los 13.575 ▶ del curso
        van dentro de frases y de celdas—. Un `::after` absoluto no ocupa
        sitio."""
        m = re.search(r"\.suena::after\{([^}]*)\}", self.CSS)
        self.assertIsNotNone(m, "el ▶ ya no agranda su zona")
        self.assertIn("position:absolute", m.group(1))
        self.assertIn("position:relative", re.search(r"\n\.suena\{([^}]*)\}", self.CSS).group(1))

    def test_dos_zonas_de_la_misma_columna_no_se_tocan(self):
        """Medido en el navegador: dos ▶ de una tabla de vocabulario están a
        **39,6 px**. Si la zona creciera más que eso, al pulsar una fila se
        dispararía la de al lado, que es peor que un botón pequeño."""
        alto = 20 + abs(self._px("after", "top")) + abs(self._px("after", "bottom"))
        self.assertLessEqual(alto, 39, f"la zona mide {alto} px y las filas van a 39,6")

    def test_la_zona_llega_a_lo_que_se_puede_apretar(self):
        """Treinta y tantos píxeles. No son los 44 que pide Apple —no caben
        entre dos filas— pero duplican los 13 que había."""
        alto = 15 + abs(self._px("after", "top")) + abs(self._px("after", "bottom"))
        ancho = 21 + abs(self._px("after", "left")) + abs(self._px("after", "right"))
        self.assertGreaterEqual(alto, 30)
        self.assertGreaterEqual(ancho, 30)


class TestLaTarjetaDeLaPalabra(unittest.TestCase):
    """La tarjeta que el canal de Telegram publica cada día.

    Existe porque el canal se leía como texto: de las 2.984 palabras, 2.883
    salen como reproductor de audio y el dibujo —que solo tienen 263— iba de
    carátula de 320 px, o sea invisible. La rama que manda una foto no corría
    nunca.
    """

    def _palabra(self, **extra):
        import datetime as dt
        import types
        p = {"es": "la manzana", "ru": "яблоко",
             "ejemplo": "Me gusta la manzana verde.", "mp3": "x", "dibujo": "",
             "dia": types.SimpleNamespace(numero=42, semana=7, dia=1)}
        p.update(extra)
        del dt
        return p

    def _tarjeta(self, **extra):
        import tarjeta_palabra
        return tarjeta_palabra.componer(
            self._palabra(**extra), "https://espanoldesderuso.com", "Урок")

    def test_el_alto_es_una_cuenta_y_no_un_numero(self):
        """Solo 263 de 2.984 palabras tienen dibujo. Con un lienzo cuadrado
        fijo, el 88 % del canal saldría con medio lienzo en blanco —peor que
        el mensaje de texto que esto viene a reemplazar—."""
        import tarjeta_palabra

        corta = self._tarjeta(es="hola", ru="привет", ejemplo="")
        larga = self._tarjeta()
        self.assertEqual(corta.width, tarjeta_palabra.ANCHO)
        self.assertLess(corta.height, larga.height)
        self.assertGreaterEqual(corta.height, tarjeta_palabra.ALTO_MINIMO)
        self.assertLessEqual(larga.height, tarjeta_palabra.ALTO_MAXIMO)

    def test_el_peor_texto_del_canal_entra_entero(self):
        """Con los textos más largos de las 2.984, nada toca el borde.

        Se mide sobre el lienzo y no sobre la cuenta del propio renderizador:
        repetir su aritmética no probaría nada. Lo que se mira es que quede
        margen limpio abajo y a la derecha.
        """
        import tarjeta_palabra

        t = self._tarjeta(es="sustituir a alguien · desaparecer",
                          ru="заменить кого-то · исчезнуть",
                          ejemplo="No sustituirá a los humanos; "
                                  "el plástico no desaparecerá.")
        blanco = tarjeta_palabra.BLANCO
        borde = tarjeta_palabra.MARGEN // 3
        for x in range(t.width - borde, t.width):
            for y in range(0, t.height, 7):
                self.assertEqual(t.getpixel((x, y)), blanco,
                                 "algo toca el borde derecho")
        for y in range(t.height - borde, t.height):
            for x in range(0, t.width, 7):
                self.assertEqual(t.getpixel((x, y)), blanco,
                                 "algo toca el borde de abajo")

    def test_sin_fuentes_la_publicacion_sale_igual(self):
        """Falla seguro: si no se puede dibujar, `dibujar` devuelve None y
        quien llama publica como antes. Un canal mudo es mucho peor que un
        canal sin tarjeta."""
        import pathlib
        import tempfile
        import tarjeta_palabra
        import tarjeta_social

        antes = tarjeta_social._fuente

        def sin_fuentes(*a, **k):
            raise SystemExit("no hay ninguna fuente con cirílico")

        tarjeta_social._fuente = sin_fuentes
        try:
            destino = pathlib.Path(tempfile.mkdtemp()) / "t.png"
            self.assertIsNone(tarjeta_palabra.dibujar(
                self._palabra(), destino, "", "Урок"))
            self.assertFalse(destino.exists())
        finally:
            tarjeta_social._fuente = antes

    def test_la_paleta_es_la_del_sitio_y_no_una_copia(self):
        """Una copia de los colores se queda vieja el día que el CSS cambie.
        `tarjeta_social.py` ya los tiene; aquí se toman de ahí."""
        import tarjeta_palabra
        import tarjeta_social

        self.assertIs(tarjeta_palabra.ACENTO, tarjeta_social.ACENTO)
        self.assertIs(tarjeta_palabra.TINTA, tarjeta_social.TINTA)
        self.assertIs(tarjeta_palabra.BLANCO, tarjeta_social.CREMA)

    def test_el_trabajo_diario_instala_lo_que_la_tarjeta_necesita(self):
        """Sin fuente con cirílico ni ffmpeg la tarjeta no sale, y no sale
        EN SILENCIO: la publicación cae a la de antes y nadie se entera. Es
        el defecto que este proyecto documenta una y otra vez, así que el
        trabajo diario los instala si faltan.

        El camino de la fuente se deriva de `tarjeta_social.DEJAVU` y no se
        copia: el día que el código mire otro sitio, esto se pone en rojo.
        """
        import tarjeta_social

        yml = (pathlib.Path(__file__).resolve().parent.parent
               / ".github" / "workflows" / "palabra-del-dia.yml").read_text()
        self.assertIn(tarjeta_social.DEJAVU.format(""), yml)
        self.assertIn("ffmpeg", yml)


class TestFacebookPalabra(unittest.TestCase):
    """La palabra del día en la página de Facebook del curso.

    Es el mismo contenido que el canal de Telegram publicado en otro sitio.
    Lo que se cuida aquí es que no se convierta en una copia que se separe:
    el reparto vídeo/foto y el texto salen de una sola decisión.
    """

    @classmethod
    def setUpClass(cls):
        import facebook_palabra
        import palabra_del_dia
        cls.fb = facebook_palabra
        cls.tg = palabra_del_dia
        cls.lista = palabra_del_dia.palabras()
        cls.t = construir_sitio.cargar_textos()["canal"]

    def _p(self, **extra):
        p = dict(next(x for x in self.lista if x["mp3"] and x["dibujo"]))
        p.update(extra)
        return p

    def test_el_texto_no_lleva_html(self):
        """Facebook no entiende HTML: un `<b>` saldría literal en el post.
        El de Telegram sí lo lleva, así que son dos textos y no uno con las
        etiquetas quitadas."""
        cuerpo = self.fb.texto(self._p(), self.t, "https://ejemplo.com")
        for etiqueta in ("<b>", "</b>", "<i>", "<a ", "href="):
            self.assertNotIn(etiqueta, cuerpo)
        self.assertIn("https://ejemplo.com/semana-", cuerpo,
                      "el enlace tiene que ir desnudo para que sea pulsable")

    def test_el_formato_lo_decide_la_MISMA_funcion_que_en_telegram(self):
        """Si cada red lo decidiera por su cuenta, el día que una cambie la
        otra se quedaría atrás y nadie sabría por qué. La decisión vive en
        `palabra_del_dia.toca_video`, una sola función.

        Que en producción salgan distintos —Telegram en vídeo y Facebook en
        foto— NO contradice esto y es deliberado: lo decide
        `TARJETA_SOCIAL_FOTO`, que el paso de Facebook del flujo pone porque
        Meta quiere una imagen, y el de Telegram no desde el 2026-12-15."""
        import tempfile

        p = self._p()
        for n in (2, 3, 10, 11):
            with tempfile.TemporaryDirectory() as tmp:
                camino, _, _ = self.fb._pedido(
                    p, "x", "123", n, pathlib.Path(tmp))
            espera = "videos" if self.tg.toca_video(n) else "photos"
            self.assertTrue(camino.endswith(espera),
                            "n=%d dio %s" % (n, camino))

    def test_el_video_manda_description_y_no_caption(self):
        """En `/videos` el texto del post se llama `description`. Con el
        nombre de `/photos`, Meta lo acepta y lo TIRA: el vídeo sale sin una
        palabra y nada falla."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            camino, campos, archivos = self.fb._pedido(
                self._p(), "el cuerpo", "123", 2, pathlib.Path(tmp))
        self.assertTrue(camino.endswith("/videos"), camino)
        self.assertEqual("el cuerpo", campos["description"])
        self.assertNotIn("caption", campos)
        self.assertEqual({"source"}, set(archivos))

    def test_sin_tarjeta_el_post_sale_igual_con_el_texto(self):
        """La misma red que el canal: una página muda ese día es peor que
        una sin foto."""
        import tempfile

        antes = self.tg._tarjeta
        self.tg._tarjeta = lambda *a, **k: None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                camino, campos, archivos = self.fb._pedido(
                    self._p(), "x", "123", 2, pathlib.Path(tmp))
        finally:
            self.tg._tarjeta = antes
        self.assertTrue(camino.endswith("/feed"), camino)
        self.assertEqual("x", campos["message"])
        self.assertEqual({}, archivos)

    def test_el_token_no_viaja_en_los_campos_del_pedido(self):
        """Se suma en `_enviar` y en ningún sitio más. Así nada de lo que se
        imprime —el `--ver`, un error, una prueba— puede llevarlo dentro."""
        visto = {}

        def espia(camino, campos, archivos):
            visto.update(campos=campos, archivos=archivos)
            return {"id": "1_2"}

        self.fb.publicar(self._p(), "x", "EL-TOKEN", "123", 1, enviar=espia)
        self.assertNotIn("access_token", visto["campos"])
        self.assertNotIn("EL-TOKEN", str(visto["campos"]))

    def test_el_video_va_al_host_de_video_de_meta(self):
        """Las subidas de vídeo tienen su propio host. Con el de siempre,
        Meta contesta «(#100) No permission to publish the video» —un
        mensaje de permisos para algo que no lo es— y el post no sale.
        Pasó el 2026-11-01, el día que se encendió la página."""
        vistas = []
        antes = self.fb.urllib.request.Request

        def falso(url, data=None, headers=None):
            vistas.append(url)
            raise RuntimeError("hasta aquí")

        self.fb.urllib.request.Request = falso
        try:
            for camino, host in (("9/videos", self.fb.GRAPH_VIDEO),
                                 ("9/photos", self.fb.GRAPH),
                                 ("9/feed", self.fb.GRAPH)):
                vistas.clear()
                with self.assertRaises(RuntimeError):
                    self.fb._enviar(camino, {"a": "b"}, {}, "t")
                self.assertEqual(vistas[0], "%s/%s" % (host, camino))
        finally:
            self.fb.urllib.request.Request = antes

    def test_un_video_que_meta_rechaza_sale_como_foto(self):
        """El vídeo es el adorno; la palabra del día es el post. Un día sin
        publicar no se recupera y uno sin voz sí, así que si Meta no quiere
        el mp4 sale la MISMA tarjeta como foto."""
        vistos = []

        def espia(camino, campos, archivos):
            # El tamaño se mira AQUÍ y no al volver: la carpeta de trabajo
            # es temporal y ya no existe fuera de `publicar`.
            vistos.append((camino, campos,
                           {k: v.stat().st_size for k, v in archivos.items()}))
            if camino.endswith("/videos"):
                raise self.fb.FacebookDijoQueNo("(#100) No permission")
            return {"id": "1_2"}

        p = self._p()
        n = next(i for i in range(1, 9) if self.tg.toca_video(i))
        r = self.fb.publicar(p, "cuerpo", "t", "123", n, enviar=espia)
        self.assertEqual(r, {"id": "1_2"})
        self.assertEqual([c for c, _, _ in vistos],
                         ["123/videos", "123/photos"])
        # La foto lleva el MISMO texto, no uno de reserva.
        self.assertEqual(vistos[1][1]["caption"], "cuerpo")
        self.assertGreater(vistos[1][2]["source"], 0)

    def test_un_fallo_que_no_es_del_video_no_se_tapa(self):
        """La reserva es para el mp4 y nada más: si Meta rechaza la foto, el
        post no salió y hay que enterarse.

        El camino de la foto se fuerza con `TARJETA_SOCIAL_FOTO`, que es
        exactamente lo que hace el paso de Facebook del flujo. Antes se
        buscaba un número impar, y eso dejó de existir el 2026-12-15, cuando
        Telegram pasó a llevar la voz en TODAS: no quedaba ningún número que
        diera foto y la prueba moría con `StopIteration`."""
        import unittest.mock

        def espia(camino, campos, archivos):
            raise self.fb.FacebookDijoQueNo("(#200) nope")

        with unittest.mock.patch.dict(os.environ, {"TARJETA_SOCIAL_FOTO": "1"}):
            self.assertFalse(self.tg.toca_video(2), "no se forzó el camino de la foto")
            with self.assertRaises(self.fb.FacebookDijoQueNo):
                self.fb.publicar(self._p(), "x", "t", "123", 2, enviar=espia)

    def test_preguntar_de_quien_es_el_token_nunca_tumba_nada(self):
        """Es un diagnóstico y corre cuando algo YA falló: si tampoco se
        puede preguntar, lo que importa sigue siendo el error de arriba, no
        una excepción nueva encima."""
        self.assertEqual(self.fb.de_quien_es("no-existe-este-token"), "")

    def test_un_adjunto_que_falta_corta_antes_de_hablar_con_meta(self):
        """Mandado a medias, el post sale roto y el motivo queda en la
        respuesta de Meta, que nadie lee."""
        antes = self.fb._pedido
        self.fb._pedido = lambda *a, **k: (
            "1/photos", {"caption": "x"},
            {"source": pathlib.Path("/no/existe/jamas.png")})
        try:
            with self.assertRaises(FileNotFoundError):
                self.fb.publicar(self._p(), "x", "t", "123", 1,
                                 enviar=lambda *a: {"id": "x"})
        finally:
            self.fb._pedido = antes


class TestElEstadoDeInstagram(unittest.TestCase):
    """`scripts/instagram_estado.py`: solo lee, nunca publica.

    La conexión página->Instagram se hace en Meta Business Suite y no por
    API, así que lo único que este script puede hacer es decir si YA está
    hecha. Las dos pruebas comprueban eso con un `graph` de mentira: no hay
    manera de probarlo contra Meta de verdad desde aquí.
    """

    def setUp(self):
        import instagram_estado
        self.ig = instagram_estado

    def test_sin_cuenta_conectada_devuelve_none(self):
        def falso(camino, **p):
            return {"name": "Mi página"}  # sin instagram_business_account

        self.assertIsNone(self.ig.cuenta_instagram("123", "t", graph=falso))

    def test_con_cuenta_conectada_devuelve_el_usuario(self):
        def falso(camino, **p):
            if camino == "123":
                return {"name": "Mi página",
                        "instagram_business_account": {"id": "999"}}
            if camino == "999":
                return {"username": "espanoldesderuso"}
            raise AssertionError("camino inesperado: %s" % camino)

        c = self.ig.cuenta_instagram("123", "t", graph=falso)
        self.assertEqual(c, {"id": "999", "usuario": "espanoldesderuso",
                             "pagina": "Mi página"})

    def test_no_imprime_el_token(self):
        """El token va en `access_token=` de cada llamada a `graph`, así
        que si algo lo imprimiera por error esta prueba lo vería."""
        import io
        import contextlib

        def falso(camino, **p):
            self.assertEqual(p.get("access_token"), "EL-TOKEN-SECRETO")
            return {"name": "x"}

        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            self.ig.cuenta_instagram("123", "EL-TOKEN-SECRETO", graph=falso)
        self.assertNotIn("EL-TOKEN-SECRETO", salida.getvalue())


class TestInstagramPalabra(unittest.TestCase):
    """La palabra del día en Instagram: la misma tarjeta, con la
    proporción que Instagram exige y publicada en dos pasos porque Meta
    solo admite una URL, nunca un archivo subido."""

    @classmethod
    def setUpClass(cls):
        import instagram_palabra
        import palabra_del_dia
        cls.ig = instagram_palabra
        cls.tg = palabra_del_dia
        cls.lista = palabra_del_dia.palabras()
        cls.t = construir_sitio.cargar_textos()["canal"]

    def _p(self, con_dibujo=False):
        quiere = (lambda x: x["mp3"] and x["dibujo"]) if con_dibujo \
            else (lambda x: x["mp3"] and not x.get("dibujo"))
        return dict(next(x for x in self.lista if quiere(x)))

    def test_una_tarjeta_sin_dibujo_entra_en_la_proporcion_de_instagram(self):
        """Es el caso que falla sin este arreglo: sin dibujo la tarjeta del
        canal es 480 px de alto sobre 1080, 2,25:1, por encima del 1,91:1
        que Instagram acepta."""
        p = self._p(con_dibujo=False)
        original = self.ig.tarjeta_palabra.componer(p, "", self.t["urok"])
        apta = self.ig.tarjeta_apta(p, "", self.t["urok"])
        self.assertEqual(apta.size[0], original.size[0])
        self.assertGreaterEqual(apta.size[1], original.size[1])
        self.assertLessEqual(apta.size[0] / apta.size[1], self.ig.RATIO_MAXIMA)

    def test_una_tarjeta_que_ya_entra_no_se_toca(self):
        """Con dibujo la tarjeta ya es casi cuadrada: añadirle aire sería
        agrandar un lienzo que ya cabe."""
        p = self._p(con_dibujo=True)
        original = self.ig.tarjeta_palabra.componer(p, "", self.t["urok"])
        self.assertLessEqual(original.size[0] / original.size[1],
                             self.ig.RATIO_MAXIMA)
        apta = self.ig.tarjeta_apta(p, "", self.t["urok"])
        self.assertEqual(apta.size, original.size)

    def test_publicar_crea_el_contenedor_y_lo_publica(self):
        """Los dos pasos, en orden, y el segundo con el id que devolvió el
        primero: publicar con un id de otro contenedor publicaría la
        tarjeta equivocada. `get` y `dormir` van de mentira: sin ellos
        esto dormiría de verdad y hablaría con Meta."""
        vistos = []

        def falso(camino, **p):
            vistos.append((camino, p))
            if camino.endswith("/media"):
                return {"id": "CREACION-1"}
            return {"id": "POST-1"}

        r = self.ig.publicar(
            "999", "cuerpo", "https://x/1.jpg", "t", post=falso,
            get=lambda *a, **k: {"status_code": "FINISHED"},
            dormir=lambda s: None)
        self.assertEqual(r, {"id": "POST-1"})
        self.assertEqual(vistos[0][0], "999/media")
        self.assertEqual(vistos[0][1]["image_url"], "https://x/1.jpg")
        self.assertEqual(vistos[0][1]["caption"], "cuerpo")
        self.assertEqual(vistos[1], ("999/media_publish",
                                     {"creation_id": "CREACION-1"}))

    def test_un_contenedor_sin_id_no_intenta_publicar(self):
        """Publicar con un `creation_id` vacío no tira un error de Meta
        más claro: tira uno de Meta sobre la nada. Y no debería ni
        sondear: sin id no hay nada que preguntarle a Meta, así que
        `get`/`dormir` fallan si alguien los llama."""
        llamadas = []

        def falso(camino, **p):
            llamadas.append(camino)
            return {}

        def no_debe_llamarse(*a, **k):
            raise AssertionError("sin creation_id no hay nada que sondear")

        with self.assertRaises(self.ig.InstagramDijoQueNo):
            self.ig.publicar("999", "x", "https://x/1.jpg", "t", post=falso,
                             get=no_debe_llamarse, dormir=no_debe_llamarse)
        self.assertEqual(llamadas, ["999/media"])

    def test_publicar_sondea_hasta_que_termina_de_procesar(self):
        """Instagram procesa la imagen en segundo plano: dos vueltas en
        IN_PROGRESS antes de la que por fin dice FINISHED, y lo que
        duerme entre una y otra sigue `ESPERAS_DEL_CONTENEDOR`, no un
        número fijo."""
        dormidas = []
        estados = iter(["IN_PROGRESS", "IN_PROGRESS", "FINISHED"])

        def post(camino, **p):
            if camino.endswith("/media"):
                return {"id": "CREACION-1"}
            return {"id": "POST-1"}

        def get(creation_id, **p):
            self.assertEqual(creation_id, "CREACION-1")
            self.assertEqual(p.get("fields"), "status_code")
            return {"status_code": next(estados)}

        r = self.ig.publicar("999", "x", "https://x/1.jpg", "t", post=post,
                             get=get, dormir=dormidas.append)
        self.assertEqual(r, {"id": "POST-1"})
        self.assertEqual(dormidas, list(self.ig.ESPERAS_DEL_CONTENEDOR[:3]))

    def test_un_error_al_procesar_no_llega_a_publicar(self):
        """`status_code=ERROR` es Meta diciendo que la imagen no sirve:
        seguir esperando no la va a arreglar, así que no debe intentar
        `media_publish`."""
        vistos = []

        def post(camino, **p):
            vistos.append(camino)
            return {"id": "CREACION-1"}

        with self.assertRaises(self.ig.InstagramDijoQueNo):
            self.ig.publicar(
                "999", "x", "https://x/1.jpg", "t", post=post,
                get=lambda *a, **k: {"status_code": "ERROR"},
                dormir=lambda s: None)
        self.assertEqual(vistos, ["999/media"])

    def test_si_nunca_termina_se_intenta_publicar_igual(self):
        """Agotadas las esperas sin que Meta diga FINISHED, el código
        publica de todos modos —el error de `media_publish` es más
        preciso que uno inventado aquí— y duerme las seis esperas
        enteras, ni una más ni una menos."""
        dormidas = []

        def post(camino, **p):
            if camino.endswith("/media"):
                return {"id": "CREACION-1"}
            return {"id": "POST-1"}

        r = self.ig.publicar(
            "999", "x", "https://x/1.jpg", "t", post=post,
            get=lambda *a, **k: {"status_code": "IN_PROGRESS"},
            dormir=dormidas.append)
        self.assertEqual(r, {"id": "POST-1"})
        self.assertEqual(dormidas, list(self.ig.ESPERAS_DEL_CONTENEDOR))

    def test_un_error_de_meta_no_arrastra_el_token(self):
        """`_post` nunca imprime la URL ni los parámetros: los dos llevan
        el token dentro."""
        import io
        import urllib.error

        antes = self.ig.urllib.request.urlopen
        cuerpo = io.BytesIO(json.dumps(
            {"error": {"message": "Invalid parameter"}}).encode())

        def revienta(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, 400, "Bad Request",
                                         {}, cuerpo)

        self.ig.urllib.request.urlopen = revienta
        try:
            with self.assertRaises(self.ig.InstagramDijoQueNo) as caja:
                self.ig._post("999/media", "EL-TOKEN-SECRETO",
                              image_url="https://x/1.jpg")
        finally:
            self.ig.urllib.request.urlopen = antes
        self.assertNotIn("EL-TOKEN-SECRETO", str(caja.exception))

    def test_numero_de_hoy_imprime_solo_el_numero(self):
        """Es lo que la rama del workflow captura con `$(...)`: una línea
        de más y el número que pasa a `--dibujar` y a `--publicar` ya no es
        un número."""
        import subprocess

        r = subprocess.run(
            [sys.executable, "scripts/instagram_palabra.py",
             "--numero-de-hoy", "--numero", "1"],
            cwd=str(RAIZ), capture_output=True, text=True, timeout=30)
        self.assertEqual(r.stdout.strip(), "1")


class TestElTokenDeFacebook(unittest.TestCase):
    """`scripts/fb_token.py`: el token de página que no caduca.

    Lo que se cuida es lo único que puede salir caro: que un secreto acabe
    en una pantalla, en el historial de la shell o en un registro.
    """

    def test_un_error_de_meta_no_arrastra_la_url(self):
        """La url lleva el token y la clave de la app dentro. Un error que
        la imprima los deja en el registro de la corrida para siempre."""
        import io
        import urllib.error
        import fb_token

        antes = fb_token.urllib.request.urlopen
        cuerpo = io.BytesIO(json.dumps(
            {"error": {"message": "Invalid OAuth access token."}}
        ).encode())

        def revienta(url, timeout=0):
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, cuerpo)

        fb_token.urllib.request.urlopen = revienta
        try:
            with self.assertRaises(SystemExit) as caja:
                fb_token.graph("me", access_token="EL-TOKEN-SECRETO",
                               client_secret="LA-CLAVE")
        finally:
            fb_token.urllib.request.urlopen = antes
        dicho = str(caja.exception)
        self.assertIn("Invalid OAuth", dicho)
        self.assertNotIn("EL-TOKEN-SECRETO", dicho)
        self.assertNotIn("LA-CLAVE", dicho)
        self.assertNotIn("graph.facebook.com", dicho)

    def test_pide_los_permisos_que_de_verdad_hacen_falta(self):
        """`pages_show_list` no es de adorno: sin él el paso 2 vuelve vacío
        y parece que no administras ninguna página."""
        import fb_token
        self.assertIn("pages_show_list", fb_token.PERMISOS)
        self.assertIn("pages_manage_posts", fb_token.PERMISOS)

    def _pasos(self):
        import yaml
        yml = (pathlib.Path(__file__).resolve().parent.parent
               / ".github" / "workflows" / "palabra-del-dia.yml")
        d = yaml.safe_load(yml.read_text(encoding="utf-8"))
        return yml.read_text(encoding="utf-8"), d["jobs"]["publicar"]["steps"]

    def test_el_trabajo_diario_publica_tambien_en_facebook(self):
        """En su propio paso, y que no tumbe al canal: si fueran uno solo un
        fallo de Meta se llevaría por delante la publicación de Telegram,
        que ya salió."""
        texto, pasos = self._pasos()
        fb = next(s for s in pasos if "facebook_palabra.py" in str(s.get("run", "")))
        self.assertTrue(fb.get("continue-on-error"))
        # El token va de secreto y nunca en el repositorio.
        self.assertIn("secrets.FB_TOKEN", texto)
        self.assertNotIn("EAAV", texto)

    def test_ningun_secreto_se_interpola_dentro_de_un_run(self):
        """`${{ secrets.X }}` dentro de un `run` pega el CONTENIDO del
        secreto en el script, así que uno con comillas o paréntesis lo
        rompe —o peor, se ejecuta—. Por `env:` el valor es un dato.

        Pasó el 2026-11-01: en `FB_TOKEN` se pegó por error el comando que
        imprimía el token, y el trabajo murió con «syntax error near
        unexpected token `json.load'». Con el secreto bueno habría pasado
        igual el día que Meta devuelva uno con un carácter raro dentro.
        """
        _, pasos = self._pasos()
        for s in pasos:
            self.assertNotIn(
                "secrets.", str(s.get("run", "")),
                "«%s» interpola un secreto dentro del `run`: pásalo por "
                "`env:`" % s.get("name"))

    def test_ningun_paso_decide_su_if_mirando_su_propio_env(self):
        """El `env:` de un paso NO existe todavía cuando se evalúa su propio
        `if`, así que `env.FB_TOKEN != ''` da vacío SIEMPRE y el paso se
        salta **en verde y sin decir nada**.

        Pasó el 2026-11-01, el día que se encendió Facebook: el canal
        publicó, la página ni se intentó, y el trabajo quedó en verde. El
        `continue-on-error` no ayudó, porque el paso nunca llegó a correr.
        La forma que sí funciona es una salida de un paso anterior.
        """
        _, pasos = self._pasos()
        for s in pasos:
            condicion = str(s.get("if", ""))
            if "env." not in condicion:
                continue
            suyas = set(s.get("env") or {})
            usadas = {x.split(".", 1)[1].split()[0].strip("'\"")
                      for x in condicion.split("env.")[1:]}
            self.assertFalse(
                suyas & usadas,
                "«%s» mira en su `if` una variable de su propio `env`: %s"
                % (s.get("name"), sorted(suyas & usadas)))


class TestLaPresentacionDeLectura(unittest.TestCase):
    def test_la_ficha_de_ejercicio_no_captura_explicaciones_ni_claves(self):
        fuente = ('<h3 id="tarea">Tarea 3: aquí se mide la INTERACCIÓN</h3>'
                  '<p>Responda a su compañero.</p>'
                  '<h3 id="explicacion">Lo que más baja la nota: el silencio</h3>'
                  '<p>Continúe la conversación.</p>'
                  '<div id="clave-boton"><button>Ответы</button></div>'
                  '<div id="clave"><h2>Ответы</h2><p>Modelo.</p></div>')
        resultado = construir_sitio.lectura.presentar(fuente)
        self.assertIn('</section><h3 id="explicacion">', resultado)
        self.assertEqual(resultado.count('class="ejercicio-bloque"'), 1)
        ficha = resultado.split('class="ejercicio-bloque"', 1)[1].split('</section>', 1)[0]
        self.assertNotIn('clave', ficha)

    def test_las_tablas_gramaticales_no_se_confunden_con_dialogos(self):
        def tabla(filas):
            return ('<div class="tabla-env"><table><thead><tr><th>Español</th>'
                    '<th>Русский</th></tr></thead><tbody>' + filas + '</tbody></table></div>')
        charla = tabla('<tr><td><strong>Ana:</strong> Hola.</td><td>Привет.</td></tr>'
                       '<tr><td><strong>Iván:</strong> Buenos días.</td><td>Добрый день.</td></tr>')
        gramatica = tabla('<tr><td>me puse nervioso</td><td>я занервничал</td></tr>'
                          '<tr><td>me quedé callado</td><td>я замолчал</td></tr>')
        self.assertIn('tabla-dialogo', construir_sitio.lectura.presentar(charla))
        self.assertNotIn('tabla-dialogo', construir_sitio.lectura.presentar(gramatica))

    def test_el_vocabulario_conserva_el_enfasis_y_los_dos_audios(self):
        fuente = ('<div class="tabla-env"><table><thead><tr><th>Español</th>'
                  '<th>Русский</th><th>Пример</th></tr></thead><tbody><tr>'
                  '<td><button data-audio="palabra.mp3">▶</button>la <strong>ca</strong>sa</td>'
                  '<td>дом</td><td><button data-audio="ejemplo.mp3">▶</button>'
                  'Mi casa es pequeña.</td></tr></tbody></table></div>')
        resultado = construir_sitio.lectura.presentar(fuente)
        self.assertIn('tabla-vocabulario', resultado)
        self.assertIn('la <strong>ca</strong>sa', resultado)
        self.assertEqual(re.findall(r'data-audio="([^"]+)"', resultado), ['palabra.mp3', 'ejemplo.mp3'])
        self.assertIn('role="columnheader"', resultado)

    def test_los_separadores_de_contexto_del_dialogo_se_conservan(self):
        fuente = ('<div class="tabla-env"><table><thead><tr><th>Español</th><th>Русский</th>'
                  '</tr></thead><tbody><tr><td><strong>Утром, 9:00</strong></td><td></td></tr>'
                  '<tr><td>— Buenos días.</td><td>Доброе утро.</td></tr>'
                  '<tr><td>— Hola.</td><td>Привет.</td></tr></tbody></table></div>')
        resultado = construir_sitio.lectura.presentar(fuente)
        self.assertIn('tabla-dialogo', resultado)
        self.assertIn('<strong>Утром, 9:00</strong></td><td></td>', resultado)
