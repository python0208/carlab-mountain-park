"""Rebuild the editable Blender source files and the browser's glTF assets."""
from pathlib import Path
import math
import random
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from park.scale import CAMERA_MOUNTS, PATROL_WIDTH, RADAR_MOUNT, ULTRASONIC_MOUNTS, WHEELBASE, WHEEL_HALF_TRACK, WHEEL_RADIUS, WHEEL_WIDTH
from park.terrain import CANAL_LEVEL
from park.world import BRIDGES, CHUNKS, PADS, PARK_X, ROADS, SOLIDS, ground, parking_bay
from stl_body import SOURCES, prepare_shell

OUT = ROOT / "frontend/public/assets"
SOURCE = ROOT / "assets-source"
M = {}
palette = {
    "land":(.18,.255,.162), "grass":(.115,.195,.123), "light grass":(.24,.29,.17),
    "rock":(.31,.34,.33), "slate":(.21,.26,.26), "sandstone":(.44,.37,.295),
    "river":(.065,.23,.245), "waterline":(.115,.29,.30), "bridge red":(.44,.085,.037),
    "brick":(.36,.22,.16), "copper roof":(.18,.25,.23), "gravel":(.235,.25,.227),
    "far ridge":(.210,.288,.294), "middle ridge":(.198,.272,.232), "near ridge":(.19,.265,.197),
    "road":(.052,.064,.069), "path":(.13,.155,.15), "curb":(.42,.45,.40),
    "paint":(.82,.86,.79), "yellow":(.91,.65,.19), "orange":(.90,.255,.078),
    "concrete":(.47,.51,.50), "light concrete":(.64,.66,.62), "metal":(.22,.29,.30),
    "steel":(.23,.31,.33), "glass":(.012,.044,.064), "dark":(.018,.025,.030),
    "roof":(.14,.20,.214), "olive":(.185,.256,.16), "copper":(.66,.34,.20),
    "leaf":(.115,.27,.16), "leaf bright":(.22,.35,.18), "leaf blue":(.13,.26,.24),
    "wood":(.32,.27,.23), "rubber":(.030,.041,.047), "wheel metal":(.30,.36,.39),
    "white shell":(.66,.66,.59), "sage shell":(.205,.345,.255), "silver shell":(.54,.65,.74),
    "navy shell":(.048,.105,.25), "warm glow":(1,.22,.042), "cyan glow":(.055,.54,1.),
    "white glow":(.78,.92,1.), "red glow":(.98,.073,.035), "lens":(.10,.25,.32),
}


def materials():
    M.clear()
    for name,rgb in palette.items():
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*rgb,1)
        mat.use_nodes = True
        principled = mat.node_tree.nodes.get("Principled BSDF")
        principled.inputs["Base Color"].default_value = (*rgb,1)
        metal = name in {"metal","steel","wheel metal","silver shell","navy shell"}
        principled.inputs["Metallic"].default_value = .59 if metal else .18 if name=="glass" else .06
        principled.inputs["Roughness"].default_value = .23 if metal or name in {"glass","lens","river"} else .76
        if "shell" in name:
            principled.inputs["Roughness"].default_value = .30
            principled.inputs["Coat Weight"].default_value = .24
        if "glow" in name:
            principled.inputs["Emission Color"].default_value = (*rgb,1)
            principled.inputs["Emission Strength"].default_value = 2.0
        M[name] = mat


def skin(obj, material):
    obj.data.materials.append(M[material])
    return obj


def mesh(name, vertices, faces, material):
    geometry = bpy.data.meshes.new(name)
    geometry.from_pydata(vertices, [], faces)
    geometry.update()
    obj = bpy.data.objects.new(name,geometry)
    bpy.context.collection.objects.link(obj)
    return skin(obj,material)


def cube(name, location, size, material, bevel=0):
    x,y,z = [v/2 for v in size]
    vertices = [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    faces = [(3,2,1,0),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7)]
    obj = mesh(name,vertices,faces,material)
    obj.location = location
    if bevel:
        bevel_obj(obj,bevel)
    return obj


def bevel_obj(obj,width):
    modifier = obj.modifiers.new("Machined edges","BEVEL")
    modifier.width = width
    modifier.segments = 2
    modifier = obj.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    modifier.keep_sharp = True


