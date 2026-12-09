"""Render the actual clipped STEP geometry in a near-side studio view."""
from pathlib import Path
import sys
import json

import bpy
import numpy as np
from mathutils import Vector

work = Path(sys.argv[sys.argv.index('--') + 1])
settings = json.loads((work / 'scene.json').read_text())
scene = bpy.context.scene

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

def rgb(text):
    hex_color=text.lstrip("#")
    v=[int(hex_color[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(c/12.92 if c<.04045 else ((c+.055)/1.055)**2.4 for c in v)+(1,)

def material(name, color, roughness, metallic=0, transmission=0, grain=None):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    mat.diffuse_color=rgb(color)
    nodes=mat.node_tree.nodes
    links=mat.node_tree.links
    bsdf=next(node for node in nodes if node.type=="BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value=rgb(color)
    bsdf.inputs["Metallic"].default_value=metallic
    bsdf.inputs["Roughness"].default_value=roughness
    bsdf.inputs["Transmission Weight"].default_value=transmission
    if metallic>0.45 and bsdf.inputs.get("Anisotropic IOR Level"):
        bsdf.inputs["Anisotropic IOR Level"].default_value=.23
    if grain:
        scale, distance, strength=grain
        geometry=nodes.new("ShaderNodeNewGeometry")
        mapping=nodes.new("ShaderNodeVectorMath")
        mapping.operation="MULTIPLY"
        mapping.inputs[1].default_value=scale
        links.new(geometry.outputs["Position"],mapping.inputs[0])
        noise=nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value=1
        noise.inputs["Detail"].default_value=2
        noise.inputs["Roughness"].default_value=.60
        links.new(mapping.outputs["Vector"],noise.inputs["Vector"])
        bump=nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value=strength
        bump.inputs["Distance"].default_value=distance
        links.new(noise.outputs["Fac"],bump.inputs["Height"])
        links.new(bump.outputs["Normal"],bsdf.inputs["Normal"])
        variation=nodes.new("ShaderNodeMapRange")
        variation.inputs["To Min"].default_value=max(.08,roughness-.08)
        variation.inputs["To Max"].default_value=min(.91,roughness+.08)
        links.new(noise.outputs["Fac"],variation.inputs["Value"])
        links.new(variation.outputs["Result"],bsdf.inputs["Roughness"])
    return mat

brushed=((49000,950,43000),.000009,.22)
milling=((2000,1900,52000),.000010,.24)
plastic=((8800,8800,8800),.000008,.16)
laminate=((6000,5500,6500),.000007,.14)

materials={
    "upper": (
        material("Anodized upper housing","343b46",.31,.78,grain=brushed),
        material("Machined upper section","a6b0b9",.37,.74,grain=milling),
    ),
    "base": (
        material("Dark satin base","505660",.38,.71,grain=brushed),
        material("Machined base section","858e99",.43,.71,grain=milling),
    ),
    "cap": (
        material("Ivory POM-C keycap","e6dcc9",.37,grain=plastic),
        material("Exposed keycap material","d5cbb7",.51,grain=plastic),
    ),
    "switch": (
        material("Tinted switch housing","cc8b50",.29,0,.32,grain=plastic),
        material("Exposed switch housing","ba733c",.4,0,.08,grain=plastic),
    ),
    "stem": (
        material("Teal slider","3d7275",.36,grain=plastic),
        material("Exposed slider","6a9996",.43,grain=plastic),
    ),
    "guide": (
        material("Clear amber guide","b1774d",.32,0,.3,grain=plastic),
        material("Amber guide section","9a693f",.41,grain=plastic),
    ),
    "upper_film": (
        material("Front electrical insulation film","b88526",.38),
        material("Front film section","d4a43d",.43),
    ),
    "lower_film": (
        material("Back electrical insulation film","3e8295",.38),
        material("Back film section","64acbf",.43),
    ),
    "pcb": (
        material("Sage solder mask","265646",.32,grain=laminate),
        material("Glass epoxy board edge","a99f6e",.54,grain=laminate),
    ),
    "copper": (
        material("Contact bronze","a97137",.25,.83),
        material("Exposed bronze","c68446",.32,.8),
    ),
    "steel": (
        material("Stamped receptacle shell","a8b2b5",.27,.84,grain=brushed),
        material("Exposed connector metal","adb8c2",.34,.78,grain=milling),
    ),
    "led": (
        material("Amber diode package","dc9d39",.25,0,.23),
        material("Amber diode section","db913b",.35),
    ),
    "passive": (
        material("Ceramic packages","aeb0a3",.27,grain=plastic),
        material("Ceramic section","c2bfb1",.32),
    ),
    "black": (
        material("Dark electronic encapsulant","252831",.42,grain=plastic),
        material("Package section","404550",.48),
    ),
}

# Use the keyboard's own 1:1 artwork for the ink on the retained cap tops.
cap_surface=materials["cap"][0]
nodes=cap_surface.node_tree.nodes
links=cap_surface.node_tree.links
bsdf=next(node for node in nodes if node.type=="BSDF_PRINCIPLED")
geom=nodes.new("ShaderNodeNewGeometry")
offset=nodes.new("ShaderNodeVectorMath")
offset.operation="SUBTRACT"
offset.inputs[1].default_value=(*settings["uv_origin_m"], 0)
links.new(geom.outputs["Position"],offset.inputs[0])
scale=nodes.new("ShaderNodeVectorMath")
scale.operation="MULTIPLY"
scale.inputs[1].default_value=(1 / settings["uv_size_m"][0], 1 / settings["uv_size_m"][1], 0)
links.new(offset.outputs["Vector"],scale.inputs[0])
legend=nodes.new("ShaderNodeTexImage")
legend.image=bpy.data.images.load(str(work/"key-legends.png"))
legend.extension="CLIP"
links.new(scale.outputs["Vector"],legend.inputs["Vector"])
up=nodes.new("ShaderNodeVectorMath")
up.operation="DOT_PRODUCT"
up.inputs[1].default_value=(0,0,1)
links.new(geom.outputs["Normal"],up.inputs[0])
is_top=nodes.new("ShaderNodeMath")
is_top.operation="GREATER_THAN"
is_top.inputs[1].default_value=.999
links.new(up.outputs["Value"],is_top.inputs[0])
ink_opacity=nodes.new("ShaderNodeMath")
ink_opacity.operation="MULTIPLY"
links.new(is_top.outputs[0],ink_opacity.inputs[0])
links.new(legend.outputs["Alpha"],ink_opacity.inputs[1])
ink_mix=nodes.new("ShaderNodeMixRGB")
ink_mix.inputs[1].default_value=rgb("e6dcc9")
links.new(ink_opacity.outputs[0],ink_mix.inputs[0])
links.new(legend.outputs["Color"],ink_mix.inputs[2])
links.new(ink_mix.outputs[0],bsdf.inputs["Base Color"])

source = np.load(work / "clipped-assembly.npz")
bounds = []
for key, pair in materials.items():
    if key+"_vertices" not in source:
        continue
    points=source[key+"_vertices"]
    faces=source[key+"_triangles"]
    clipped=source[key+"_cut"]
    smooth=source[key+"_smooth"]
    mesh=bpy.data.meshes.new(key)
    mesh.from_pydata(points.tolist(),[],faces.tolist())
    mesh.update()
    for mat in pair:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index",clipped.astype(np.int32))
    mesh.polygons.foreach_set("use_smooth",smooth)
    obj=bpy.data.objects.new(key,mesh)
    scene.collection.objects.link(obj)
    bounds.append(points)

points=np.concatenate(bounds)

bpy.ops.mesh.primitive_plane_add(size=4,location=(.074,.050,-.00008))
floor=bpy.context.object
floor.name="Neutral studio surface"
floor.data.materials.append(material("Warm grey backdrop","b8bec3",.75))

def area(name,location,target,power,size,color,shape="DISK",size_y=None):
    data=bpy.data.lights.new(name,"AREA")
    data.energy=power
    data.shape=shape
    data.size=size
    if size_y is not None:
        data.size_y=size_y
    data.color=color
    light=bpy.data.objects.new(name,data)
    scene.collection.objects.link(light)
    light.location=location
    light.rotation_euler=(Vector(target)-light.location).to_track_quat("-Z","Y").to_euler()

area("Large softbox",(.285,-.070,.130),(.093,.050,.006),.61,.195,(1.0,.91,.81))
area("Cool rear fill",(.235,.184,.107),(.090,.054,.005),.28,.158,(.83,.91,1.0))
area("Overhead strip",(.039,.142,.124),(.083,.046,.006),.66,.185,(1.0,.96,.88),"RECTANGLE",.058)
area("Low lateral fill",(.284,.040,.043),(.141,.049,.006),.12,.13,(.94,.97,1.0),"RECTANGLE",.045)

if scene.world is None:
    scene.world=bpy.data.worlds.new("Studio")
scene.world.use_nodes=True
background=scene.world.node_tree.nodes.get("Background")
background.inputs["Color"].default_value=rgb("d5e1ee")
background.inputs["Strength"].default_value=.22

resx,resy=(2400,892)
scene.render.resolution_x=resx
scene.render.resolution_y=resy
scene.render.resolution_percentage=100
camera_data=bpy.data.cameras.new("Near-side orthographic")
camera_data.type="ORTHO"
camera_data.clip_start=.001
camera_data.clip_end=6
camera=bpy.data.objects.new("Near-side orthographic",camera_data)
scene.collection.objects.link(camera)
toward_camera=Vector((1.0,.114,.071)).normalized()
right=(-toward_camera).cross(Vector((0,0,1))).normalized()
up=right.cross(-toward_camera).normalized()
horizontal=points@np.array(right)
vertical=points@np.array(up)
depth=points@np.array(toward_camera)
center=right*float((horizontal.min()+horizontal.max())/2) + up*float((vertical.min()+vertical.max())/2-.0017) + toward_camera*float((depth.min()+depth.max())/2)
camera.location=center+toward_camera*.54
camera.rotation_euler=(center-camera.location).to_track_quat("-Z","Y").to_euler()
camera_data.ortho_scale=float(max((horizontal.max()-horizontal.min())*1.095,
                                 (vertical.max()-vertical.min())*(resx/resy)*1.12))
scene.camera=camera

scene.render.engine="CYCLES"
scene.cycles.device="CPU"
scene.cycles.samples=104
scene.cycles.use_adaptive_sampling=True
scene.cycles.adaptive_threshold=.019
scene.cycles.use_denoising=False
scene.cycles.max_bounces=7
scene.cycles.transmission_bounces=6
scene.render.threads_mode="FIXED"
scene.render.threads=settings["threads"]
scene.view_settings.view_transform="AgX"
scene.view_settings.look="AgX - Medium High Contrast"
scene.view_settings.exposure=-.39
scene.render.image_settings.file_format="PNG"
scene.render.image_settings.color_mode="RGB"
scene.render.film_transparent=False
scene.render.filepath=settings["output"]

print("Camera",list(camera.location),"scale",camera_data.ortho_scale,flush=True)
bpy.ops.render.render(write_still=True)
