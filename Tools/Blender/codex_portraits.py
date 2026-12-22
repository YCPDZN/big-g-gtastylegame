"""
The codex portraits.   blender -b -P Tools/Blender/codex_portraits.py -- <project root> <Josiah|Peter|Gareth> <their .blend, from --blend>
"""
import bpy,sys,math
from mathutils import Vector
ROOT, W, B = sys.argv[sys.argv.index("--") + 1:]
R = ROOT + "/Assets/_BigG/"
X = {"Peter": .004, "Gareth": -.006}.get(W, 0)
bpy.ops.wm.open_mainfile(filepath=B); s=bpy.context.scene
C=R+(f'Characters/{W}/{W}_' if W!='Gareth' else 'Characters/Gareth/Suit_')
m=bpy.data.materials.new('m'); m.use_nodes=True; nt=m.node_tree; b=nt.nodes['Principled BSDF']; b.inputs['Roughness'].default_value=.78
t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(C+'BaseColor.png'); nt.links.new(t.outputs[0],b.inputs['Base Color'])
t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(C+'Normal.png'); t.image.colorspace_settings.name='Non-Color'; n=nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(t.outputs[0],n.inputs[1]); nt.links.new(n.outputs[0],b.inputs['Normal'])
for o in bpy.data.objects:
    if o.type=='MESH':
        o.hide_render=o.name!=W
        if o.name==W:
            o.data.materials.clear(); o.data.materials.append(m)
            for k in o.data.shape_keys.key_blocks[1:]: k.value=0
bpy.data.objects[W+'_Rig'].data.pose_position='REST'
w=bpy.data.worlds.new('w'); s.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(.30,.36,.46,1); w.node_tree.nodes['Background'].inputs[1].default_value=.35
def L(at,e,c,sz):
    d=bpy.data.lights.new('l','AREA'); d.energy=e; d.color=c; d.size=sz; o=bpy.data.objects.new('l',d); o.location=at; o.rotation_euler=(Vector((0,0,1.6))-Vector(at)).to_track_quat('-Z','Y').to_euler(); s.collection.objects.link(o)
L((-1.5,-1.7,2.3),62,(1,.88,.74),.9); L((1.7,.9,2.1),75,(.55,.74,1),.7); L((1.4,-1.9,1.5),10,(.8,.88,1),1.2)
bpy.ops.mesh.primitive_plane_add(size=9,location=(0,1.6,1.5),rotation=(math.pi/2,0,0)); g=bpy.data.materials.new('g'); g.use_nodes=True; g.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(.05,.065,.085,1); g.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value=.9; bpy.context.object.data.materials.append(g)
L((.2,1.2,2.6),14,(1,.78,.45),.4)
c=bpy.data.objects.new('c',bpy.data.cameras.new('c')); s.collection.objects.link(c); s.camera=c
p,a=Vector((X-.42,-2.2,1.66)),Vector((X,-.03,1.625)); c.location=p; c.rotation_euler=(a-p).to_track_quat('-Z','Y').to_euler(); c.data.lens=138; c.data.sensor_width=36
s.render.engine='CYCLES'; s.cycles.samples=48; s.cycles.use_denoising=True; s.render.resolution_x=s.render.resolution_y=1024; s.view_settings.view_transform='AgX'; s.view_settings.exposure=.5
s.render.filepath=R+f'UI/Codex_{W}.png'; s.render.image_settings.color_mode='RGB'; bpy.ops.render.render(write_still=True)
