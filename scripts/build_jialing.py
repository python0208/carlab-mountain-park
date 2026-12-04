"""Blender entry point for the authored Jialing Bend art layer."""
from pathlib import Path
import argparse
import json
import math
import sys
import time

import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build_blender as base
from jialing_geometry import distance_landscape,district,solid
from jialing_materials import UV_METRES,textures
from park.world import CHUNKS,SOLIDS,art_contract_sha256,ground

ASSET_ROOT=ROOT/"assets-source/jialing"
DETAIL=("Shoulder herb","Gusset bolt","Ceramic solar fin","Raked roof standing seam","Clerestory pane",
        "Drain stain","Low-voltage task lamp","Glazing transom","Trail grasses","Forking branch",
        "Canopy drainage line","Sheet metal seam","Roller shutter corrugation","Drain slot grate")
SHOTS={
    "01-overview":dict(eye=(-31,-85,68),look=(2,6,2),lens=32,car=None),
    "02-player":dict(eye=(-40.87,-22.36,.83),look=(-34.45,-23.14,.55),lens=30,car=(-39.7,-23.05,0)),
    "03-road":dict(eye=(-26.75,-14.13,.55),look=(-17.25,-11.88,1.21),lens=33,car=(-25.7,-13.88,.035)),
    "04-red-span":dict(eye=(30.65,-6.45,2.14),look=(33.45,.75,1.35),lens=34,car=(32.83,-3.27,math.pi/2)),
    "05-ridge-to-river":dict(eye=(-23.65,18.46,5.25),look=(8.7,8.5,1.70),lens=33,car=None),
    "06-material":dict(eye=(34.74,-2.52,1.72),look=(34.10,-.85,1.44),lens=53,car=None),
}

REVIEW_CAMERAS={
    "01-overview":dict(eye=(-35,-100,86),look=(3,3,2),lens=36),
    "02-player":dict(eye=(-41.2,-21.7,1.02),look=(-38.4,-26.05,.61),lens=33,car=(-39.25,-23.32,-.15)),
    "03-road":dict(eye=(-27.50,-14.19,.64),look=(-17.0,-11.88,.82),lens=34),
    "04-red-span":dict(eye=(30.30,-6.7,2.24),look=(33.7,.82,1.27),lens=35),
    "05-ridge-to-river":dict(eye=(-15.7,19.0,4.67),look=(17,4.3,2.1),lens=39),
}

DETAIL_REVIEW_CAMERAS={
    "02-player":dict(eye=(-41.7,-21.3,.90),look=(-38.55,-25.05,.28),lens=33,car=(-39.22,-23.32,-.15)),
    "06-material":dict(eye=(34.85,-2.58,1.65),look=(34.08,-1.04,1.28),lens=48),
}

FINAL_REVIEW_CAMERAS={
    "05-ridge-to-river":dict(eye=(-24.7,19.0,6.53),look=(-5.7,8.5,2.40),lens=37),
}

VALLEY_REVIEW_CAMERAS={
    "01-overview":dict(eye=(-43,-101,87),look=(5,11,4),lens=34),
    "05-ridge-to-river":dict(eye=(-11.1,17.7,4.82),look=(15.4,5.5,1.52),lens=37),
}


def object_world_uv(obj):
    geometry=obj.data
    if geometry.uv_layers:
        return
    layer=geometry.uv_layers.new(name="UV_Metre")
    transformed=[obj.matrix_world@vertex.co for vertex in geometry.vertices]
    rotation=obj.matrix_world.to_3x3()
    for poly in geometry.polygons:
        normal=rotation@poly.normal
        axis=max(range(3),key=lambda k:abs(normal[k]))
        uv_axes=((1,2),(0,2),(0,1))[axis]
        item=geometry.materials[poly.material_index]
        name=item.name.removeprefix("JA / ") if item else ""
        scale=UV_METRES.get(name,2.5)
        for li in poly.loop_indices:
            position=transformed[geometry.loops[li].vertex_index]
            layer.uv[li].vector=(position[uv_axes[0]]/scale,position[uv_axes[1]]/scale)


def light(name,xyz,target,energy,color,shadow=False):
    data=bpy.data.lights.new(name,"SUN")
    data.energy=energy
    data.color=color
    data.angle=math.radians(11)
    data.use_shadow=shadow
    model=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(model)
    model.location=xyz
    model.rotation_euler=(Vector(target)-model.location).to_track_quat("-Z","Y").to_euler()