def cylinder(name, xyz, radius, depth, material, axis="z", count=16, top=None):
    radii = radius,radius if top is None else top
    vs = [(rad*math.cos(i*math.tau/count),rad*math.sin(i*math.tau/count),z)
          for rad,z in zip(radii,(-depth/2,depth/2)) for i in range(count)]
    faces = [tuple(reversed(range(count))),tuple(range(count,2*count))]
    faces += [(i,(i+1)%count,(i+1)%count+count,i+count) for i in range(count)]
    obj = mesh(name,vs,faces,material)
    obj.location = xyz
    if axis=="y":
        obj.rotation_euler.x = math.pi/2
    if axis=="x":
        obj.rotation_euler.y = math.pi/2
    return obj


def empty(name,xyz=(0,0,0),parent=None):
    obj = bpy.data.objects.new(name,None)
    bpy.context.collection.objects.link(obj)
    obj.location = xyz
    obj.parent = parent
    return obj


def attach(obj,parent):
    obj.parent = parent
    return obj


def beam(name,a,b,section,material):
    a,b=Vector(a),Vector(b)
    return_obj=cube(name,(a+b)/2,((b-a).length,*section),material)
    return_obj.rotation_euler=(b-a).to_track_quat("X","Z").to_euler()
    return return_obj


def sign_text(name,title,xyz,rotation,size,material="paint"):
    font=bpy.data.curves.new(name,"FONT")
    font.body=title
    font.size=size
    font.extrude=.001
    font.align_x="CENTER"
    obj=bpy.data.objects.new(name,font)
    bpy.context.collection.objects.link(obj)
    obj.location=xyz
    obj.rotation_euler=rotation
    skin(obj,material)


def ribbon(name, route, width, start, end, height, material, lateral=0.):
    count = max(1,math.ceil((end-start)/.28))
    across=max(1,math.ceil(width/.32))
    stride=across+1
    points = []
    for index in range(count+1):
        x,y,yaw = route.sample(start+(end-start)*index/count)
        for j in range(stride):
            delta=lateral+width*(j/across-.5)
            nx,ny = x-math.sin(yaw)*delta,y+math.cos(yaw)*delta
            points.append((nx,ny,ground(nx,ny)+height))
    mesh(name,points,[(i*stride+j,(i+1)*stride+j,(i+1)*stride+j+1,i*stride+j+1)
                      for i in range(count) for j in range(across)],material)


def unique_col(name):
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[name]
    return collection


def terrain(tile):
    x0,y0,x1,y1 = tile["bounds"]
    vertices = [(x,y,ground(x,y)) for y in range(y0,y1+1) for x in range(x0,x1+1)]
    stride = x1-x0+1
    faces = []
    lake_vertices, lake_faces = [],[]
    for j in range(y1-y0):
        for i in range(x1-x0):
            a,b=j*stride+i,(j+1)*stride+i
            for face in ((a,a+1,b+1),(a,b+1,b)):
                faces.append(face)
                if x0+i<11 or abs(y0+j)>6:
                    continue
                contour=[]
                corners=[vertices[k] for k in face]
                for p,q in zip(corners,corners[1:]+corners[:1]):
                    if p[2]<CANAL_LEVEL:
                        contour.append((p[0],p[1],CANAL_LEVEL))
                    if (p[2]<CANAL_LEVEL)!=(q[2]<CANAL_LEVEL):
                        f=(CANAL_LEVEL-p[2])/(q[2]-p[2])
                        contour.append((p[0]+f*(q[0]-p[0]),p[1]+f*(q[1]-p[1]),CANAL_LEVEL))
                if len(contour)>=3:
                    lake_faces.append(tuple(range(len(lake_vertices),len(lake_vertices)+len(contour))))
                    lake_vertices.extend(contour)
    obj = mesh("Terrain / "+tile["id"],vertices,faces,"land")
    for material in ("grass","light grass","rock","sandstone"):
        obj.data.materials.append(M[material])
    for polygon in obj.data.polygons:
        gx,gy,gz=polygon.center
        wave=math.sin(gx*.121+gy*.231)+.52*math.sin(gy*.31-gx*.17)
        bank=gx>11 and abs(gy)<6 and polygon.normal.z<.973
        cut=-34<gx<-9 and 5<gy<25 and polygon.normal.z<.979
        polygon.material_index = (4 if bank else 3 if cut else 1 if wave<-.69 else 2 if wave>.92 else 0)
    if lake_faces:
        mesh("Canal water",lake_vertices,lake_faces,"river")


