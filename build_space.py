import bpy, bmesh, math, json, os, sys
from mathutils import Vector, Matrix, Euler

D = os.path.dirname(os.path.abspath(__file__))
TX = os.path.join(D, 'dl')
FPS = 24
NF = 1104  # 46 s

for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 8
sc.cycles.use_denoising = True
sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.max_bounces = 3; sc.cycles.diffuse_bounces = 1; sc.cycles.glossy_bounces = 1
sc.cycles.transmission_bounces = 2; sc.cycles.transparent_max_bounces = 16; sc.cycles.volume_bounces = 0
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.render.resolution_percentage = 100
sc.render.film_transparent = False
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 0, NF - 1
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'

def img(name, cs='sRGB'):
    p = os.path.join(TX, name)
    if not os.path.exists(p): return None
    im = bpy.data.images.load(p); im.colorspace_settings.name = cs; return im

def mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    return m, nt

def N(nt, t, **kw):
    n = nt.nodes.new(t)
    for k, v in kw.items(): setattr(n, k, v)
    return n

def M(nt, op, a, b=None, clamp=False):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    L = nt.links
    if isinstance(a, (int, float)): n.inputs[0].default_value = a
    else: L.new(a, n.inputs[0])
    if b is not None:
        if isinstance(b, (int, float)): n.inputs[1].default_value = b
        else: L.new(b, n.inputs[1])
    return n.outputs[0]

def smooth(nt, x, a, b):
    n = nt.nodes.new('ShaderNodeMapRange'); n.interpolation_type = 'SMOOTHSTEP'
    n.inputs[1].default_value = a; n.inputs[2].default_value = b; n.inputs[3].default_value = 0; n.inputs[4].default_value = 1
    nt.links.new(x, n.inputs[0]); return n.outputs[0]

def value(nt, v, name):
    n = nt.nodes.new('ShaderNodeValue'); n.outputs[0].default_value = v; n.name = name; n.label = name
    return n

SUN = Vector((1.0, 0.25, 0.28)).normalized()   # direction towards the sun

def equirect(nt):
    tc = N(nt, 'ShaderNodeTexCoord')
    nm = N(nt, 'ShaderNodeVectorMath', operation='NORMALIZE'); nt.links.new(tc.outputs['Object'], nm.inputs[0])
    sp = N(nt, 'ShaderNodeSeparateXYZ'); nt.links.new(nm.outputs[0], sp.inputs[0])
    lon = M(nt, 'ARCTAN2', sp.outputs[1], sp.outputs[0])
    lat = M(nt, 'ARCSINE', sp.outputs[2])
    u = M(nt, 'ADD', M(nt, 'DIVIDE', lon, 2 * math.pi), 0.5)
    v = M(nt, 'ADD', M(nt, 'DIVIDE', lat, math.pi), 0.5)
    cb = N(nt, 'ShaderNodeCombineXYZ'); nt.links.new(u, cb.inputs[0]); nt.links.new(v, cb.inputs[1])
    return cb.outputs[0], nm.outputs[0]

def sun_dot(nt):
    g = N(nt, 'ShaderNodeNewGeometry')
    dp = N(nt, 'ShaderNodeVectorMath', operation='DOT_PRODUCT'); nt.links.new(g.outputs['Normal'], dp.inputs[0])
    dp.inputs[1].default_value = SUN
    return dp.outputs['Value']

def sphere(name, r, seg=128, ring=64):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring, radius=r)
    o = bpy.context.object; o.name = name
    bpy.ops.object.shade_smooth()
    return o

