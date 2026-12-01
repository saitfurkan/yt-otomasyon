"""Sistemin Çarkı: 3 boyutlu, birbirine geçmiş 3 dişli (ortada dönen kırmızı çark). Blender ile çizilir.
Kullanım: blender -b -P cark3d.py -- <cikti_klasoru> [kare_sayisi]
Çıktılar: anim/####.png (1920x1080, saydam arka plan, intro için), logo.png (2048x2048 saydam), duz.png (kenar görünüm)."""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(argv[0] if argv else "cark_out")
NF = int(argv[1]) if len(argv) > 1 else 48
os.makedirs(OUT, exist_ok=True)

M = 0.22            # modül: dişlilerin geçmesi için hepsinde aynı
THICK = 0.55

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def gear_mesh(name, n, hole_r, windows):
    rp = M * n / 2
    ra, rd = rp + M, rp - 1.25 * M
    pts = []
    for i in range(n):
        a0 = 2 * math.pi * i / n
        step = 2 * math.pi / n
        # diş: dipte geniş, uçta dar (yamuk); her dişte 8 nokta, yuvarlaklık için
        for f, r in ((0.00, rd), (0.10, rd), (0.20, rp * 0.995), (0.30, ra), (0.45, ra), (0.55, rp * 0.995),
                     (0.65, rd), (0.82, rd)):
            a = a0 + f * step
            pts.append((r * math.cos(a), r * math.sin(a)))
    bm = bmesh.new()
    outer = [bm.verts.new((x, y, 0)) for x, y in pts]
    k = len(pts)
    inner = [bm.verts.new((hole_r * math.cos(2 * math.pi * i / k + 0.001), hole_r * math.sin(2 * math.pi * i / k + 0.001), 0))
             for i in range(k)]
    for i in range(k):
        j = (i + 1) % k
        bm.faces.new((outer[i], outer[j], inner[j], inner[i]))
    ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    vs = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=vs, vec=(0, 0, THICK))
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=(0, 0, -THICK / 2))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    # pencereler (tekerlek gövdesindeki oyuklar): boolean ile
    if windows:
        wr = (hole_r + rd) / 2
        for i in range(windows):
            a = 2 * math.pi * i / windows
            bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=(rd - hole_r) * 0.30,
                                                depth=THICK * 3, location=(wr * math.cos(a), wr * math.sin(a), 0))
            cut = bpy.context.active_object
            mod = ob.modifiers.new("oyuk%d" % i, "BOOLEAN")
            mod.operation = "DIFFERENCE"
            mod.object = cut
            cut.parent = ob
            cut.hide_render = True
            cut.hide_viewport = True
    bv = ob.modifiers.new("pah", "BEVEL")
    bv.width = 0.03
    bv.segments = 3
    bv.limit_method = "ANGLE"
    bpy.context.view_layer.objects.active = ob
    for p in me.polygons:
        p.use_smooth = True
    try:
        ob.modifiers.new("wn", "WEIGHTED_NORMAL")
    except Exception:
        pass
    # göbek: öne taşan halka
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=hole_r * 1.55, depth=THICK * 1.35, location=(0, 0, 0))
    hub = bpy.context.active_object
    hm = hub.modifiers.new("delik", "BOOLEAN")
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=hole_r * 0.75, depth=THICK * 4, location=(0, 0, 0))
    hc = bpy.context.active_object
    hc.hide_render = hc.hide_viewport = True
    hc.parent = hub
    hm.operation, hm.object = "DIFFERENCE", hc
    hb = hub.modifiers.new("pah", "BEVEL")
    hb.width, hb.segments = 0.03, 3
    for p in hub.data.polygons:
        p.use_smooth = True
    hub.parent = ob
    return ob, hub, rp


