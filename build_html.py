#!/usr/bin/env python3
"""Gera index.html (o que vai para a VM) a partir da pasta pagina/: index.html + estilo.css + js/*.js, na ordem dos numeros.

Tudo num arquivo so para o pacote e o instalador continuarem simples. Uso: python3 build_html.py [--check]
(--check: so confere se index.html esta em dia)
"""
import glob
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
MARCA = "<!-- FIM-DO-HTML-MIDIAS -->"


def le(*p):
    with open(os.path.join(AQUI, "pagina", *p), encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n").rstrip()


def construir():
    js = [os.path.basename(x) for x in sorted(glob.glob(os.path.join(AQUI, "pagina", "js", "*.js")))]
    codigo = "\n".join(le("js", n) for n in js)
    if "</script" in codigo or "</style" in le("estilo.css"):
        raise SystemExit("ERRO: ha um fechamento de script ou style dentro do codigo")
    s = le("index.html").replace("@@ESTILO@@", le("estilo.css")).replace("@@CODIGO@@", codigo)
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