def slab(name,x,y,sx,sy,material,height=.012):
    nx,ny=max(1,math.ceil(sx/.54)),max(1,math.ceil(sy/.54))
    xs=[x+sx*(i/nx-.5) for i in range(nx+1)]
    ys=[y+sy*(i/ny-.5) for i in range(ny+1)]
    vs=[(a,b,ground(a,b)+height) for b in ys for a in xs]
    stride=nx+1
    faces=[(j*stride+i,j*stride+i+1,(j+1)*stride+i+1,(j+1)*stride+i)
           for j in range(ny) for i in range(nx)]
    return mesh(name,vs,faces,material)


def in_tile(tile,x,y):
    x0,y0,x1,y1 = tile["bounds"]
    return x0 <= x < x1 and y0 <= y < y1


def tile_roads(tile, legacy_portal=True):
    for label,route,width,marking in ROADS:
        stops = [min(route.length, i) for i in range(math.ceil(route.length)+1)]
        for a,b in zip(stops,stops[1:]):
            x,y,_ = route.sample((a+b)/2)
            if not in_tile(tile,x,y):
                continue
            offset = .009 if marking in {"lane","runway","track"} else .006
            pavement={"trail":"gravel","ridge":"gravel","service":"path","waterfront":"path"}.get(label,"road")
            if marking=="ridge":
                pavement="gravel"
            ribbon(label+" shoulder",route,width+.21,a,b,.003,"gravel")
            ribbon(label+" asphalt",route,width,a,b,offset,pavement)
            if marking in {"lane","runway","track"}:
                edge = PATROL_WIDTH/2 if label=="campus" else width/2-.11
                for side in (-1,1):
                    ribbon(label+" edge",route,.052,a,b,.018,"paint",side*edge)
                if int(a)%2==0 and label!="campus":
                    ribbon(label+" center",route,.035,a,min(b,a+.65),.019,"paint")
                if marking=="track" and int(a)%6<4:
                    for side in (-1,1):
                        ribbon("Track kerb",route,.105,a,b,.016,"orange" if int(a)%2 else "paint",side*(width/2-.035))
                if marking=="runway" and int(a)%3==0:
                    for side in (-1,1):
                        ribbon("Braking reference",route,.07,a,min(b,a+.13),.021,"yellow",side*(width/2-.23))
            if marking=="dash" and int(a)%3==0:
                ribbon("Connector center",route,.037,a,min(b,a+.8),.013,"paint")
            if marking in {"ridge","waterfront","service"}:
                for side in (-1,1):
                    ribbon(label+" edge",route,.034,a,b,.020,"yellow" if marking=="service" else "paint",side*(width/2-.085))
                if marking!="ridge" and int(a)%2==0:
                    ribbon(label+" dash",route,.030,a,min(a+.55,b),.022,"paint")
    for x,y,w,h,name in PADS:
        if in_tile(tile,x,y):
            slab(name+" apron",x,y,w,h,"path" if name in {"lookout","quarry","waterfront"} else "road",.012)
    if in_tile(tile,-37,-23):
        if legacy_portal:
            cube("Garage portal crossbar",(-28.5,-22.56,1.29),(.33,2.68,.17),"dark",.033)
            cube("Garage portal lintel trim",(-28.67,-22.56,1.265),(.019,2.61,.035),"yellow",.01)
            sign_text("Garage sign","C A R L A B   /   W O R K S H O P",(-28.672,-22.55,1.296),(math.pi/2,0,-math.pi/2),.088)
        for j in range(3):
            for i in range(8):
                slab("Utility pavement joint",-42.4+i*1.45,-25.23+j*1.22,1.38,.017,"road",.014)
        for side in (-1,1):
            slab("Garage apron shoulder",-37.44,-23+side*3.84,10.7,.09,"yellow",.016)
        slab("Handoff paint",-33.4,-21.11,4.3,2.26,"yellow",.017)
        slab("Handoff inset",-33.4,-21.11,4.12,2.09,"path",.019)
        for i in range(5):
            slab("Handoff dots",-35+i*.8,-21.12,.28,.045,"yellow",.021)
        for x in (-36,-37.2):
            slab("Driving instruction line",x,-23,.045,2.2,"paint",.018)
    if in_tile(tile,9,9):
        for i,x in enumerate(PARK_X):
            x0,x1,y0,y1 = parking_bay(i)
            slab("Parking bay end",x,y1,x1-x0,.025,"paint",.019)
            for edge in (x0,x1):
                slab("Parking bay side",edge,(y0+y1)/2,.025,y1-y0,"paint",.019)


