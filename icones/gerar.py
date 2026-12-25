#!/usr/bin/env python3
"""Desenha os icones do app (celular e aba do navegador) e grava dentro do app.py, entre as marcas ICONES.
Ficam no app.py para o pacote continuar com 4 arquivos. Precisa de Playwright e Pillow. Uso: python3 icones/gerar.py"""
import base64
import io
import os
import textwrap

from PIL import Image
from playwright.sync_api import sync_playwright

AQUI = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(AQUI, "..", "app.py")
ESTRELA = "M0-62 18.500-21.500 62.500-16.500 30 13.500 38.500 57 0 35.500-38.500 57-30 13.500-62.500-16.500-18.500-21.500Z"


def svg(canto, escala):
    """Tres capas em leque sobre fundo escuro; a da frente tem a estrela da nota."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="%d" fill="#17171a"/>'
            '<g transform="translate(256 262) scale(%s)">'
            '<rect x="-88" y="-132" width="176" height="256" rx="22" fill="#e2603a" transform="rotate(-17 0 150)"/>'
            '<rect x="-88" y="-132" width="176" height="256" rx="22" fill="#2f86c9" transform="rotate(17 0 150)"/>'
            '<rect x="-98" y="-146" width="196" height="284" rx="24" fill="#f6f4ef"/>'
            '<path d="%s" fill="#17171a" stroke="#17171a" stroke-width="10" stroke-linejoin="round"/></g></svg>') % (canto, escala, ESTRELA)


def main():
    pecas = {"icone.svg": svg(112, 1.12).encode()}
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for nome, lado, canto, escala in (("icone-192.png", 192, 112, 1.12), ("icone-512.png", 512, 112, 1.12),
                                          ("mascara-512.png", 512, 0, 0.92), ("apple-180.png", 180, 0, 1.08)):
            pg = nav.new_page(viewport={"width": lado, "height": lado})
            pg.set_content('<body style="margin:0">' + svg(canto, escala).replace("<svg ", '<svg width="%d" height="%d" style="display:block" ' % (lado, lado), 1))
            im = Image.open(io.BytesIO(pg.screenshot(omit_background=True))).convert("RGBA")
            im = im.quantize(48, method=Image.Quantize.FASTOCTREE) if canto else im.convert("RGB").quantize(48)
            b = io.BytesIO()
            im.save(b, "PNG", optimize=True)
            pecas[nome] = b.getvalue()
            pg.close()
        nav.close()
    linhas = ["# ICONES: gerados por icones/gerar.py (nao editar a mao)", "ICONES = {"]
    for nome, b in pecas.items():
        linhas.append('    "%s":' % nome)
        linhas += ['        "%s"' % x for x in textwrap.wrap(base64.b64encode(b).decode(), 110)]
        linhas[-1] += ","
    linhas += ["}", "# FIM-ICONES"]
    s = open(APP, encoding="utf-8").read()
    a, z = s.index("# ICONES:"), s.index("# FIM-ICONES") + len("# FIM-ICONES")
    open(APP, "w", encoding="utf-8").write(s[:a] + "\n".join(linhas) + s[z:])
    print({n: len(b) for n, b in pecas.items()})


if __name__ == "__main__":
    main()
