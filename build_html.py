#!/usr/bin/env python3
"""Gera index.html (o que vai para a VM) a partir de index.src.html.

Nao ha mais minificacao: o pacote nao tem limite de tamanho, entao o index.html e o fonte legivel, so com
o fim de linha normalizado (LF) e a marca final garantida. Uso: python3 build_html.py [--check]
(--check: so confere se index.html esta em dia)
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
MARCA = "<!-- FIM-DO-HTML-MIDIAS -->"


def construir():
    with open(os.path.join(AQUI, "index.src.html"), encoding="utf-8", newline="") as f:
        s = f.read().replace("\r\n", "\n")
    s = s.replace(MARCA, "").rstrip()
    return s + "\n" + MARCA + "\n"


if __name__ == "__main__":
    novo = construir()
    alvo = os.path.join(AQUI, "index.html")
    if "--check" in sys.argv:
        atual = open(alvo, encoding="utf-8").read() if os.path.exists(alvo) else ""
        print("index.html em dia" if atual == novo else "index.html DESATUALIZADO")
        sys.exit(0 if atual == novo else 1)
    with open(alvo, "w", encoding="utf-8", newline="\n") as f:
        f.write(novo)
    print("index.html: %d bytes" % len(novo.encode()))