def lighting(pass_index):
    scene=bpy.context.scene
    scene.world=bpy.data.worlds.new("Soft summer sky")
    scene.world.use_nodes=True
    nodes=scene.world.node_tree.nodes
    background=nodes.get("Background")
    background.inputs["Color"].default_value=(.36,.52,.60,1.)
    if pass_index>=1:
        links=scene.world.node_tree.links
        coordinate=nodes.new("ShaderNodeTexCoord")
        direction=nodes.new("ShaderNodeSeparateXYZ")
        invert=nodes.new("ShaderNodeMath")
        invert.operation="MULTIPLY"
        invert.inputs[1].default_value=-1
        sr=nodes.new("ShaderNodeValToRGB")
        sr.color_ramp.elements[0].color=(.59,.66,.64,1)
        sr.color_ramp.elements[0].position=.02
        sr.color_ramp.elements[1].color=(.183,.334,.47,1)
        sr.color_ramp.elements[1].position=.60
        links.new(coordinate.outputs["Normal"],direction.inputs[0])
        links.new(direction.outputs["Z"],invert.inputs[0])
        links.new(invert.outputs[0],sr.inputs[0])
        links.new(sr.outputs[0],background.inputs["Color"])
        if pass_index>=3:
            natural_sky=nodes.new("ShaderNodeTexSky")
            natural_sky.sky_type="MULTIPLE_SCATTERING"
            natural_sky.sun_disc=False
            natural_sky.sun_elevation=math.radians(33)
            natural_sky.sun_rotation=math.radians(218)
            natural_sky.air_density=.86
            mix=nodes.new("ShaderNodeMixRGB")
            mix.inputs[0].default_value=.12 if pass_index>=4 else .24
            links.new(sr.outputs[0],mix.inputs[1])
            links.new(natural_sky.outputs[0],mix.inputs[2])
            links.new(mix.outputs[0],background.inputs["Color"])
    background.inputs["Strength"].default_value=.58 if pass_index<3 else .66
    main_position=(-18,-20,26) if pass_index<3 else (-27,-17,19)
    tint=(1.,.84,.64) if pass_index>=4 else (1.,.89,.71)
    light("Warm valley sun",main_position,(0,7,0),2.10 if pass_index<3 else 2.65,tint,True)
    light("Open sky bounce",(20,9,25),(0,0,1),.62 if pass_index<3 else .57 if pass_index>=4 else .80,(.74,.86,1.))
    light("Waterbank fill",(2,22,10),(0,-9,1),.24,(.73,.87,.84))
    scene.view_settings.view_transform="AgX"
    try:
        scene.view_settings.look="AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure=.42 if pass_index>=3 else .36 if pass_index>=2 else .14


def proxy_collection():
    collection=base.unique_col("80 · Collision reference")
    for s in SOLIDS:
        model=base.cube("COL_"+s.id,(s.x,s.y,s.z+s.height/2),(s.sx,s.sy,s.height),"hazard")
        model.display_type="WIRE"
        model.hide_render=True
    collection.hide_viewport=True
    collection.hide_render=True


def photo_models(shots):
    collection=base.unique_col("90 · Render cameras and reference car")
    original=set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(ROOT/"frontend/public/assets/car-1.glb"))
    loaded=set(bpy.data.objects)-original
    rig=base.empty("Car model for visual reviews")
    for obj in loaded:
        if obj.parent not in loaded:
            obj.parent=rig
    for obj in loaded|{rig}:
        if collection not in obj.users_collection:
            collection.objects.link(obj)
        for old in list(obj.users_collection):
            if old!=collection:
                old.objects.unlink(obj)
    cameras={}
    for name,spec in shots.items():
        data=bpy.data.cameras.new(name)
        data.lens=spec["lens"]
        data.clip_start=.018 if name!="01-overview" else .8
        data.clip_end=280
        camera=bpy.data.objects.new(name,data)
        collection.objects.link(camera)
        camera.location=spec["eye"]
        camera.rotation_euler=(Vector(spec["look"])-camera.location).to_track_quat("-Z","Y").to_euler()
        cameras[name]=camera
    return rig,cameras


def configure_renderer(args):
    scene=bpy.context.scene
    try:
        scene.render.engine="BLENDER_EEVEE"
        scene.eevee.taa_render_samples=48 if args.percent>=90 else 24
        scene.eevee.use_raytracing=args.revision>=3
    except TypeError:
        scene.render.engine="CYCLES"
        scene.cycles.samples=6
        scene.cycles.use_denoising=True
    scene.render.resolution_x,scene.render.resolution_y=1920,1080
    scene.render.resolution_percentage=args.percent
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"


