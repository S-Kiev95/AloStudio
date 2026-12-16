"""Write the A of the AloStudio wordmark, the one on the laptop's lid, to
design/3d/logo-a.json for build_devices.py.

The wordmark is set in Neonderthaw (Google Fonts, SIL Open Font License),
whose letters are thin neon tubes. Run headless from the repo root with the
font file, for example the latin .woff2 that next/font puts in
frontend/.next/static/media (the latin @font-face of the built CSS names it):

    blender -b -P design/3d/extract_logo_a.py -- path/to/Neonderthaw.woff2

The JSON holds the glyph's closed Bezier outlines in font units (1 = the em):
one list per outline of [point, left handle, right handle], each (x, y).
"""

import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "logo-a.json")


def main():
    font_path = sys.argv[sys.argv.index("--") + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    text = bpy.data.curves.new("A", "FONT")
    text.body = "A"
    text.font = bpy.data.fonts.load(font_path)
    obj = bpy.data.objects.new("A", text)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target="CURVE")

    def xy(v):
        return [round(v.x, 5), round(v.y, 5)]

    outlines = [
        [[xy(p.co), xy(p.handle_left), xy(p.handle_right)] for p in spline.bezier_points]
        for spline in obj.data.splines
    ]
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(outlines, f, separators=(",", ":"))
    print("LOGO A outlines:", [len(o) for o in outlines])


main()