def _world():
    wd = bpy.data.worlds.new('w'); sc.world = wd
    wd.use_nodes = True
    nt = wd.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    L = nt.links
    tc = nt.nodes.new('ShaderNodeTexCoord')
    # milky way base
    env = nt.nodes.new('ShaderNodeTexEnvironment')
    env.image = bpy.data.images.load(os.path.join(TX, 'stars.jpg')); L.new(tc.outputs['Generated'], env.inputs[0])
    mw = nt.nodes.new('ShaderNodeMath'); mw.operation = 'POWER'
    bw = nt.nodes.new('ShaderNodeRGBToBW'); L.new(env.outputs[0], bw.inputs[0])
    hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 1.6; L.new(env.outputs[0], hs.inputs['Color'])
    # procedural crisp stars
    def layer(scale, keep, rad, gain):
        vo = nt.nodes.new('ShaderNodeTexVoronoi'); vo.feature = 'F1'; vo.inputs['Scale'].default_value = scale
        L.new(tc.outputs['Generated'], vo.inputs['Vector'])
        sep = nt.nodes.new('ShaderNodeSeparateColor'); L.new(vo.outputs['Color'], sep.inputs[0])
        r = sep.outputs[0]; g = sep.outputs[1]
        on = nt.nodes.new('ShaderNodeMath'); on.operation = 'GREATER_THAN'; L.new(r, on.inputs[0]); on.inputs[1].default_value = 1 - keep
        d = nt.nodes.new('ShaderNodeMath'); d.operation = 'DIVIDE'; L.new(vo.outputs['Distance'], d.inputs[0]); d.inputs[1].default_value = rad * scale
        d2 = nt.nodes.new('ShaderNodeMath'); d2.operation = 'MULTIPLY'; L.new(d.outputs[0], d2.inputs[0]); L.new(d.outputs[0], d2.inputs[1])
        ex = nt.nodes.new('ShaderNodeMath'); ex.operation = 'MULTIPLY'; L.new(d2.outputs[0], ex.inputs[0]); ex.inputs[1].default_value = -1
        e = nt.nodes.new('ShaderNodeMath'); e.operation = 'EXPONENT'; L.new(ex.outputs[0], e.inputs[0])
        br = nt.nodes.new('ShaderNodeMath'); br.operation = 'POWER'; L.new(g, br.inputs[0]); br.inputs[1].default_value = 5.0
        m1 = nt.nodes.new('ShaderNodeMath'); m1.operation = 'MULTIPLY'; L.new(e.outputs[0], m1.inputs[0]); L.new(on.outputs[0], m1.inputs[1])
        m2 = nt.nodes.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'; L.new(m1.outputs[0], m2.inputs[0]); L.new(br.outputs[0], m2.inputs[1])
        m3 = nt.nodes.new('ShaderNodeMath'); m3.operation = 'MULTIPLY_ADD'; L.new(m1.outputs[0], m3.inputs[0]); m3.inputs[1].default_value = 0.05 * gain; L.new(m2.outputs[0], m3.inputs[2])
        m4 = nt.nodes.new('ShaderNodeMath'); m4.operation = 'MULTIPLY'; L.new(m3.outputs[0], m4.inputs[0]); m4.inputs[1].default_value = gain
        # tint
        ramp = nt.nodes.new('ShaderNodeValToRGB'); L.new(sep.outputs[2], ramp.inputs[0])
        ramp.color_ramp.elements[0].color = (0.65, 0.78, 1.0, 1); ramp.color_ramp.elements[1].color = (1.0, 0.86, 0.68, 1)
        mix = nt.nodes.new('ShaderNodeVectorMath'); mix.operation = 'SCALE'; L.new(ramp.outputs[0], mix.inputs[0]); L.new(m4.outputs[0], mix.inputs['Scale'])
        return mix.outputs[0]
    s1 = layer(260, 0.12, 0.00040, 5.0)
    s2 = layer(90, 0.10, 0.00060, 14.0)
    s3 = layer(700, 0.16, 0.00030, 1.6)
    a1 = nt.nodes.new('ShaderNodeVectorMath'); a1.operation = 'ADD'; L.new(s1, a1.inputs[0]); L.new(s2, a1.inputs[1])
    a2 = nt.nodes.new('ShaderNodeVectorMath'); a2.operation = 'ADD'; L.new(a1.outputs[0], a2.inputs[0]); L.new(s3, a2.inputs[1])
    mwc = nt.nodes.new('ShaderNodeVectorMath'); mwc.operation = 'SCALE'; L.new(hs.outputs[0], mwc.inputs[0]); mwc.inputs['Scale'].default_value = 0.22
    a3 = nt.nodes.new('ShaderNodeVectorMath'); a3.operation = 'ADD'; L.new(a2.outputs[0], a3.inputs[0]); L.new(mwc.outputs[0], a3.inputs[1])
    cam_bg = nt.nodes.new('ShaderNodeBackground'); L.new(a3.outputs[0], cam_bg.inputs[0]); cam_bg.inputs[1].default_value = 1.0
    amb = nt.nodes.new('ShaderNodeBackground'); amb.inputs[0].default_value = (0.004, 0.006, 0.012, 1); amb.inputs[1].default_value = 1.0
    lp = nt.nodes.new('ShaderNodeLightPath')
    mx = nt.nodes.new('ShaderNodeMixShader'); L.new(lp.outputs['Is Camera Ray'], mx.inputs[0]); L.new(amb.outputs[0], mx.inputs[1]); L.new(cam_bg.outputs[0], mx.inputs[2])
    out = nt.nodes.new('ShaderNodeOutputWorld'); L.new(mx.outputs[0], out.inputs[0])

