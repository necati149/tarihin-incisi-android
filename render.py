import bpy, sys, os, time
D=os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.join(D,'konya.blend'))
sc=bpy.context.scene
args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
outdir=args[0]; frames=[int(x) for x in args[1].split(',')] if ',' in args[1] or args[1].isdigit() else list(range(*map(int,args[1].split(':'))))
if len(args)>2: frames=frames[int(args[2])::int(args[3])]
sc.render.resolution_percentage=int(os.environ.get('PCT','100'))
if os.environ.get('NOEMIT'):
    nt=bpy.data.materials['terrain'].node_tree
    for n in nt.nodes:
        if n.type=='BSDF_PRINCIPLED':
            for l in list(n.inputs['Emission Strength'].links): nt.links.remove(l)
            n.inputs['Emission Strength'].default_value=0.0
if 'THREADS' in os.environ:
    sc.render.threads_mode='FIXED'; sc.render.threads=int(os.environ['THREADS'])
if 'SAMPLES' in os.environ: sc.cycles.samples=int(os.environ['SAMPLES'])
os.makedirs(outdir,exist_ok=True)
for f in frames:
    p=os.path.join(outdir,'%04d.png'%f)
    if os.path.exists(p): continue
    t=time.time(); sc.frame_set(f); sc.render.filepath=p
    bpy.ops.render.render(write_still=True)
    print('frame',f,'%.1fs'%(time.time()-t),flush=True)
