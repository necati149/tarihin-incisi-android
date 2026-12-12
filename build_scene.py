import bpy, numpy as np, math, json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mathutils import Vector

D = os.path.dirname(os.path.abspath(__file__))
B = json.load(open(os.path.join(D, 'bounds.json'))); W, E, S, N = B['W'], B['E'], B['S'], B['N']
KX = 111.32 * math.cos(math.radians(37.75))  # km per deg lon
KY = 111.0
EXAG = 4.0           # vertical exaggeration
FPS = 24
import timemap
NF = int(round(timemap.DUR * FPS))
T = lambda sec: int(round(timemap.new(sec) * FPS))
LAKE = 1012.0

def lonlat(lon, lat):
    return ((lon - W) * KX, (lat - S) * KY)

def zof(m):
    return (m - 1000.0) / 1000.0 * EXAG

PLACES = {
    'Konya': (32.485, 37.871), 'Çumra': (32.774, 37.573), 'Karapınar': (33.55, 37.715),
    'Ereğli': (34.05, 37.513), 'Çatalhöyük': (32.828, 37.667), 'Hasan Dağı': (34.165, 38.128),
    'Tuz Gölü': (33.42, 38.72), 'Beyşehir Gölü': (31.53, 37.68),
}

# ---------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 0, NF - 1

# ---------------------------------------------------------------- terrain mesh
dem = np.load(os.path.join(D, 'dem_f.npy'))
step = int(os.environ.get('GRID_STEP', '1'))
dem = dem[::step, ::step]
H, Wd = dem.shape
P = int(os.environ.get('PAD', '700'))
dem = np.pad(dem, P, mode='symmetric')
iy = np.arange(-P, H + P); ix = np.arange(-P, Wd + P)
xs = (ix + 0.5) / Wd * (E - W) * KX
ys = (1 - (iy + 0.5) / H) * (N - S) * KY
X, Y = np.meshgrid(xs, ys)
UC = (ix + 0.5) / Wd; VC = 1 - (iy + 0.5) / H
H0, W0 = H, Wd
H, Wd = dem.shape
Z = zof(np.maximum(dem, -60))
verts = np.stack([X, Y, Z], -1).reshape(-1, 3).astype(np.float32)
ii = np.arange(H * Wd).reshape(H, Wd)
a = ii[:-1, :-1].ravel(); b = ii[:-1, 1:].ravel(); c = ii[1:, 1:].ravel(); d = ii[1:, :-1].ravel()
quads = np.stack([d, c, b, a], -1).astype(np.int32)
me = bpy.data.meshes.new('terrain')
me.vertices.add(len(verts)); me.vertices.foreach_set('co', verts.ravel())
nq = len(quads)
me.loops.add(nq * 4); me.loops.foreach_set('vertex_index', quads.ravel())
me.polygons.add(nq)
me.polygons.foreach_set('loop_start', np.arange(0, nq * 4, 4, dtype=np.int32))
me.polygons.foreach_set('loop_total', np.full(nq, 4, np.int32))
me.update(); me.validate()
uv = me.uv_layers.new(name='UV')
UU, VV = np.meshgrid(UC, VC); U = UU.ravel(); V = VV.ravel()
uvv = np.stack([U, V], -1)[quads.ravel()].astype(np.float32)
uv.data.foreach_set('uv', uvv.ravel())
me.polygons.foreach_set('use_smooth', np.ones(nq, bool))
terrain = bpy.data.objects.new('terrain', me)
sc.collection.objects.link(terrain)

def img(name, cs):
    im = bpy.data.images.load(os.path.join(D, name))
    im.colorspace_settings.name = cs
    return im

IM_SAT = img('sat_f.png', 'sRGB')
IM_H = img('height16.png', 'Non-Color')
IM_M = img('mask.png', 'Non-Color')
IM_BLUR = img('sat_blur.png', 'sRGB')

# ---------------------------------------------------------------- control values (animated)
ctrl = bpy.data.objects.new('ctrl', None); sc.collection.objects.link(ctrl)
for k in ('past', 'outline', 'snow'):
    ctrl[k] = 0.0