def block(solid):
    x,y,w,d,h = solid.x,solid.y,solid.sx,solid.sy,solid.height
    z = solid.z
    if solid.style=="tank":
        foundation=min(ground(x,y-d/2),ground(x,y+d/2))-.05
        cube("Tank bund",(x,y,foundation+.17),(w,d,.34),"concrete",.025)
        for i in (-1,1):
            cx=x+i*w*.225
            cylinder("Pressure vessel",(cx,y,foundation+h*.53),d*.38,h*.92,"steel",count=22)
            cylinder("Vessel cap",(cx,y,foundation+h*.99),d*.39,.10,"dark",count=22,top=d*.27)
            cylinder("Vessel stripe",(cx,y,foundation+h*.61),d*.393,.12,"copper",count=22)
        return
    if solid.style=="grandstand":
        base=min(ground(x,y-d/2),ground(x,y+d/2))-.04
        cube("Grandstand retaining base",(x,y,base+.15),(w,d,.35),"slate")
        for row in range(4):
            cy=y+(row-1.5)*d/4
            cz=max(ground(x,cy),base)+h*(row+1)/4
            cube("Terrace step",(x,cy,cz/2+base/2),(w,d/4,cz-base),"concrete")
            cube("Colored spectator bench",(x,cy,cz+.025),(w*.92,.12,.05),"bridge red" if row%2 else "dark")
        return
    if solid.style=="strata":
        for section in range(max(1,math.ceil(max(w,d)/.65))):
            count=max(1,math.ceil(max(w,d)/.65))
            offset=(section+.5)/count-.5
            cx,cy=(x+w*offset,y) if w>d else (x,y+d*offset)
            sx,sy=(w/count,d) if w>d else (w,d/count)
            zz=ground(cx,cy)
            cube("Rock cut backing",(cx,cy,zz+h/2-.11),(sx,sy,h+.23),"slate")
            for course in range(3):
                lift=h*(.13+course*.29)
                cube("Natural strata",(cx,cy,zz+lift),(sx+.004,sy+.005,h*.24),
                     "sandstone" if (section+course)%4==0 else "rock",.02)
        return
    if solid.style=="bridge":
        for section in range(11):
            cy=y+d*(section/10-.5)
            zz=ground(x,cy)
            cube("Bridge railing post",(x,cy,zz+h*.43),(w,.08,h*.86),"bridge red",.008)
            if section:
                py=cy-d/10
                beam("Bridge handrail",(x,py,ground(x,py)+h*.84),(x,cy,zz+h*.84),(.095,.12),"bridge red")
        return
    if solid.style=="post":
        cube(solid.id,(x,y,z+h/2),(w,d,h),"dark",.026)
        cube("Portal accent",(x-w/2-.006,y,z+h*.52),(.02,d*.42,h*.73),"yellow",.007)
        return
    if solid.style=="tower":
        cube(solid.id,(x,y,z+h*.39),(w,d,h*.78),"concrete",.028)
        cube("Tower observation room",(x,y,z+h*.87),(w,d,h*.26),"glass",.032)
        cube("Tower roof",(x,y,z+h-.04),(w,d,.08),"dark",.026)
        cylinder("Tower aerial",(x,y,z+h+.26),.033,.52,"steel",count=12)
        return
    if solid.style=="guard":
        length = max(w,d)
        count = max(1,math.ceil(length/1.1))
        for i in range(count):
            a,b = i/count-.5,(i+1)/count-.5
            cx,cy = x+(a+b)/2*w if w>d else x,y+(a+b)/2*d if d>w else y
            ez = ground(cx,cy)
            cube(solid.id,(cx,cy,ez+h*.68),(w/count if w>d else w,d/count if d>w else d,h*.61),"steel")
            cube("Guard upright",(cx,cy,ez+h/2),(.10,.10,h),"metal")
        return
    if solid.style in {"tree","grove"}:
        rng = random.Random(solid.id)
        if solid.style=="grove":
            cylinder(solid.id,(x,y,z+h*.27),.085,h*.54,"wood",count=9,top=.049)
            for i,(dx,dy,lift) in enumerate(((0,0,.66),(.26,.16,.68),(-.32,.04,.66),
                                              (.05,-.32,.69),(-.09,.10,.89))):
                size=rng.uniform(.44,.63)
                vs=[]
                center=Vector((x+dx,y+dy,z+h*lift))
                for ring in range(4):
                    angle=(ring/3-.5)*math.pi
                    opacity=max(.14,math.cos(angle))
                    for j in range(8):
                        heading=j*math.tau/8+i*.12
                        radius=size*opacity*rng.uniform(.83,1.14)
                        vs.append(tuple(center+Vector((radius*math.cos(heading),radius*math.sin(heading),
                                                       math.sin(angle)*size*.77))))
                faces=[tuple(reversed(range(8))),tuple(range(24,32))]
                faces.extend((k*8+j,k*8+(j+1)%8,(k+1)*8+(j+1)%8,(k+1)*8+j)
                             for k in range(3) for j in range(8))
                mesh("Clustered canopy",vs,faces,("leaf blue","leaf","leaf","leaf bright","leaf bright")[i])
            return
        radius = rng.uniform(.48,.83)
        cylinder(solid.id,(x,y,z+h*.36),.101,h*.72,"wood",count=9,top=.062)
        for i in range(4):
            displacement = 1-i*.24
            cylinder("Canopy",(x+rng.uniform(-.12,.12)*displacement,y+rng.uniform(-.12,.12)*displacement,z+h*(.61+i*.135)),
                     radius*(1-i*.15),h*.49,("leaf blue","leaf","leaf bright","leaf")[i],
                     count=11,top=radius*(.18-i*.035))
        return
    if solid.style in {"wall","step"}:
        mat = "concrete" if solid.style=="wall" else "curb"
        # Cap and ledge follow the same height at the contact edge.
        count = max(1,math.ceil(max(w,d)/1.4))
        for i in range(count):
            delta=(i+.5)/count-.5
            cx,cy = x+delta*w if w>d else x,y+delta*d if d>w else y
            cw,cd = (w/count,d) if w>d else (w,d/count)
            local_z = ground(cx,cy)
            cube(solid.id,(cx,cy,local_z+h/2-.05),(cw,cd,h+.10),mat)
            cube("Precast cap",(cx,cy,local_z+h-.014),(cw,cd,.028),"light concrete")
        return
    colors = {"garage":"roof","campus":"light concrete","works":"concrete","cargo":"copper","pit":"metal","pavilion":"roof","pump":"brick"}
    cube(solid.id,(x,y,z+h*.48),(w,d,h*1.04),colors[solid.style],.028)
    cube(solid.id+" plinth",(x,y,z+.04),(w+.012,d+.012,.14),"dark")
    cube(solid.id+" fascia",(x,y,z+h-.045),(w+.014,d+.014,.095),"dark",.012)
    if solid.style=="cargo":
        for i in range(round(w/.2)):
            cube("Cargo rib",(x-w/2+.10+i*.20,y+d/2-.022,z+h*.51),(.028,.04,h*.84),"metal")
        return
    rows = 2 if h>2.15 else 1
    for side in (-1,1):
        for row in range(rows):
            n = max(3,round(w/.62))
            for i in range(n):
                cx = x-w/2+(i+.5)*w/n
                cz = z+h*(.36+.34*row) if rows==2 else z+h*.52
                cube("Dark ribbon windows",(cx,y+side*(d/2+.008),cz),(w/n*.72,.018,h*(.22 if rows==2 else .38)),
                     "glass" if solid.style!="garage" else "steel", .008)
                if solid.style in {"garage","campus","pit"}:
                    cube("Window mullion",(cx,y+side*(d/2+.024),cz),(.027,.022,h*(.22 if rows==2 else .38)),"metal")
        cube("Warm facade band",(x,y+side*(d/2+.015),z+h*.77),(w,.02,.042),
             "yellow" if solid.style in {"garage","works"} else "copper")
    if solid.style in {"campus","pit","pump"}:
        for i in range(max(2,round(w/.62))):
            cube("Rooftop fins",(x-w*.37+i*.56,y,z+h+.08),(.039,d*.58,.16),"roof")


