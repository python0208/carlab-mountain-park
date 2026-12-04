"""Prepare the two authored STL shells for the measured game chassis."""
from bisect import bisect_right

import bpy

from park.scale import FRONT_X, HALF_WIDTH, REAR_X, WHEELBASE


SOURCES = {
    1: {"file":"car1.stl","front":-.327,"rear":.295,"wheel_r":.135,"wheel_inner":.175,
        "height_scale":.334,"roof_color":"orange","shell":"white shell"},
    3: {"file":"car2.stl","front":-.354,"rear":.308,"wheel_r":.131,"wheel_inner":.157,
        "height_scale":.347,"roof_color":"navy shell","shell":"silver shell"},
}


def prepare_shell(index, source, parent, materials):
    spec = SOURCES[index]
    path = source/spec["file"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing Blender source: {path}")
    bpy.ops.wm.stl_import(filepath=str(path),use_scene_unit=False)
    raw = bpy.context.object
    raw_faces = len(raw.data.polygons)
    modifier = raw.modifiers.new("Reduce navigation mesh","DECIMATE")
    modifier.ratio = min(1.,39_000/max(1,raw_faces))
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    points = [tuple(v.co) for v in raw.data.vertices]
    left,right = min(p[0] for p in points),max(p[0] for p in points)
    center = (left+right)/2
    # Source faces -Y. Align both axles, not just the outer bounding box.
    length_marks = sorted([min(p[1] for p in points),spec["front"],spec["rear"],max(p[1] for p in points)])
    chassis_marks = (FRONT_X,WHEELBASE,0.,REAR_X)
    transverse = (HALF_WIDTH-.002)*2/(right-left)

    def normalized(point):
        x,y,z = point
        i = min(2,max(0,bisect_right(length_marks,y)-1))
        f = (y-length_marks[i])/(length_marks[i+1]-length_marks[i])
        return (chassis_marks[i]+f*(chassis_marks[i+1]-chassis_marks[i]),
                (x-center)*transverse,z*spec["height_scale"])

    def in_source_wheel(point):
        x,y,z = point
        radius = spec["wheel_r"]
        return (abs(x-center)>spec["wheel_inner"]
                and any((y-a)**2+(z-radius)**2 < (radius*1.085)**2 for a in (spec["front"],spec["rear"])))

    wheel_vertex = [in_source_wheel(point) for point in points]
    surface = [tuple(p.vertices) for p in raw.data.polygons
               if sum(wheel_vertex[v] for v in p.vertices)*2 < len(p.vertices)+1]
    used = sorted({v for face in surface for v in face})
    compact = {key:idx for idx,key in enumerate(used)}
    geometry = bpy.data.meshes.new("Retopologized STL body")
    geometry.from_pydata([normalized(points[i]) for i in used],[],[tuple(compact[i] for i in f) for f in surface])
    geometry.validate()
    geometry.update()
    raw_mesh = raw.data
    bpy.data.objects.remove(raw,do_unlink=True)
    if not raw_mesh.users:
        bpy.data.meshes.remove(raw_mesh)
    body = bpy.data.objects.new("Authored shell / "+spec["file"],geometry)
    bpy.context.collection.objects.link(body)
    body.parent = parent
    body["source_name"] = spec["file"]
    body["source_triangles"] = raw_faces
    swatches = (spec["shell"],"glass","dark",spec["roof_color"],"steel")
    for offset,name in enumerate(swatches):
        material = materials[name].copy()
        material.name = "Body / "+name
        shader = material.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Roughness"].default_value = (.47,.40,.65,.45,.52)[offset]
        shader.inputs["Coat Weight"].default_value = .08
        shader.inputs["Metallic"].default_value = (.28,.10,.06,.23,.33)[offset]
        if index==3 and offset==0:
            shader.inputs["Base Color"].default_value = (.38,.47,.54,1)
        geometry.materials.append(material)
    for poly in geometry.polygons:
        x,y,z = poly.center
        side = abs(y)
        poly.use_smooth = True
        if index==1:
            windshield = .156<x<.224 and .116<z<.173 and side<.073 and poly.normal.x>.14
            window = .037<x<.183 and .130<z<.164 and side>.061
            rear_glass = x<.020 and .107<z<.150 and side<.053 and poly.normal.x<-.35
            insert = (.06<x<.145 and side>.078 and .084<z<.105) or (side>.058 and z>.183)
        else:
            windshield = .126<x<.216 and .109<z<.153 and side<.068 and poly.normal.x>.16
            window = .033<x<.172 and .108<z<.146 and side>.059
            rear_glass = x<.062 and .114<z<.155 and side<.061 and poly.normal.x<-.29
            insert = ((x>.190 and side<.060 and .092<z<.130)
                      or (.051<x<.169 and side>.070 and .073<z<.107)
                      or (x<.044 and z>.132))
        if windshield or window or rear_glass:
            poly.material_index=1
        elif z<.043 or (side>.083 and z<.067):
            poly.material_index=2
        elif insert:
            poly.material_index=3
        elif z>.167 and side<.048:
            poly.material_index=4
    print(f"{path.name}: {raw_faces:,} triangles -> {len(surface):,} shell faces",flush=True)
    return body