def driver_value(nt, prop, loc):
    n = nt.nodes.new('ShaderNodeValue'); n.location = loc
    fc = n.outputs[0].driver_add('default_value')
    dv = fc.driver; dv.type = 'AVERAGE'
    v = dv.variables.new(); v.type = 'SINGLE_PROP'
    v.targets[0].id = ctrl; v.targets[0].data_path = f'["{prop}"]'
    return n.outputs[0]

def node(nt, t, loc=(0, 0), **kw):
    n = nt.nodes.new(t); n.location = loc
    for k, v in kw.items(): setattr(n, k, v)
    return n

def math_(nt, op, a, b=None, loc=(0, 0), clamp=False):
    n = node(nt, 'ShaderNodeMath', loc, operation=op, use_clamp=clamp)
    for i, x in enumerate((a, b)):
        if x is None: continue
        if isinstance(x, (int, float)): n.inputs[i].default_value = x
        else: nt.links.new(x, n.inputs[i])
    return n.outputs[0]

def mix(nt, fac, A, B, loc=(0, 0), blend='MIX'):
    n = node(nt, 'ShaderNodeMix', loc, data_type='RGBA', blend_type=blend)
    for sock, x in ((0, fac), (6, A), (7, B)):
        if isinstance(x, (int, float)): n.inputs[sock].default_value = x
        elif isinstance(x, tuple): n.inputs[sock].default_value = x
        else: nt.links.new(x, n.inputs[sock])
    return n.outputs[2]

def maprange(nt, v, a, b, c=0.0, d=1.0, smooth=True, loc=(0, 0)):
    n = node(nt, 'ShaderNodeMapRange', loc, interpolation_type='SMOOTHSTEP' if smooth else 'LINEAR')
    nt.links.new(v, n.inputs[0])
    n.inputs[1].default_value, n.inputs[2].default_value = a, b
    n.inputs[3].default_value, n.inputs[4].default_value = c, d
    return n.outputs[0]

HAZE = (0.70, 0.78, 0.88, 1)

def haze(nt, col, loc=(0, 0)):
    cam = node(nt, 'ShaderNodeCameraData', (loc[0] - 400, loc[1] - 200))
    f = maprange(nt, cam.outputs['View Distance'], 300, 780, 0.0, 1.0, loc=(loc[0] - 200, loc[1] - 200))
    return mix(nt, f, col, HAZE, loc)