def district_details(tile):
    for index,(x,y,_) in enumerate(BRIDGES):
        if not in_tile(tile,x,y):
            continue
        for side in (-1,1):
            edge_x=x+side*1.13
            rail_y=[y+delta for delta in (-2.8,-1.42,0,1.42,2.8)]
            roof_nodes=[(edge_x,cy,ground(x,cy)+1.19+(index*.24)) for cy in rail_y]
            for a,b in zip(roof_nodes,roof_nodes[1:]):
                beam("Bridge top chord",a,b,(.093,.105),"bridge red")
            for i,top in enumerate(roof_nodes):
                sx,sy,sz=top
                foot=(sx,sy,ground(x,sy)+.10)
                beam("Bridge upright",foot,top,(.08,.10),"bridge red")
                base=CANAL_LEVEL-.45
                cube("Cantilever pier",(sx,sy,(base+foot[2])/2),(.24,.34,foot[2]-base),"concrete",.017)
                if i:
                    beam("Bridge diagonal",top,(sx,rail_y[i-1],ground(x,rail_y[i-1])+.18),(.055,.062),"bridge red")
        for cy in (y-2.8,y,y+2.8):
            top=ground(x,cy)+1.19+index*.24
            beam("Bridge overhead brace",(x-1.13,cy,top),(x+1.13,cy,top),(.074,.09),"bridge red")
        placard="02 / RED SPAN" if index else "01 / SERVICE CROSSING"
        cy=y-2.84
        top=ground(x,cy)+1.19+index*.24
        cube("Bridge route board",(x,cy,top-.050),(1.48,.045,.11),"slate")
        sign_text("Bridge identification",placard,(x,cy-.028,top-.077),(math.pi/2,0,0),.086)
    if in_tile(tile,-39,-29):
        for i in range(4):
            x=-42.5+i*1.9
            for k in range(4):
                cube("Workshop roller shutter",(x,-27.128,.245+k*.17),(1.39,.035,.159),"steel",.005)
            cube("Workshop bay header",(x,-27.105,1.04),(1.51,.042,.14),"dark",.009)
            sign_text("Garage bay identifier",f"BAY {i+1:02}",(x,-27.128,1.012),(math.pi/2,0,0),.094)
        for i in range(10):
            cube("Workshop monitor ridge",(-43.45+i*.823,-28.1,2.14),(.27,.93,.31),"steel",.02)
    if in_tile(tile,-21.5,18):
        for i in range(5):
            x=-19.8-i*.62
            y=15.5+i*.20
            z=ground(x,y)
            cube("Old quarry cutting block",(x,y,z+.12),(.56,.47,.23),"sandstone",.026)
        x,y=-22.2,16.2
        slab("Quarry contour terrace",x,y,3.35,2.3,"gravel",.016)
        sign_text("Quarry floor number","QUARRY / 04",(x,y,ground(x,y)+.022),(0,0,0),.27,"paint")
    if in_tile(tile,37,6.4):
        x,y=37.1,6.4
        z=ground(x,y)
        cube("Pump house rain canopy",(x,y-1.40,z+1.42),(4.22,.53,.13),"copper roof",.028)
        sign_text("Pump house identity","PUMP STATION",(x,y-1.663,z+1.40),(math.pi/2,0,0),.13)
        for i in range(3):
            e=x+(.56*(i-1))
            beam("Visible penstock line",(e,y-1.3,z+1.),(e,y-2.12,ground(e,y-2.12)+.14),(.14,.16),"steel")
    if in_tile(tile,25.5,15):
        slab("Circuit grid stop line",28.25,15,.06,1.78,"paint",.023)
        for row in range(2):
            for col in range(9):
                if (row+col)%2==0:
                    slab("Start grid checker",28.4+row*.14,14.19+col*.200,.14,.20,"paint",.024)


