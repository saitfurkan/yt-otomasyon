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

M = 0.27            # modül: dişlilerin geçmesi için hepsinde aynı
THICK = 0.75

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
        for f, r in ((0.00, rd), (0.08, rd), (0.18, rp), (0.245, ra), (0.515, ra), (0.58, rp),
                     (0.68, rd), (0.90, rd)):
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
    hub.parent = ob
    return ob, hub, rp


def _n(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def aged(name, base, rust, paint=None, seed=0.0):
    """Eskitilmiş metal: lekeli demir, pas lekeleri, kenarlarda aşınma, yüzeyde ince çukurlar. paint verilirse üstte
    boyası yer yer dökülmüş koyu boya (kenarlardan ve lekelerden altındaki demir görünür)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    L = nt.links
    b = nt.nodes["Principled BSDF"]
    tc = _n(nt, "ShaderNodeTexCoord")
    mp = _n(nt, "ShaderNodeMapping")
    mp.inputs["Location"].default_value = (seed, seed * 1.7, seed * 0.3)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])

    def noise(scale, detail, rough):
        nz = _n(nt, "ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = detail
        nz.inputs["Roughness"].default_value = rough
        L.new(mp.outputs["Vector"], nz.inputs["Vector"])
        return nz

    def ramp(src, a, bpos):
        r = _n(nt, "ShaderNodeValToRGB")
        r.color_ramp.elements[0].position = a
        r.color_ramp.elements[1].position = bpos
        L.new(src, r.inputs["Fac"])
        return r.outputs["Color"]

    def mix(fac, c1, c2):
        mx = _n(nt, "ShaderNodeMixRGB")
        L.new(fac, mx.inputs["Fac"])
        for i, c in ((1, c1), (2, c2)):
            if isinstance(c, tuple):
                mx.inputs[i].default_value = (*c, 1)
            else:
                L.new(c, mx.inputs[i])
        return mx.outputs["Color"]

    big = noise(2.2, 8, 0.6)          # büyük lekeler
    fine = noise(18, 14, 0.7)         # ince doku
    grime = ramp(fine.outputs["Fac"], 0.35, 0.75)
    rustm = ramp(big.outputs["Fac"], 0.55, 0.72)
    geo = _n(nt, "ShaderNodeNewGeometry")
    edge = ramp(geo.outputs["Pointiness"], 0.50, 0.56)       # kenarlar
    metal = mix(grime, tuple(c * 0.55 for c in base), base)
    col = mix(rustm, metal, rust)
    rough = mix(rustm, (0.42, 0.42, 0.42), (0.9, 0.9, 0.9))
    metallic = mix(rustm, (1, 1, 1), (0.15, 0.15, 0.15))
    if paint:
        chip = noise(5.5, 10, 0.65)
        chipm = ramp(chip.outputs["Fac"], 0.68, 0.70)
        mask = _n(nt, "ShaderNodeMath")
        mask.operation = "MAXIMUM"
        L.new(chipm, mask.inputs[0])
        L.new(edge, mask.inputs[1])
        mask.use_clamp = True
        pc = mix(grime, tuple(c * 0.6 for c in paint), paint)
        col = mix(mask.outputs["Value"], pc, col)            # boya dökülen yerde metal
        rough = mix(mask.outputs["Value"], (0.6, 0.6, 0.6), rough)
        metallic = mix(mask.outputs["Value"], (0.0, 0.0, 0.0), metallic)
    else:
        col = mix(edge, col, tuple(min(1, c * 2.6 + 0.05) for c in base))   # parlamış kenarlar
    L.new(col, b.inputs["Base Color"])
    for out, key in ((rough, "Roughness"), (metallic, "Metallic")):
        bw = _n(nt, "ShaderNodeRGBToBW")
        L.new(out, bw.inputs["Color"])
        L.new(bw.outputs["Val"], b.inputs[key])
    bump = _n(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.02
    L.new(fine.outputs["Fac"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


STEEL = aged("demir", (0.045, 0.042, 0.04), (0.16, 0.075, 0.035), seed=0.0)
STEEL2 = aged("demir2", (0.04, 0.04, 0.042), (0.16, 0.075, 0.035), seed=3.1)
RED = aged("kirmizi", (0.05, 0.046, 0.042), (0.10, 0.04, 0.02), paint=(0.34, 0.018, 0.016), seed=1.3)

NR, NS = 12, 16
red, red_hub, rr = gear_mesh("kirmizi", NR, 0.36, 4)
g1, h1, r1 = gear_mesh("sol", NS, 0.5, 6)
g2, h2, r2 = gear_mesh("sag", NS, 0.5, 6)
for o in (red, red_hub):
    o.data.materials.append(RED)
for o in (g1, h1):
    o.data.materials.append(STEEL)
for o in (g2, h2):
    o.data.materials.append(STEEL2)

dist = rr + r1
PHI1, PHI2 = math.radians(162), math.radians(-18)      # sol üst / sağ alt çapraz dizilim
g1.location = (dist * math.cos(PHI1), dist * math.sin(PHI1), -0.06)
g2.location = (dist * math.cos(PHI2), dist * math.sin(PHI2), -0.06)

ratio = NR / NS


def set_angles(th):
    red.rotation_euler = (0, 0, th)
    for g, phi in ((g1, PHI1), (g2, PHI2)):
        # yan dişlinin açısı: ters yönde, oranla; diş-boşluk hizası için yarım diş kaydırma
        g.rotation_euler = (0, 0, -ratio * th + phi * (1 + ratio) + math.pi - (0.38 + 0.88) * 2 * math.pi / NS)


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


area("ana", (-6, 7, 9), 2000, (1.0, 0.88, 0.72), 3)
area("kirmizi_kenar", (5, -3, -6), 900, (1.0, 0.35, 0.2), 5)
area("soguk_kenar", (8, 5, 2), 600, (0.75, 0.82, 1.0), 2)
area("dolgu", (0, -8, 6), 180, (1, 0.95, 0.9), 8)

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
try:
    sc.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass


def look(z, x=0.0, y=0.0):
    cam.location = (x, y, z)
    cam.rotation_euler = (0, 0, 0)


# 1) logo (kare)
sc.render.resolution_x = sc.render.resolution_y = 2048
set_angles(math.radians(8))
look(26.0)
sc.render.filepath = os.path.join(OUT, "logo.png")
bpy.ops.render.render(write_still=True)

# 2) intro animasyonu: kamera yavaşça yaklaşır, kırmızı çark döner
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
os.makedirs(os.path.join(OUT, "anim"), exist_ok=True)
for f in range(NF):
    p = f / max(1, NF - 1)
    e = 1 - (1 - p) ** 2
    set_angles(math.radians(-25 + 55 * e))
    look(31.0 - 3.5 * e, 0.3 - 0.3 * e, 0.0)
    sc.render.filepath = os.path.join(OUT, "anim", "%04d.png" % f)
    bpy.ops.render.render(write_still=True)
    print("kare", f, flush=True)
print("bitti", OUT)