# ---------------------------------------------------------------- terrain material
mt = bpy.data.materials.new('terrain'); nt = mt.node_tree
for n in list(nt.nodes): nt.nodes.remove(n)
out = node(nt, 'ShaderNodeOutputMaterial', (1600, 0))
bsdf = node(nt, 'ShaderNodeBsdfPrincipled', (1300, 0))
bsdf.inputs['Roughness'].default_value = 0.95
uvn = node(nt, 'ShaderNodeUVMap', (-1400, 0), uv_map='UV')
tsat = node(nt, 'ShaderNodeTexImage', (-1200, 200), image=IM_SAT, interpolation='Cubic', extension='MIRROR')
th = node(nt, 'ShaderNodeTexImage', (-1200, -200), image=IM_H, extension='MIRROR')
tm = node(nt, 'ShaderNodeTexImage', (-1200, -500), image=IM_M, extension='CLIP')
for t in (tsat, th, tm): nt.links.new(uvn.outputs[0], t.inputs[0])
hm = math_(nt, 'SUBTRACT', math_(nt, 'MULTIPLY', th.outputs[0], 4100.0, (-1050, -200)), 100.0, (-950, -200))
sepm = node(nt, 'ShaderNodeSeparateColor', (-950, -500)); nt.links.new(tm.outputs[0], sepm.inputs[0])
# grade satellite
hs = node(nt, 'ShaderNodeHueSaturation', (-950, 250)); nt.links.new(tsat.outputs[0], hs.inputs['Color'])
hs.inputs['Saturation'].default_value = 0.92; hs.inputs['Value'].default_value = 0.9
bc = node(nt, 'ShaderNodeBrightContrast', (-750, 250)); nt.links.new(hs.outputs[0], bc.inputs[0])
bc.inputs['Contrast'].default_value = 0.12
modern = bc.outputs[0]
# ice-age look: fields gone -> desaturated steppe, a bit greener/cooler
tblur = node(nt, 'ShaderNodeTexImage', (-1200, 0), image=IM_BLUR, interpolation='Linear', extension='MIRROR'); nt.links.new(uvn.outputs[0], tblur.inputs[0])
bmix = mix(nt, 0.55, tsat.outputs[0], tblur.outputs[0], (-1050, 0))
hs2 = node(nt, 'ShaderNodeHueSaturation', (-950, 0)); nt.links.new(bmix, hs2.inputs['Color'])
hs2.inputs['Saturation'].default_value = 0.8; hs2.inputs['Value'].default_value = 0.85
steppe = mix(nt, 0.3, hs2.outputs[0], (0.78, 0.80, 0.55, 1), (-550, 0), blend='MULTIPLY')
steppe = mix(nt, 0.5, hs2.outputs[0], steppe, (-400, 0))
past = driver_value(nt, 'past', (-750, -150))
col = mix(nt, past, modern, steppe, (-200, 150))
# snow on high peaks during the glacial
noise = node(nt, 'ShaderNodeTexNoise', (-950, -750)); noise.inputs['Scale'].default_value = 60
nt.links.new(uvn.outputs[0], noise.inputs['Vector'])
hn = math_(nt, 'ADD', hm, math_(nt, 'MULTIPLY', noise.outputs[0], 500.0, (-750, -750)), (-600, -400))
snowline = maprange(nt, hn, 2450, 2750, loc=(-450, -400))
snowv = driver_value(nt, 'snow', (-450, -600))
snowf = math_(nt, 'MULTIPLY', snowline, snowv, (-250, -400))
col = mix(nt, snowf, col, (0.92, 0.94, 0.98, 1), (0, 100))
# ancient shoreline outline
outl = driver_value(nt, 'outline', (-250, -700))
of = math_(nt, 'MULTIPLY', sepm.outputs['Green'], outl, (0, -600))
col = mix(nt, math_(nt, 'MULTIPLY', of, 0.85, (150, -600)), col, (0.15, 0.85, 1.0, 1), (250, 100))
col = haze(nt, col, (900, 100))
nt.links.new(col, bsdf.inputs['Base Color'])
em = math_(nt, 'MULTIPLY', of, 2.5, (900, -300))
nt.links.new(col, bsdf.inputs['Emission Color'])
nt.links.new(em, bsdf.inputs['Emission Strength'])
tb = node(nt, 'ShaderNodeBump', (1100, -400)); tb.inputs['Strength'].default_value = 0.6; tb.inputs['Distance'].default_value = EXAG / 1000.0
nt.links.new(hm, tb.inputs['Height']); nt.links.new(tb.outputs[0], bsdf.inputs['Normal'])
nt.links.new(bsdf.outputs[0], out.inputs[0])
terrain.data.materials.append(mt)

