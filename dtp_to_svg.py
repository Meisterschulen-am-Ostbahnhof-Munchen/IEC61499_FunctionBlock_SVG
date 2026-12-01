#!/usr/bin/env python3
"""Render a 4diac structured data type (.dtp, root element <DataType>) as a
small SVG: a box with the type name and one row per field (name : type).

The single-FB converter (iec61499_to_svg.py) does not know <DataType>, and a
structured type has no ports, so it gets its own simple drawing in the same
fonts and colours.

Usage:
    python dtp_to_svg.py input.dtp -o output.svg
    python dtp_to_svg.py input.dtp -o output.svg --font-url ../_static/fonts/TGL-0-17_std.ttf
"""
import argparse
import xml.etree.ElementTree as ET
from html import escape

FONT_SIZE = 12
CHAR_W = 6.6          # advance per character, estimate (no font metrics needed)
ROW_H = 20
PAD = 10
HEAD_H = 30
TYPE_COLORS = {       # same categories as the 4diac IDE colours in CLAUDE.md
    "BOOL": "#A3B08F", "BYTE": "#82A3A9", "WORD": "#82A3A9", "DWORD": "#82A3A9", "LWORD": "#82A3A9",
    "SINT": "#18519E", "INT": "#18519E", "DINT": "#18519E", "LINT": "#18519E",
    "USINT": "#18519E", "UINT": "#18519E", "UDINT": "#18519E", "ULINT": "#18519E",
    "REAL": "#DBB418", "LREAL": "#DBB418", "STRING": "#BD8663", "WSTRING": "#BD8663",
}


def parse(path):
    root = ET.parse(path).getroot()
    if root.tag != "DataType":
        raise ValueError("Unknown root element: " + root.tag)
    st = root.find("StructuredType")
    fields = []
    if st is not None:
        for v in st.findall("VarDeclaration"):
            ty = v.get("Type", "")
            if v.get("ArraySize"):
                ty += "[%s]" % v.get("ArraySize")
            fields.append((v.get("Name", ""), ty))
    ci = root.find("CompilerInfo")
    pkg = ci.get("packageName", "") if ci is not None else ""
    return root.get("Name", ""), pkg, fields


def render(name, pkg, fields, font_url=None):
    head = "%s" % name
    rows = ["%s : %s" % (n, t) for n, t in fields]
    longest = max([len(head), len(pkg)] + [len(r) for r in rows] + [10])
    w = int(longest * CHAR_W + 2 * PAD + 16 + 20)  # 16 = inset of the field label
    h = HEAD_H + (ROW_H * max(len(rows), 1)) + PAD
    ff = "'TGL 0-17_std', 'TGL 0-17', TGL, 'Times New Roman', Times, serif"
    font_face = ""
    if font_url:
        css_url = font_url.replace("\\", "\\\\").replace("'", "\\'")
        font_face = ("@font-face { font-family: 'TGL 0-17_std'; src: local('TGL 0-17_std'), "
                     "url('%s') format('truetype'); }\n" % escape(css_url))
    s = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d">' % (w + 4, h + 4, w + 4, h + 4),
         "<style>%stext { font-family: %s; font-size: %dpx; fill: #000; }</style>" % (font_face, ff, FONT_SIZE),
         '<rect x="2" y="2" width="%d" height="%d" fill="#ffffff" stroke="#000" stroke-width="1"/>' % (w, h),
         '<rect x="2" y="2" width="%d" height="%d" fill="#e8eef7" stroke="#000" stroke-width="1"/>' % (w, HEAD_H),
         '<text x="%d" y="%d" text-anchor="middle" font-weight="bold">%s</text>' % (2 + w // 2, 15, escape(head))]
    if pkg:
        s.append('<text x="%d" y="%d" text-anchor="middle" font-style="italic" font-size="10">%s</text>' % (2 + w // 2, 27, escape(pkg)))
    for i, (n, t) in enumerate(fields):
        y = 2 + HEAD_H + i * ROW_H
        col = TYPE_COLORS.get(t.split("[")[0], "#3366FF")
        s.append('<rect x="%d" y="%d" width="8" height="8" fill="%s" stroke="#000" stroke-width="0.5"/>' % (2 + PAD, y + 6, col))
        s.append('<text x="%d" y="%d">%s : %s</text>' % (2 + PAD + 16, y + 14, escape(n), escape(t)))
    s.append("</svg>")
    return "\n".join(s) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--font-url", default=None)
    a = ap.parse_args()
    name, pkg, fields = parse(a.input)
    with open(a.output, "w", encoding="utf-8", newline="") as f:
        f.write(render(name, pkg, fields, a.font_url))


if __name__ == "__main__":
    main()