def landscape(tile):
    x0,y0,x1,y1 = tile["bounds"]
    if y1==36:
        cube("Jialing water",(x0+16,43,1.57),(32,14,.13),"river")
        for i in range(3):
            cube("Water ribbons",(x0+16,39.8+i*3.1,1.64),(31.96,.024,.012),"waterline")
        vertices = [(x0,50,1.4),(x1,50,1.4),(x1,73,2.8),(x0,73,2.8),
                    (x0+8,61,12.2+(x0%9)),(x0+23,67,9.4+(x0%7))]
        mesh("Far hillside",vertices,[(0,1,4),(1,5,4),(1,2,5),(2,3,5),(3,4,5),(0,4,3)],"rock")
    if x0==-48:
        vs = [(-48,y0,ground(-48,y0)),(-48,y1,ground(-48,y1)),(-65,y1,8),(-71,y0,10),
              (-58,y0+14,11.7),(-55,y0+29,6.3)]
        mesh("Western escarpment",vs,[(0,4,5),(0,5,1),(1,5,2),(2,5,4),(2,4,3),(3,4,0)],"rock")


def save(name):
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / (name+".blend")))


def horizon():
    heights = (
        (9,13,12,17,21,14,12,18,12,9),
        (4,6,9,7,11,14,10,11,7,5),
        (1,3,4,6,4,8,6,4,3,2)
    )
    for direction,origin in ((1,49),(-1,50)):
        for tier,(heights_row,mat) in enumerate(zip(heights,("far ridge","middle ridge","near ridge"))):
            base = direction*(origin+(2-tier)*12)
            vertices = []
            for i,high in enumerate(heights_row):
                row = -66+i*15
                vertices += [(base,row,0), (base+direction*(7+(i*17)%8),row+(i%3-1)*1.85,high),
                             (base+direction*22,row,3.)]
            faces = []
            for i in range(len(heights_row)-1):
                a,b = i*3,(i+1)*3
                faces += [(a,b,a+1),(b,b+1,a+1),(a+1,b+1,b+2),(a+1,b+2,a+2)]
            mesh("Distant slope",vertices,faces if direction==-1 else [tuple(reversed(f)) for f in faces],mat)