# ---------------------------------------------------------------- water
mx, my = (E - W) * KX, (N - S) * KY
bpy.ops.mesh.primitive_plane_add(size=1)
water = bpy.context.object; water.name = 'water'
water.scale = (mx, my, 1); water.location = (mx / 2, my / 2, zof(970))
uvw = water.data.uv_layers[0]
# plane primitive UV already 0..1 matching extents
mw = bpy.data.materials.new('water'); nt = mw.node_tree
for n in list(nt.nodes): nt.nodes.remove(n)
out = node(nt, 'ShaderNodeOutputMaterial', (1600, 0))
uvn = node(nt, 'ShaderNodeUVMap', (-1400, 0))
th = node(nt, 'ShaderNodeTexImage', (-1200, -200), image=IM_H, extension='MIRROR')
tm = node(nt, 'ShaderNodeTexImage', (-1200, -500), image=IM_M, extension='CLIP')
for t in (th, tm): nt.links.new(uvn.outputs[0], t.inputs[0])
hm = math_(nt, 'SUBTRACT', math_(nt, 'MULTIPLY', th.outputs[0], 4100.0, (-1050, -200)), 100.0, (-950, -200))
geo = node(nt, 'ShaderNodeNewGeometry', (-1200, 300))
sep = node(nt, 'ShaderNodeSeparateXYZ', (-1000, 300)); nt.links.new(geo.outputs['Position'], sep.inputs[0])
lvl = math_(nt, 'ADD', math_(nt, 'MULTIPLY', sep.outputs[2], 1000.0 / EXAG, (-850, 300)), 1000.0, (-700, 300))
depth = math_(nt, 'SUBTRACT', lvl, hm, (-550, 100))
sepm = node(nt, 'ShaderNodeSeparateColor', (-950, -500)); nt.links.new(tm.outputs[0], sepm.inputs[0])
alpha = math_(nt, 'MULTIPLY', maprange(nt, depth, 0.0, 1.2, loc=(-350, 0)), sepm.outputs['Red'], (-150, 0))
dc = maprange(nt, depth, 0.5, 14.0, loc=(-350, 250))
wcol = mix(nt, dc, (0.30, 0.66, 0.70, 1), (0.03, 0.20, 0.42, 1), (-150, 250))
wcol = haze(nt, wcol, (300, 250))
bs = node(nt, 'ShaderNodeBsdfPrincipled', (800, 200))
nt.links.new(wcol, bs.inputs['Base Color'])
bs.inputs['Roughness'].default_value = 0.12
bs.inputs['IOR'].default_value = 1.33
wn = node(nt, 'ShaderNodeTexNoise', (300, -200)); wn.inputs['Scale'].default_value = 900.0; wn.inputs['Detail'].default_value = 4
nt.links.new(uvn.outputs[0], wn.inputs['Vector'])
bump = node(nt, 'ShaderNodeBump', (550, -200)); bump.inputs['Strength'].default_value = 0.08
nt.links.new(wn.outputs[0], bump.inputs['Height']); nt.links.new(bump.outputs[0], bs.inputs['Normal'])
tr = node(nt, 'ShaderNodeBsdfTransparent', (800, -200))
ms = node(nt, 'ShaderNodeMixShader', (1300, 0))
nt.links.new(alpha, ms.inputs[0]); nt.links.new(tr.outputs[0], ms.inputs[1]); nt.links.new(bs.outputs[0], ms.inputs[2])
nt.links.new(ms.outputs[0], out.inputs[0])
water.data.materials.append(mw)