def render(rig,cameras,shots,folder,args):
    scene=bpy.context.scene
    for name,camera in cameras.items():
        if args.shots and name not in args.shots:
            continue
        pose=shots[name]["car"]
        for obj in rig.children_recursive:
            obj.hide_render=pose is None
        if pose:
            x,y,yaw=pose
            rig.location=(x,y,ground(x,y)+.008)
            rig.rotation_euler.z=yaw
        scene.camera=camera
        scene.render.filepath=str(folder/(name+".png"))
        begin=time.monotonic()
        bpy.ops.render.render(write_still=True)
        print(f"SHOT {name} took {time.monotonic()-begin:.2f}s",flush=True)


def export_group(collection,target,compressed):
    bpy.ops.object.select_all(action="DESELECT")
    deps=bpy.context.evaluated_depsgraph_get()
    merged=[]
    for detail,part in ((False,"JA_BASE"),(True,"JA_NEAR_DETAIL")):
        copies=[]
        for obj in list(collection.objects):
            if obj.type not in ("FONT","MESH") or obj.name.startswith(DETAIL)!=detail:
                continue
            copy=bpy.data.objects.new("Archive mesh",bpy.data.meshes.new_from_object(obj.evaluated_get(deps)))
            copy.matrix_world=obj.matrix_world.copy()
            collection.objects.link(copy)
            if obj.type=="FONT":
                object_world_uv(copy)
            copy.select_set(True)
            copies.append(copy)
        if copies:
            bpy.context.view_layer.objects.active=copies[0]
            bpy.ops.object.join()
            merged.append(copies[0])
            copies[0].name=part
            copies[0].select_set(False)
    for obj in merged:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(target),use_selection=True,export_image_format="WEBP" if compressed else "AUTO",
                             export_image_quality=91,
                             export_extras=True)
    bpy.ops.object.delete()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pass",dest="revision",type=int,choices=range(6),default=5)
    parser.add_argument("--percent",type=int,default=100)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--shots",nargs="+",choices=tuple(SHOTS))
    parser.add_argument("--no-render",action="store_true")
    parser.add_argument("--export",action="store_true")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    folder=Path(args.output or ASSET_ROOT).resolve()
    gpu=folder/"Web"
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"Renders").mkdir(exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    base.materials()
    base.M.update(textures(folder/"Textures",args.revision))
    collections=[]
    for tile in CHUNKS:
        collections.append(base.unique_col(tile["id"]))
        base.terrain(tile)
        if args.revision>=1:
            # Blend the old palette bands by sharing a coherent ground surface.
            terrain=next(obj for obj in collections[-1].objects if obj.name.startswith("Terrain /"))
            for face in terrain.data.polygons:
                face.use_smooth=face.material_index<3
                if face.material_index in (1,2):
                    face.material_index=0
        base.tile_roads(tile,legacy_portal=False)
        district(tile,args.revision)
        for item in SOLIDS:
            if base.in_tile(tile,item.x,item.y):
                solid(item,args.revision)
    collections.append(base.unique_col("horizon"))
    distance_landscape(args.revision)
    bpy.context.view_layer.update()
    for item in collections:
        for obj in item.objects:
            if obj.type=="MESH":
                object_world_uv(obj)
    if args.export:
        gpu.mkdir(exist_ok=True)
        for item in collections:
            bpy.context.view_layer.active_layer_collection=bpy.context.view_layer.layer_collection.children[item.name]
            export_group(item,gpu/(item.name+".glb"),args.revision>=3)
        (gpu/"map-art.json").write_text(json.dumps({"id":"jialing","prefix":"/art/jialing",
            "contract_sha256":art_contract_sha256(),"near_detail_m":19,
            "tiles":[c.name for c in collections]},indent=2),encoding="utf-8")
    proxy_collection()
    base.unique_col("95 · Lights")
    lighting(args.revision)
    shots={name:(spec|REVIEW_CAMERAS.get(name,{}) if args.revision else spec) for name,spec in SHOTS.items()}
    if args.revision>=2:
        shots={name:spec|DETAIL_REVIEW_CAMERAS.get(name,{}) for name,spec in shots.items()}
    if args.revision>=3:
        shots={name:spec|FINAL_REVIEW_CAMERAS.get(name,{}) for name,spec in shots.items()}
    if args.revision>=4:
        shots={name:spec|VALLEY_REVIEW_CAMERAS.get(name,{}) for name,spec in shots.items()}
    rig,cameras=photo_models(shots)
    bpy.context.scene.camera=cameras["02-player"]
    x,y,yaw=shots["02-player"]["car"]
    rig.location=(x,y,ground(x,y)+.008)
    rig.rotation_euler.z=yaw
    configure_renderer(args)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"Jialing-Bend.blend"))
    if not args.no_render:
        render(rig,cameras,shots,folder/"Renders",args)


if __name__=="__main__":
    main()