def export_tile(collection):
    bpy.ops.object.select_all(action="DESELECT")
    # Join temporary copies to keep Blender source editable and glTF draw calls low.
    duplicates = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in list(collection.objects):
        if obj.type in ("MESH","FONT"):
            dup = bpy.data.objects.new("Tile mesh",bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph)))
            dup.matrix_world = obj.matrix_world.copy()
            collection.objects.link(dup)
            dup.select_set(True)
            duplicates.append(dup)
    if duplicates:
        bpy.context.view_layer.objects.active = duplicates[0]
        bpy.ops.object.join()
    bpy.ops.export_scene.gltf(filepath=str(OUT / (collection.name+".glb")),use_selection=True)
    bpy.ops.object.delete()


def world():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    materials()
    all_collections = []
    for tile in CHUNKS:
        collection = unique_col(tile["id"])
        all_collections.append(collection)
        terrain(tile)
        tile_roads(tile)
        landscape(tile)
        district_details(tile)
        for solid in SOLIDS:
            if in_tile(tile,solid.x,solid.y):
                block(solid)
    all_collections.append(unique_col("horizon"))
    horizon()
    bpy.context.view_layer.update()
    save("mountain-park")
    for collection in all_collections:
        bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[collection.name]
        export_tile(collection)


def shell(name,sections,material,parent):
    vs = []
    for x,width,z_low,z_high in sections:
        vs += [(x,-width*.79,z_low),(x,-width,z_low+(z_high-z_low)*.29),
               (x,-width*.94,z_high-.011),(x,-width*.63,z_high),(x,width*.63,z_high),
               (x,width*.94,z_high-.011),(x,width,z_low+(z_high-z_low)*.29),(x,width*.79,z_low)]
    fs = [tuple(range(8))]
    fs += [(b+i,b+i+8,b+(i+1)%8+8,b+(i+1)%8) for b in range(0,len(vs)-8,8) for i in range(8)]
    fs += [tuple(reversed(range(len(vs)-8,len(vs))))]
    obj = attach(mesh(name,vs,fs,material),parent)
    bevel_obj(obj,.002)
    return obj