def mat(name, color, metal, rough, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        key = "Emission Color" if "Emission Color" in b.inputs else "Emission"
        b.inputs[key].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


STEEL = mat("celik", (0.035, 0.037, 0.042), 1.0, 0.32)
RED = mat("kirmizi", (0.55, 0.012, 0.012), 0.55, 0.26, emit=0.04)

NR, NS = 22, 13
red, red_hub, rr = gear_mesh("kirmizi", NR, 0.55, 6)
g1, h1, r1 = gear_mesh("sol", NS, 0.36, 5)
g2, h2, r2 = gear_mesh("sag", NS, 0.36, 5)
for o in (red, red_hub):
    o.data.materials.append(RED)
for o in (g1, h1, g2, h2):
    o.data.materials.append(STEEL)

dist = rr + r1
PHI1, PHI2 = math.radians(150), math.radians(-30)      # sol üst / sağ alt çapraz dizilim
g1.location = (dist * math.cos(PHI1), dist * math.sin(PHI1), -0.04)
g2.location = (dist * math.cos(PHI2), dist * math.sin(PHI2), 0.04)

ratio = NR / NS


def set_angles(th):
    red.rotation_euler = (0, 0, th)
    for g, phi in ((g1, PHI1), (g2, PHI2)):
        # yan dişlinin açısı: ters yönde, oranla; diş-boşluk hizası için yarım diş kaydırma
        g.rotation_euler = (0, 0, -ratio * th + phi * (1 + ratio) + math.pi - 1.25 * 2 * math.pi / NS)


# grup: hafif eğik dursun (3 boyut hissi)
root = bpy.data.objects.new("kok", None)
sc.collection.objects.link(root)
for o in (red, g1, g2):
    o.parent = root
root.rotation_euler = (math.radians(-18), math.radians(14), 0)

# ışıklar: üst-sol ana ışık, arkadan kırmızı kenar, sağdan soğuk kenar
def area(name, loc, energy, color, size):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.color, ld.size = energy, color, size
    lo = bpy.data.objects.new(name, ld)
    sc.collection.objects.link(lo)
    lo.location = loc
    d = Vector((0, 0, 0)) - Vector(loc)
    lo.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return lo


area("ana", (-5, 6, 9), 2600, (1.0, 0.96, 0.92), 4)
area("kirmizi_kenar", (5, -3, -6), 1800, (1.0, 0.15, 0.1), 5)
area("soguk_kenar", (8, 5, 2), 900, (0.6, 0.75, 1.0), 3)
area("dolgu", (0, -8, 6), 250, (1, 1, 1), 8)

w = bpy.data.worlds.new("dunya")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.004, 0.005, 1)
sc.world = w

cd = bpy.data.cameras.new("kamera")
cd.lens = 70
cam = bpy.data.objects.new("kamera", cd)
sc.collection.objects.link(cam)
sc.camera = cam

sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = int(os.environ.get("ORNEK", "40"))
try:
    sc.cycles.use_denoising = True
except Exception:
    pass
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
try:
    sc.view_settings.view_transform = "AgX"
except Exception:
    sc.view_settings.view_transform = "Filmic"
sc.view_settings.look = "None"


def look(z, x=0.0, y=0.0):
    cam.location = (x, y, z)
    cam.rotation_euler = (0, 0, 0)


# 1) logo (kare)
sc.render.resolution_x = sc.render.resolution_y = 2048
set_angles(math.radians(8))
look(15.5)
sc.render.filepath = os.path.join(OUT, "logo.png")
bpy.ops.render.render(write_still=True)

# 2) intro animasyonu: kamera yavaşça yaklaşır, kırmızı çark döner
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
os.makedirs(os.path.join(OUT, "anim"), exist_ok=True)
for f in range(NF):
    p = f / max(1, NF - 1)
    e = 1 - (1 - p) ** 2
    set_angles(math.radians(-25 + 55 * e))
    look(17.5 - 2.0 * e, 0.25 - 0.25 * e, 0.0)
    sc.render.filepath = os.path.join(OUT, "anim", "%04d.png" % f)
    bpy.ops.render.render(write_still=True)
    print("kare", f, flush=True)
print("bitti", OUT)