# ---------------------------------------------------------------- light & world
sun_d = bpy.data.lights.new('sun', 'SUN'); sun_d.energy = 3.6; sun_d.angle = math.radians(2)
sun_d.color = (1.0, 0.96, 0.9)
sun = bpy.data.objects.new('sun', sun_d); sc.collection.objects.link(sun)
sun.rotation_euler = (math.radians(55), 0, math.radians(-140))
wd = bpy.data.worlds.new('world'); sc.world = wd
wn_ = wd.node_tree
bg = wn_.nodes['Background']
grad_tc = wn_.nodes.new('ShaderNodeTexCoord'); sepw = wn_.nodes.new('ShaderNodeSeparateXYZ')
nrm = wn_.nodes.new('ShaderNodeVectorMath'); nrm.operation = 'NORMALIZE'
wn_.links.new(grad_tc.outputs['Generated'], nrm.inputs[0]); wn_.links.new(nrm.outputs[0], sepw.inputs[0])
ramp = wn_.nodes.new('ShaderNodeValToRGB')
wn_.links.new(sepw.outputs[2], ramp.inputs[0])
ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = HAZE
ramp.color_ramp.elements[1].position = 0.35; ramp.color_ramp.elements[1].color = (0.25, 0.45, 0.78, 1)
wn_.links.new(ramp.outputs[0], bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0

# ---------------------------------------------------------------- camera
cd = bpy.data.cameras.new('cam'); cd.lens = 30; cd.sensor_fit = 'AUTO'; cd.sensor_width = 36
cd.clip_start = 0.5; cd.clip_end = 3000
cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
tgt = bpy.data.objects.new('tgt', None); sc.collection.objects.link(tgt)
c = cam.constraints.new('TRACK_TO'); c.target = tgt; c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'

# shots: frame, target(x,y), dist, azimuth deg (0 = from south), elevation deg
def LL(lon, lat): return lonlat(lon, lat)
SHOTS = [
    (T(0),  LL(33.05, 37.60), 265, -5, 78),
    (T(5),  LL(33.05, 37.62), 280, -14, 72),
    (T(13), LL(33.05, 37.66), 265, -40, 62),
    (T(17), LL(33.08, 37.66), 250, -50, 58),
    (T(29), LL(33.12, 37.68), 235, -64, 56),
    (T(38), LL(32.80, 37.74), 195, -84, 55),
    (T(48), LL(33.08, 37.68), 240, -60, 57),
    (T(53), LL(32.88, 37.68), 175, -46, 56),
    (T(57), LL(33.00, 37.66), 265, -28, 64),
    (NF - 1, LL(33.05, 37.64), 285, -18, 70),
]

def smooth(t): return t * t * (3 - 2 * t)

def cam_at(f):
    for (f0, t0, d0, a0, e0), (f1, t1, d1, a1, e1) in zip(SHOTS, SHOTS[1:]):
        if f0 <= f <= f1:
            u = smooth((f - f0) / (f1 - f0))
            L = lambda p, q: p + (q - p) * u
            t = (L(t0[0], t1[0]), L(t0[1], t1[1])); d = math.exp(L(math.log(d0), math.log(d1)))
            az = math.radians(L(a0, a1)); el = math.radians(L(e0, e1))
            break
    pos = (t[0] + d * math.cos(el) * math.sin(az), t[1] - d * math.cos(el) * math.cos(az), d * math.sin(el))
    return pos, (t[0], t[1], 0.3)

def key_prop(obj, prop, keys):
    for f, v in keys:
        obj[prop] = v; obj.keyframe_insert(f'["{prop}"]', frame=f)

for f in range(NF):
    p, t = cam_at(f)
    cam.location = p; cam.keyframe_insert('location', frame=f)
    tgt.location = t; tgt.keyframe_insert('location', frame=f)

# lake level (metres) keys -> water z
LEVEL = [(0, 960), (T(16.9), 960), (T(17), 986), (T(29), LAKE), (T(38), LAKE), (T(48), 993), (T(53), 980), (NF - 1, 960)]
for f, m in LEVEL:
    water.location.z = zof(m); water.keyframe_insert('location', index=2, frame=f)
key_prop(ctrl, 'past', [(0, 0), (T(13), 0), (T(17), 1), (T(38), 1), (T(48), 0.55), (T(53), 0.45), (T(57), 0), (NF - 1, 0)])
key_prop(ctrl, 'snow', [(0, 0), (T(13.3), 0), (T(17.3), 1), (T(38), 1), (T(46), 0), (NF - 1, 0)])
key_prop(ctrl, 'outline', [(0, 0), (T(53.5), 0), (T(56.5), 1), (NF - 1, 1)])
for obj in (ctrl, water):
    if obj.animation_data and obj.animation_data.action:
        pass

# ---------------------------------------------------------------- render
r = sc.render
r.engine = 'CYCLES'
cy = sc.cycles
cy.device = 'CPU'
cy.samples = int(os.environ.get('SAMPLES', '4'))
cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.03
cy.use_denoising = True
cy.max_bounces = 3; cy.diffuse_bounces = 1; cy.glossy_bounces = 1; cy.transparent_max_bounces = 4; cy.transmission_bounces = 1
r.resolution_x, r.resolution_y = 1080, 1920
sc.view_settings.exposure = -0.15
r.resolution_percentage = int(os.environ.get('PCT', '100'))
r.image_settings.file_format = 'PNG'
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
r.use_persistent_data = True

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(D, 'konya.blend'))

# ---------------------------------------------------------------- export label screen positions
from bpy_extras.object_utils import world_to_camera_view
dg = bpy.context.evaluated_depsgraph_get()
labels = {}
for f in range(NF):
    sc.frame_set(f)
    fr = {}
    for name, (lon, lat) in PLACES.items():
        x, y = lonlat(lon, lat)
        r_ = P + min(H0 - 1, max(0, int((N - lat) / (N - S) * (H0 - 1))))
        c_ = P + min(W0 - 1, max(0, int((lon - W) / (E - W) * (W0 - 1))))
        z = Z[r_, c_]
        v = world_to_camera_view(sc, cam, Vector((x, y, z)))
        fr[name] = [v.x, 1 - v.y, v.z]
    labels[f] = fr
json.dump(labels, open(os.path.join(D, 'labels.json'), 'w'))
print('built', H, Wd)