def car(index):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    materials()
    unique_col("Vehicle / "+str(index))
    root = empty("Vehicle")
    base,accent,glow,roof_height = [
        ("white shell","orange","warm glow",.178),("sage shell","copper","warm glow",.164),
        ("silver shell","navy shell","cyan glow",.133)
    ][index-1]
    attach(cube("Recessed undertray",(.125,0,.052),(.359,.155,.034),"dark",.008),root)
    imported = index in SOURCES
    if imported:
        prepare_shell(index,SOURCE,root,M)
    else:
        body_sections = [(-.078,.080,.049,.087),(-.045,.098,.045,.109),(.061,.090,.057,.123),
                         (.19,.091,.059,.118),(.266,.103,.047,.121),(.328,.076,.055,.094)]
        shell("Sculpted body panels",body_sections,base,root)
        shell("Tinted wraparound cabin",[(-.025,.058,.096,.112),(.04,.069,.105,roof_height-.005),
              (.118,.071,.105,roof_height),(.18,.065,.102,roof_height-.014),(.22,.059,.099,.106)],"glass",root)
        shell("Floating cabin cap",[(.003,.056,roof_height-.014,roof_height-.012),
              (.055,.064,roof_height-.01,roof_height+.005),(.139,.065,roof_height-.016,roof_height+.004)],base,root)
        shell("Hood trim",[(.16,.040,.105,.118),(.225,.066,.108,.122),(.285,.056,.096,.108),(.319,.037,.078,.091)],accent,root)
        attach(cube("Bumper intake",(.311,0,.061),(.029,.095,.025),"dark",.008),root)
        attach(cube("Rear protection beam",(-.077,0,.063),(.004,.148,.018),"dark",.002),root)
    attach(cube("Millimetre wave cover",(RADAR_MOUNT.x,0,RADAR_MOUNT.z),(.006,.036,.018),accent,.002),root)
    for side in (-1,1):
        if not imported:
            attach(cube("Upper shoulder insert",(.193,side*.070,.109),(.103,.019,.012),accent,.005),root)
            attach(cube("Recessed intake lip",(.295,side*.057,.070),(.042,.031,.013),"dark",.004),root)
            attach(cube("Side sill",(.138,side*.086,.068),(.16,.023,.022),"dark",.006),root)
        attach(cube("Side accent",(.114,side*.096,.069),(.11,.0035,.008),glow,.0015),root)
        lamp = attach(cube("Blade headlamp",(.31,side*.066,.091),(.010,.047,.009),"white glow",.003),root)
        lamp.rotation_euler.z = -side*.34 if index==3 else -side*.17
        attach(cube("Rear lens",(-.075,side*.053,.096),(.009,.063,.010),"red glow",.003),root)
        for x in (0.,WHEELBASE):
            name = ("f" if x else "r")+("l" if side==1 else "r")
            if not imported:
                fender = attach(cube("Over-wheel arch",(x,side*.085,.095),(.106,.052,.025),"dark",.012),root)
                fender.rotation_euler.z = side*(.045 if x else -.035)
            pivot = empty("steer_"+name,(x,side*WHEEL_HALF_TRACK,WHEEL_RADIUS),root)
            wheel = empty("wheel_"+name,parent=pivot)
            attach(cylinder("All terrain tyre",(0,0,0),WHEEL_RADIUS,WHEEL_WIDTH,"rubber","y",32),wheel)
            attach(cylinder("Machined rim",(0,side*.0195,0),.029,.003,"wheel metal","y",28),wheel)
            attach(cylinder("Hub",(0,side*.023,0),.013,.004,accent,"y",16),wheel)
            for i in range(20):
                a = i*math.tau/20
                lug = attach(cube("Tyre shoulders",(.043*math.sin(a),(-1)**i*.005,.043*math.cos(a)),(.005,.031,.004),
                                  "rubber",.001),wheel)
                lug.rotation_euler.y = a
            spokes=8 if index==3 else 10
            for i in range(spokes):
                a=i*math.tau/spokes
                spoke = attach(cube("Recessed spoke",(.020*math.sin(a),side*.023,.020*math.cos(a)),(.006,.003,.015),
                                    "dark" if index!=3 else "wheel metal",.001),wheel)
                spoke.rotation_euler.y = a
    if index==3:
        attach(cube("Rear continuous lightbar",(-.079,0,.096),(.004,.085,.005),"red glow",.001),root)
    if not imported:
        attach(cube("Utility rack",(.081,0,roof_height+.008),(.092,.082,.007),"dark",.002),root)
    for name,mount in CAMERA_MOUNTS.items():
        sign=1 if name=="front" else -1
        anchor = empty("camera_"+name,(mount.x,mount.y,mount.z),root)
        if not imported:
            stand = attach(cube("Inset device pedestal",(-sign*.021,0,-.007),(.033,.036,.029),"dark",.006),anchor)
            stand.rotation_euler.y = sign*.12
        else:
            attach(cube("Flush camera bracket",(-sign*.01,0,-.002),(.022,.027,.017),"dark",.003),anchor)
        attach(cube("Camera housing",(-sign*.003,0,0),(.010,.024,.017),"dark",.003),anchor)
        attach(cylinder("Optics",(0,0,0),.0075,.004,"lens","x",20),anchor)
    for name,position in ULTRASONIC_MOUNTS.items():
        mount = empty("ultrasonic_"+name,(position.x,position.y,position.z),root)
        mount.rotation_euler.z = position.yaw
        for side in (-1,1):
            attach(cylinder("Ultrasonic transducer",(0,side*.021,0),
                            .0065,.004,"steel","x",16),mount)
    empty("radar_front",(RADAR_MOUNT.x,RADAR_MOUNT.y,RADAR_MOUNT.z),root)
    name = "car-"+str(index)
    save(name)
    bpy.ops.export_scene.gltf(filepath=str(OUT / (name+".glb")))


if __name__ == "__main__":
    world()
    if "--map-only" not in sys.argv:
        for index in (1,2,3):
            car(index)