_world()
# ------------------------------------------------------------------ Earth
root = bpy.data.objects.new('EarthRoot', None); sc.collection.objects.link(root)
root.rotation_euler = (0, 0, math.radians(20))
R = 10.0
earth = sphere('Earth', R, 192, 96); earth.parent = root
m, nt = mat('earth'); earth.data.materials.append(m)
uv, nrm = equirect(nt)
tday = N(nt, 'ShaderNodeTexImage', image=img('earth_day.jpg'), interpolation='Cubic', extension='REPEAT'); nt.links.new(uv, tday.inputs[0])
tnig = N(nt, 'ShaderNodeTexImage', image=img('earth_night.jpg'), interpolation='Linear', extension='REPEAT'); nt.links.new(uv, tnig.inputs[0])
hs = N(nt, 'ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 1.3; hs.inputs['Value'].default_value = 1.05
nt.links.new(tday.outputs[0], hs.inputs['Color'])
bsdf = N(nt, 'ShaderNodeBsdfPrincipled'); bsdf.inputs['Roughness'].default_value = 0.55
bsdf.inputs['Specular IOR Level'].default_value = 0.35
nt.links.new(hs.outputs[0], bsdf.inputs['Base Color'])
dark = M(nt, 'SUBTRACT', 1.0, smooth(nt, sun_dot(nt), -0.08, 0.22))
nightv = value(nt, 0.0, 'night')
ns = M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', dark, nightv.outputs[0]), 6.0)
nt.links.new(tnig.outputs[0], bsdf.inputs['Emission Color'])
nt.links.new(ns, bsdf.inputs['Emission Strength'])
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(bsdf.outputs[0], out.inputs[0])
EARTH_NIGHT = nightv

# clouds
cl = sphere('Clouds', R * 1.008, 160, 80); cl.parent = root
m, nt = mat('clouds'); cl.data.materials.append(m)
uv, nrm = equirect(nt)
ci = img('earth_clouds.jpg', 'Non-Color')
if ci:
    tc_ = N(nt, 'ShaderNodeTexImage', image=ci, interpolation='Linear', extension='REPEAT'); nt.links.new(uv, tc_.inputs[0])
    cov = smooth(nt, tc_.outputs[0], 0.12, 0.85)
else:
    tco = N(nt, 'ShaderNodeTexCoord')
    nz = N(nt, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.1; nz.inputs['Detail'].default_value = 14; nz.inputs['Roughness'].default_value = 0.66
    nz.inputs['Distortion'].default_value = 0.6
    nt.links.new(tco.outputs['Object'], nz.inputs['Vector'])
    sp = N(nt, 'ShaderNodeSeparateXYZ'); nt.links.new(nrm, sp.inputs[0])
    band = M(nt, 'ADD', M(nt, 'MULTIPLY', M(nt, 'ABSOLUTE', M(nt, 'SINE', M(nt, 'MULTIPLY', M(nt, 'ARCSINE', sp.outputs[2]), 3.0))), 0.10), 0.0)
    cov = smooth(nt, M(nt, 'ADD', nz.outputs[0], band), 0.58, 0.78)
cov = M(nt, 'MULTIPLY', cov, 0.92)
cb = N(nt, 'ShaderNodeBsdfPrincipled'); cb.inputs['Base Color'].default_value = (1, 1, 1, 1); cb.inputs['Roughness'].default_value = 0.9
tr = N(nt, 'ShaderNodeBsdfTransparent')
mx = N(nt, 'ShaderNodeMixShader'); nt.links.new(cov, mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(cb.outputs[0], mx.inputs[2])
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(mx.outputs[0], out.inputs[0])

# atmosphere (rim glow)
at = sphere('Atmos', R * 1.03, 128, 64); at.parent = root
m, nt = mat('atmos'); at.data.materials.append(m)
lw = N(nt, 'ShaderNodeLayerWeight'); lw.inputs[0].default_value = 0.5
rim = M(nt, 'POWER', lw.outputs['Facing'], 6.0)
lit = smooth(nt, sun_dot(nt), -0.35, 0.45)
atmv = value(nt, 1.0, 'atm')
st = M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', rim, M(nt, 'ADD', lit, 0.04)), 9.0), atmv.outputs[0])
em = N(nt, 'ShaderNodeEmission'); em.inputs[0].default_value = (0.25, 0.55, 1.0, 1); nt.links.new(st, em.inputs[1])
tr = N(nt, 'ShaderNodeBsdfTransparent'); ad = N(nt, 'ShaderNodeAddShader')
nt.links.new(tr.outputs[0], ad.inputs[0]); nt.links.new(em.outputs[0], ad.inputs[1])
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(ad.outputs[0], out.inputs[0])
EARTH_ATM = atmv

# impact point (object space)
LAT, LON = math.radians(21.3), math.radians(-89.6)
YOBJ = Vector((math.cos(LAT) * math.cos(LON), math.cos(LAT) * math.sin(LON), math.sin(LAT)))

def angle_from_impact(nt):
    tc = N(nt, 'ShaderNodeTexCoord')
    nm = N(nt, 'ShaderNodeVectorMath', operation='NORMALIZE'); nt.links.new(tc.outputs['Object'], nm.inputs[0])
    dp = N(nt, 'ShaderNodeVectorMath', operation='DOT_PRODUCT'); nt.links.new(nm.outputs[0], dp.inputs[0]); dp.inputs[1].default_value = YOBJ
    return M(nt, 'ARCCOSINE', M(nt, 'MINIMUM', dp.outputs['Value'], 1.0)), tc

# dust shell
du = sphere('Dust', R * 1.014, 160, 80); du.parent = root
m, nt = mat('dust'); du.data.materials.append(m)
ang, tc = angle_from_impact(nt)
nz = N(nt, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.9; nz.inputs['Detail'].default_value = 10; nz.inputs['Roughness'].default_value = 0.6
nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
dr = value(nt, 0.0, 'dust_r'); dd = value(nt, 0.0, 'dust_d')
a2 = M(nt, 'ADD', ang, M(nt, 'MULTIPLY', M(nt, 'SUBTRACT', nz.outputs[0], 0.5), 0.45))
front = M(nt, 'SUBTRACT', 1.0, smooth(nt, M(nt, 'SUBTRACT', a2, dr.outputs[0]), -0.25, 0.0))
alpha = M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', front, dd.outputs[0]), smooth(nt, nz.outputs[0], 0.12, 0.42))
alpha = M(nt, 'MINIMUM', M(nt, 'MULTIPLY', alpha, 1.25), 1.0)
db = N(nt, 'ShaderNodeBsdfPrincipled'); db.inputs['Base Color'].default_value = (0.13, 0.11, 0.10, 1); db.inputs['Roughness'].default_value = 1.0
tr = N(nt, 'ShaderNodeBsdfTransparent')
mx = N(nt, 'ShaderNodeMixShader'); nt.links.new(alpha, mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(db.outputs[0], mx.inputs[2])
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(mx.outputs[0], out.inputs[0])
DUST_R, DUST_D = dr, dd

# impact fx shell (flash + shockwave ring + molten glow)
fx = sphere('FX', R * 1.02, 192, 96); fx.parent = root
m, nt = mat('fx'); fx.data.materials.append(m)
ang, tc = angle_from_impact(nt)
rr = value(nt, 0.0, 'ring_r'); ri = value(nt, 0.0, 'ring_i'); fl = value(nt, 0.0, 'flash'); gl = value(nt, 0.0, 'glow')
dif = M(nt, 'DIVIDE', M(nt, 'SUBTRACT', ang, rr.outputs[0]), 0.013)
ring = M(nt, 'EXPONENT', M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', dif, dif), -1.0))
ring2 = M(nt, 'EXPONENT', M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', M(nt, 'DIVIDE', M(nt, 'SUBTRACT', ang, M(nt, 'MULTIPLY', rr.outputs[0], 0.72)), 0.03), M(nt, 'DIVIDE', M(nt, 'SUBTRACT', ang, M(nt, 'MULTIPLY', rr.outputs[0], 0.72)), 0.03)), -1.0))
core = M(nt, 'EXPONENT', M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', M(nt, 'DIVIDE', ang, 0.035), M(nt, 'DIVIDE', ang, 0.035)), -1.0))
glo = M(nt, 'EXPONENT', M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', M(nt, 'DIVIDE', ang, 0.03), M(nt, 'DIVIDE', ang, 0.03)), -1.0))
s_ring = M(nt, 'MULTIPLY', M(nt, 'ADD', ring, M(nt, 'MULTIPLY', ring2, 0.45)), ri.outputs[0])
s_core = M(nt, 'MULTIPLY', core, fl.outputs[0])
s_glow = M(nt, 'MULTIPLY', glo, gl.outputs[0])
e1 = N(nt, 'ShaderNodeEmission'); e1.inputs[0].default_value = (1.0, 0.42, 0.10, 1); nt.links.new(M(nt, 'MULTIPLY', s_ring, 9.0), e1.inputs[1])
e2 = N(nt, 'ShaderNodeEmission'); e2.inputs[0].default_value = (1.0, 0.92, 0.75, 1); nt.links.new(M(nt, 'MULTIPLY', s_core, 60.0), e2.inputs[1])
e3 = N(nt, 'ShaderNodeEmission'); e3.inputs[0].default_value = (1.0, 0.32, 0.05, 1); nt.links.new(M(nt, 'MULTIPLY', s_glow, 30.0), e3.inputs[1])
tr = N(nt, 'ShaderNodeBsdfTransparent')
a1 = N(nt, 'ShaderNodeAddShader'); nt.links.new(tr.outputs[0], a1.inputs[0]); nt.links.new(e1.outputs[0], a1.inputs[1])
a2_ = N(nt, 'ShaderNodeAddShader'); nt.links.new(a1.outputs[0], a2_.inputs[0]); nt.links.new(e2.outputs[0], a2_.inputs[1])
a3 = N(nt, 'ShaderNodeAddShader'); nt.links.new(a2_.outputs[0], a3.inputs[0]); nt.links.new(e3.outputs[0], a3.inputs[1])
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(a3.outputs[0], out.inputs[0])
RING_R, RING_I, FLASH, GLOW = rr, ri, fl, gl

def textured_planet(name, r, tex, loc, rot=(0, 0, 0), sat=1.15, seg=128):
    o = sphere(name, r, seg, seg // 2); o.location = loc; o.rotation_euler = rot
    m, nt = mat(name); o.data.materials.append(m)
    t = N(nt, 'ShaderNodeTexImage', image=img(tex), interpolation='Cubic')
    uvn = N(nt, 'ShaderNodeUVMap'); nt.links.new(uvn.outputs[0], t.inputs[0])
    hs = N(nt, 'ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = sat
    nt.links.new(t.outputs[0], hs.inputs['Color'])
    b = N(nt, 'ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value = 0.85; b.inputs['Specular IOR Level'].default_value = 0.1
    nt.links.new(hs.outputs[0], b.inputs['Base Color'])
    out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(b.outputs[0], out.inputs[0])
    return o

MOON = Vector((-30, -62, 9))
moon = textured_planet('Moon', 2.7, 'moon.jpg', MOON, (0, 0, math.radians(200)), 1.0)
MARS = Vector((0, -600, 0))
mars = textured_planet('Mars', 8, 'mars.jpg', MARS, (math.radians(10), 0, math.radians(60)), 1.25)
SAT = Vector((-400, -1500, 100))
sat = textured_planet('Saturn', 50, 'saturn.jpg', SAT, (math.radians(-20), math.radians(8), 0), 1.2)
C1 = SAT + Vector((95, 205, 46)); _f = (SAT - C1).normalized(); _r = _f.cross(Vector((0, 0, 1))).normalized(); _u = _r.cross(_f)
JUP = C1 + _f * 480 + _r * (-150) + _u * 70
jup = textured_planet('Jupiter', 70, 'jupiter.jpg', JUP, (math.radians(6), 0, math.radians(30)), 1.3)

# saturn rings
bm = bmesh.new()
RIN, ROUT, SEGS = 50 * 1.236, 50 * 2.327, 256
vin = [bm.verts.new((RIN * math.cos(2 * math.pi * i / SEGS), RIN * math.sin(2 * math.pi * i / SEGS), 0)) for i in range(SEGS)]
vout = [bm.verts.new((ROUT * math.cos(2 * math.pi * i / SEGS), ROUT * math.sin(2 * math.pi * i / SEGS), 0)) for i in range(SEGS)]
for i in range(SEGS):
    j = (i + 1) % SEGS; bm.faces.new((vin[i], vout[i], vout[j], vin[j]))
me = bpy.data.meshes.new('rings'); bm.to_mesh(me); bm.free()
rings = bpy.data.objects.new('Rings', me); sc.collection.objects.link(rings)
rings.location = SAT; rings.rotation_euler = sat.rotation_euler
m, nt = mat('rings'); rings.data.materials.append(m)
tc = N(nt, 'ShaderNodeTexCoord')
ln = N(nt, 'ShaderNodeVectorMath', operation='LENGTH'); nt.links.new(tc.outputs['Object'], ln.inputs[0])
u = M(nt, 'DIVIDE', M(nt, 'SUBTRACT', ln.outputs['Value'], RIN), ROUT - RIN)
cb = N(nt, 'ShaderNodeCombineXYZ'); nt.links.new(u, cb.inputs[0]); cb.inputs[1].default_value = 0.5
t = N(nt, 'ShaderNodeTexImage', image=img('ring.png'), interpolation='Linear', extension='EXTEND'); nt.links.new(cb.outputs[0], t.inputs[0])
b = N(nt, 'ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value = 0.9
nt.links.new(t.outputs['Color'], b.inputs['Base Color']); nt.links.new(t.outputs['Alpha'], b.inputs['Alpha'])
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(b.outputs[0], out.inputs[0])

# ------------------------------------------------------------------ asteroid
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=1.0)
ast = bpy.context.object; ast.name = 'Asteroid'
ast.scale = (1.0, 0.78, 0.66)
tx1 = bpy.data.textures.new('ad1', 'VORONOI'); tx1.noise_scale = 0.55
d1 = ast.modifiers.new('d1', 'DISPLACE'); d1.texture = tx1; d1.strength = -0.28; d1.texture_coords = 'LOCAL'
tx2 = bpy.data.textures.new('ad2', 'CLOUDS'); tx2.noise_scale = 0.32; tx2.noise_depth = 4
d2 = ast.modifiers.new('d2', 'DISPLACE'); d2.texture = tx2; d2.strength = 0.35; d2.texture_coords = 'LOCAL'
bpy.ops.object.shade_smooth()
m, nt = mat('rock'); ast.data.materials.append(m)
tco = N(nt, 'ShaderNodeTexCoord')
nz = N(nt, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 6; nz.inputs['Detail'].default_value = 12
nt.links.new(tco.outputs['Object'], nz.inputs['Vector'])
cr = N(nt, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.05, 0.045, 0.04, 1); cr.color_ramp.elements[1].color = (0.32, 0.29, 0.26, 1)
nt.links.new(nz.outputs[0], cr.inputs[0])
bp = N(nt, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.8; nt.links.new(nz.outputs[0], bp.inputs['Height'])
b = N(nt, 'ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value = 0.95
nt.links.new(cr.outputs[0], b.inputs['Base Color']); nt.links.new(bp.outputs[0], b.inputs['Normal'])
heat = value(nt, 0.0, 'heat')
lw = N(nt, 'ShaderNodeLayerWeight'); lw.inputs[0].default_value = 0.35
nt.links.new(M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', lw.outputs['Facing'], heat.outputs[0]), 40.0), b.inputs['Emission Strength'])
b.inputs['Emission Color'].default_value = (1.0, 0.45, 0.1, 1)
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(b.outputs[0], out.inputs[0])
AST_HEAT = heat

# trail (cone, +Z = flight direction, tip trails behind)
TL = 1.0
bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.0, radius2=1.0, depth=TL)
trail = bpy.context.object; trail.name = 'Trail'
bpy.ops.object.shade_smooth()
m, nt = mat('trail'); trail.data.materials.append(m)
tco = N(nt, 'ShaderNodeTexCoord')
sp = N(nt, 'ShaderNodeSeparateXYZ'); nt.links.new(tco.outputs['Generated'], sp.inputs[0])
along = M(nt, 'POWER', sp.outputs[2], 3.2)  # 0 at tip, 1 at rock
lw = N(nt, 'ShaderNodeLayerWeight'); lw.inputs[0].default_value = 0.5
core = M(nt, 'POWER', M(nt, 'SUBTRACT', 1.0, lw.outputs['Facing']), 3.0)
ti = value(nt, 0.0, 'trail_i'); tcol = N(nt, 'ShaderNodeRGB'); tcol.name = 'trail_c'; tcol.outputs[0].default_value = (1.0, 0.5, 0.15, 1)
s = M(nt, 'MULTIPLY', M(nt, 'MULTIPLY', along, core), ti.outputs[0])
em = N(nt, 'ShaderNodeEmission'); nt.links.new(tcol.outputs[0], em.inputs[0]); nt.links.new(s, em.inputs[1])
tr = N(nt, 'ShaderNodeBsdfTransparent'); ad = N(nt, 'ShaderNodeAddShader')
nt.links.new(tr.outputs[0], ad.inputs[0]); nt.links.new(em.outputs[0], ad.inputs[1])
out = N(nt, 'ShaderNodeOutputMaterial'); nt.links.new(ad.outputs[0], out.inputs[0])
TRAIL_I, TRAIL_C = ti, tcol

# ------------------------------------------------------------------ light & camera
ld = bpy.data.lights.new('sun', 'SUN'); ld.energy = 4.2; ld.angle = math.radians(0.6)
lo = bpy.data.objects.new('sun', ld); sc.collection.objects.link(lo)
lo.rotation_euler = SUN.to_track_quat('Z', 'Y').to_euler()
SUNL = ld

cd = bpy.data.cameras.new('cam'); cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36; cd.clip_start = 0.05; cd.clip_end = 6000
cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
tgt = bpy.data.objects.new('tgt', None); sc.collection.objects.link(tgt)
c = cam.constraints.new('TRACK_TO'); c.target = tgt; c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'

def key(obj, path, f, v):
    setattr(obj, path, v) if not isinstance(obj, bpy.types.NodeSocket) else None
    obj.keyframe_insert(path, frame=f)

def kv(node, f, v):
    node.outputs[0].default_value = v; node.outputs[0].keyframe_insert('default_value', frame=f)

def kloc(o, f, p): o.location = p; o.keyframe_insert('location', frame=f)

ROTZ = Matrix.Rotation(math.radians(20), 3, 'Z')
YW = ROTZ @ YOBJ   # impact direction, world
EAST = Vector((0, 0, 1)).cross(YW).normalized(); NORTH = YW.cross(EAST).normalized()

def ease(a, b, t): t = t * t * (3 - 2 * t); return a.lerp(b, t)

SHOTS = []
def shot(f0, f1, c0, c1, t0, t1, lens, steps=6):
    for i in range(steps + 1):
        t = i / steps; f = round(f0 + (f1 - 1 - f0) * t)
        kloc(cam, f, ease(c0, c1, t)); kloc(tgt, f, ease(t0, t1, t))
        cd.lens = lens; cd.keyframe_insert('lens', frame=f)
    SHOTS.append((f0, f1))

trail_dir = {}
def fly(f0, f1, p0, p1, tlen, tint0, tint1, heat0=0.0, heat1=0.0, col=(1.0, 0.5, 0.15), size=1.0, spin=1.0):
    d = (p1 - p0).normalized()
    q = d.to_track_quat('Z', 'Y').to_euler()
    for f, p, ti_, h in ((f0, p0, tint0, heat0), (f1 - 1, p1, tint1, heat1)):
        kloc(ast, f, p); ast.scale = (size, size * 0.78, size * 0.66); ast.keyframe_insert('scale', frame=f)
        ast.rotation_euler = (spin * f * 0.031, spin * f * 0.017, spin * f * 0.023); ast.keyframe_insert('rotation_euler', frame=f)
        kloc(trail, f, p - d * (tlen * 0.5 - size * 0.25))
        trail.rotation_euler = q; trail.keyframe_insert('rotation_euler', frame=f)
        trail.scale = (size * 0.75, size * 0.75, tlen); trail.keyframe_insert('scale', frame=f)
        kv(TRAIL_I, f, ti_); kv(AST_HEAT, f, h)
        TRAIL_C.outputs[0].default_value = col + (1,); TRAIL_C.outputs[0].keyframe_insert('default_value', frame=f)

def lookdir(c, t):
    return (t - c).normalized()

# S1 0-108: Saturn + Jupiter establishing
c0 = C1; c1 = SAT + Vector((84, 182, 40))
shot(0, 108, c0, c1, SAT + _r * (-14) + _u * 12, SAT + _r * (-20) + _u * 16, 30)
fly(0, 108, SAT + Vector((0, 0, 4000)), SAT + Vector((0, 0, 4001)), 1, 0, 0)  # parked far away
# S2 108-228: asteroid rushes past camera near Saturn
C2a = SAT + Vector((170, 330, 40)); C2b = SAT + Vector((175, 335, 42))
fwd = lookdir(C2a, SAT); right = fwd.cross(Vector((0, 0, 1))).normalized(); up = right.cross(fwd)
shot(108, 228, C2a, C2b, SAT + Vector((0, 0, -5)), C2b + fwd * 60 + right * 3.5 + up * 0.5, 34)
fly(108, 228, C2a + fwd * 220 + right * 24 + up * 10, C2a + fwd * 12 + right * 4.5 + up * 1.2, 40, 0.18, 0.3, col=(0.55, 0.75, 1.0), size=2.2)
# S3 228-348: Mars, asteroid crosses in front
C3 = MARS + Vector((-30, 58, 9)); fwd3 = lookdir(C3, MARS); r3 = fwd3.cross(Vector((0, 0, 1))).normalized(); u3 = r3.cross(fwd3)
shot(228, 348, C3, C3 + Vector((4, -6, 0)), MARS + Vector((6, 0, 0)), MARS + Vector((2, 0, 0)), 40)
fly(228, 348, C3 + fwd3 * 34 + r3 * (-46) + u3 * 6, C3 + fwd3 * 22 + r3 * 34 + u3 * (-3), 22, 0.22, 0.22, col=(0.55, 0.75, 1.0), size=1.0)
# S4 348-468: past the Moon towards Earth
_dme = (Vector((0, 0, 0)) - MOON).normalized(); _sd = _dme.cross(Vector((0, 0, 1))).normalized()
C4 = MOON - _dme * 13 + Vector((0, 0, -3.2)) - _sd * 3.5; fwd4 = lookdir(C4, Vector((0, 0, 0)))
shot(348, 468, C4, C4 + fwd4 * 4, MOON.lerp(Vector((0, 0, 0)), 0.16), MOON.lerp(Vector((0, 0, 0)), 0.22), 30)
r4 = fwd4.cross(Vector((0, 0, 1))).normalized(); u4 = r4.cross(fwd4)
fly(348, 468, C4 - fwd4 * 3 + r4 * 2.5 + u4 * 1.5, C4.lerp(YW * 12, 0.62), 10, 0.22, 0.22, col=(0.55, 0.75, 1.0), size=0.9)
# S5 468-600: atmospheric entry
P_IMP = YW * (R * 1.002)
appr = (YW * 0.35 + EAST * 0.8 + NORTH * 0.5).normalized()
C5a = YW * 20 + EAST * (-9) + NORTH * (-4); C5b = YW * 17.5 + EAST * (-7) + NORTH * (-3)
shot(468, 600, C5a, C5b, YW * 10 + EAST * 2.5 + NORTH * 1.2, YW * 10 + EAST * 0.6, 30)
fly(468, 600, P_IMP + appr * 26, P_IMP + appr * 0.15, 7, 0.8, 9.0, 0.0, 1.0, col=(1.0, 0.45, 0.12), size=0.35, spin=2.0)
# S6 600-744: impact
C6a = YW * 27 + EAST * (-3) + NORTH * (-5); C6b = YW * 31 + EAST * (-4) + NORTH * (-6)
shot(600, 744, C6a, C6b, YW * 9.5, YW * 9.0, 32)
fly(600, 744, SAT + Vector((0, 0, 4000)), SAT + Vector((0, 0, 4001)), 1, 0, 0)
# S7 744-888: dust spreads, orbit pull back
C7a = YW * 31 + EAST * (-5) + NORTH * (-6); C7b = (YW * 0.7 + EAST * 0.7).normalized() * 40 + NORTH * (-4)
shot(744, 888, C7a, C7b, Vector((0, 0, 0)) + YW * 1.0, Vector((0, 0, 0)), 34)
# S8 888-996: dark earth
C8a = C7b; C8b = (YW * 0.4 + EAST * 0.9).normalized() * 44 + NORTH * (-3)
shot(888, 996, C8a, C8b, Vector((0, 0, 0)), Vector((0, 0, 0)), 34)
# S9 996-1104: today, crater marker
C9a = YW * 36 + NORTH * (-4) + EAST * (-2); C9b = YW * 32 + NORTH * (-3.5) + EAST * (-1.5)
shot(996, NF, C9a, C9b, YW * 2.0, YW * 2.2, 32)

# effect keys
for f, v in ((0, 0.0), (599, 0.0), (600, 1.0), (606, 0.55), (640, 0.12), (744, 0.0), (NF - 1, 0.0)): kv(FLASH, f, v)
for f, v in ((0, 0.0), (601, 0.0), (612, 1.0), (700, 0.7), (744, 0.25), (800, 0.0), (NF - 1, 0.0)): kv(RING_I, f, v)
for f, v in ((0, 0.0), (601, 0.0), (744, 0.55), (800, 0.75), (NF - 1, 0.75)): kv(RING_R, f, v)
for f, v in ((0, 0.0), (600, 0.0), (604, 1.0), (744, 0.7), (850, 0.25), (995, 0.15), (996, 0.0), (NF - 1, 0.0)): kv(GLOW, f, v)
for f, v in ((0, 0.0), (640, 0.0), (744, 0.45), (888, 3.4), (995, 3.4), (996, 0.0), (NF - 1, 0.0)): kv(DUST_R, f, v)
for f, v in ((0, 0.0), (640, 0.0), (680, 0.95), (995, 0.97), (996, 0.0), (NF - 1, 0.0)): kv(DUST_D, f, v)
for f, v in ((0, 0.0), (995, 0.0), (996, 1.0), (NF - 1, 1.0)): kv(EARTH_NIGHT, f, v)
for f, v in ((0, 1.0), (800, 1.0), (900, 0.35), (995, 0.3), (996, 1.0), (NF - 1, 1.0)): kv(EARTH_ATM, f, v)
_L4 = (-_dme * 0.75 - _sd * 0.55 + Vector((0, 0, 0.35))).normalized()
for f, d in ((0, SUN), (347, SUN), (348, _L4), (467, _L4), (468, SUN), (NF - 1, SUN)):
    lo.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); lo.keyframe_insert('rotation_euler', frame=f)
for f, v in ((0, 4.2), (820, 4.2), (920, 1.6), (995, 1.4), (996, 4.2), (NF - 1, 4.2)):
    SUNL.energy = v; SUNL.keyframe_insert('energy', frame=f)
cl.rotation_euler = (0, 0, 0); cl.keyframe_insert('rotation_euler', frame=0)
cl.rotation_euler = (0, 0, math.radians(6)); cl.keyframe_insert('rotation_euler', frame=NF - 1)

for ob, rng in ((du, (640, 996)), (fx, (600, 996))):
    for f, h in ((0, True), (rng[0] - 1, True), (rng[0], False), (rng[1] - 1, False), (rng[1], True)):
        ob.hide_render = h; ob.keyframe_insert('hide_render', frame=f)
sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.03
def set_interp(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action: return
    try:
        fcs = ad.action.fcurves
    except AttributeError:
        fcs = [fc for l in ad.action.layers for s in l.strips for cb in s.channelbags for fc in cb.fcurves]
    for fc in fcs:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
for idb in [cam, tgt, ast, trail, cl, SUNL, cd, lo] + [m.node_tree for m in bpy.data.materials]:
    set_interp(idb)

# cut handling: make jumps between shots instant (constant on last frame of a shot)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(D, 'space.blend'))

# ------------------------------------------------------------------ projections for post
from bpy_extras.object_utils import world_to_camera_view
proj = {}
for f in range(0, NF):
    sc.frame_set(f)
    v = world_to_camera_view(sc, cam, YW * R)
    a = world_to_camera_view(sc, cam, ast.matrix_world.translation)
    proj[f] = {'imp': [v.x, 1 - v.y, v.z], 'ast': [a.x, 1 - a.y, a.z]}
json.dump({'shots': SHOTS, 'proj': proj}, open(os.path.join(D, 'proj.json'), 'w'))
print('built', len(SHOTS))
