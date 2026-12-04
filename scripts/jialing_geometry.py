"""Hand-authored landmark assemblies and landscape for Jialing Bend."""
import math
import random
from types import SimpleNamespace

import build_blender as scene
from park.terrain import CANAL_LEVEL, bank_center, smoothstep
from park.world import BRIDGES, ROADS, ground

box = scene.cube
bar = scene.beam
tube = scene.cylinder
mesh = scene.mesh
sign = scene.sign_text
slab = scene.slab


def roof(name,x,y,z,w,d,slope,material="roof"):
    vertices=[]
    for delta in (-.065,0.):
        vertices.extend([(x-w/2,y-d/2,z+delta),(x+w/2,y-d/2,z+delta),
                         (x+w/2,y+d/2,z+slope+delta),(x-w/2,y+d/2,z+slope+delta)])
    return mesh(name,vertices,[(3,2,1,0),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7)],material)


def panel(title,x,y,z,w,h,bg="dark",front=1):
    box("Enamel sign / "+title,(x,y,z),(w,.029,h),bg,.009)
    offset=y+front*.020
    sign("Lettering / "+title,title,(x,offset,z-h*.19),
         (math.pi/2,0,math.pi if front>0 else 0),min(.47*h,w/(max(3,len(title))*.68)),"inlet white")


def below(solid):
    x,y = solid.x,solid.y
    w,d = solid.sx/2,solid.sy/2
    return min(ground(x+i*w,y+j*d) for i in (-1,1) for j in (-1,1))-.035


def plinth(solid,mat="concrete",height=.20):
    base=below(solid)
    crown=solid.z+height
    box("Footing / "+solid.id,(solid.x,solid.y,(crown+base)/2),(solid.sx,solid.sy,crown-base),mat,.028)
    return crown


def workshop(solid,pass_index):
    x,y,w,d,h = solid.x,solid.y,solid.sx,solid.sy,solid.height
    base=plinth(solid,"rock",.24)
    outer=y+d/2
    rear=y-d/2
    box("Riveted workshop shell",(x,y,base+.76),(w,d-.10,1.52),"concrete",.040)
    box("Truss bearing course",(x,y,base+1.42),(w,d,.115),"dark",.012)
    for i in range(4):
        cx=x-w/2+(i+.5)*w/4
        box("Roller door opening",(cx,outer-.024,base+.573),(1.67,.068,1.11),"dark",.024)
        for row in range(10):
            box("Roller shutter corrugation",(cx,outer+(.017 if pass_index>=2 else -.019),base+.105+row*.091),(1.53,.056,.076),
                "steel" if i!=2 else "oxide black",.004)
        for side in (-1,1):
            box("Portal jamb",(cx+side*.88,outer+.003,base+.64),(.107,.12,1.31),"concrete",.013)
            box("Corner impact guard",(cx+side*.88,outer+.073,base+.18),(.057,.04,.267),"hazard",.007)
        for row in range(3):
            box("Clerestory pane",(cx+(row-1)*.43,outer-.005,base+1.255),(.39,.047,.161),"glass",.008)
        if i!=2:
            panel(f"0{i+1}",cx,outer+.013,base+1.055,.225,.126,"bridge red")
    roof("Standing seam roof",x,y,base+1.53,w+.11,d+.12,.30)
    for i in range(20):
        cx=x-w/2+i*w/19
        bar("Raked roof standing seam",(cx,rear-.035,base+1.54),(cx,outer+.035,base+1.84),(.011,.018),"metal")
    # Cantilevered canopy clears the driving envelope all along the workshop frontage.
    roof("Inspection canopy",x,outer+.33,base+1.28,w-.38,.66,.09,"roof")
    for i in range(9):
        cx=x-w/2+.36+i*(w-.72)/8
        bar("Canopy diagonal tie",(cx,outer,base+1.64),(cx,outer+.63,base+1.3),(.035,.055),"metal")
    panel("JIALING VEHICLE LAB",x,outer+.074,base+1.53,3.10,.32,"dark")
    for cx in (x-3.8,x+3.2):
        tube("Vent riser",(cx,y-.19,base+1.83),.085,.49,"metal",count=12)
        tube("Folded chimney hood",(cx,y-.19,base+2.09),.123,.06,"steel",count=12,top=.105)
    if pass_index>=2:
        for cx in (x-2.5,x+2.5):
            bar("Canopy drainage line",(cx,outer+.23,base+1.274),(cx,outer+.63,base+1.283),(.025,.026),"copper")
        for i in range(6):
            cx=x-w/2+.47+i*1.56
            box("Low-voltage task lamp",(cx,outer+.51,base+1.248),(.22,.072,.031),"inlet white")
        for i in range(9):
            cx=x-w/2+.55+i*.99
            slab("Workshop drainage slot",cx,outer+.24,.89,.053,"metal",.021)
            for j in range(6):
                slab("Drain slot grate",cx-.38+j*.151,outer+.24,.015,.054,"steel",.025)
        for cx in (x-2.23,x+2.18):
            panel("SERVICE BAY",cx,outer+.066,base+.99,.8,.145,"oxide black")


def faculty(solid,pass_index):
    x,y,w,d,h=solid.x,solid.y,solid.sx,solid.sy,solid.height
    base=plinth(solid,"rock",.19)
    floors=2 if h>2.2 else 1
    height=(h-.46)/floors
    core_w=w*.86
    box("Inset masonry / "+solid.id,(x,y,base+.5*floors*height),(core_w,d*.74,floors*height),"brick",.034)
    for f in range(floors+1):
        z=base+f*height
        box("Exposed concrete slab / "+solid.id,(x,y,z),(w,d,.14),"light concrete",.024)
    count=max(4,math.ceil(w/1.12))
    for side in (-1,1):
        face_y=y+side*d*.426
        for k in range(count+1):
            cx=x-w/2+k*w/count
            box("Cast colonnade",(cx,face_y,base+height*floors/2),(.12,.18,height*floors),"concrete",.018)
        for f in range(floors):
            z=base+f*height
            for k in range(count):
                cx=x-w/2+(k+.5)*w/count
                unit=w/count
                box("Window liner",(cx,face_y-side*.077,z+height*.53),(unit-.16,.069,height*.68),"dark",.009)
                box("Greengray curtain glass",(cx,face_y-side*.035,z+height*.55),(unit-.22,.046,height*.54),"glass",.008)
                count_fins=3 if pass_index>=2 and (k+f)%3==0 else 1
                for fin in range(count_fins):
                    nx=cx+(fin-(count_fins-1)/2)*unit*.23
                    box("Ceramic solar fin",(nx,face_y+side*.032,z+height*.52),(.031,.099,height*.60),
                        "copper roof" if k%5<2 else "light concrete",.006)
    roof("Recessed rooftop enclosure",x+w*.13,y,base+height*floors+.15,w*.56,d*.67,.17)
    name={"studio":"MOTION STUDIO","library":"FIELD RESEARCH","lab":"DRIVER LAB","library-wing":"MATERIALS"}
    panel(name.get(solid.id,"CARLAB"),x-w*.16,y-d*.456,base+height*floors-.135,min(w*.62,3.7),.18,"dark",-1)


def hydraulics(solid,pass_index):
    x,y,w,d,h=solid.x,solid.y,solid.sx,solid.sy,solid.height
    base=plinth(solid,"rock",.195)
    shell_height=h*.70
    box("Brick pump core",(x,y,base+shell_height/2),(w*.96,d*.94,shell_height),"brick",.026)
    panel("PUMP STATION 02",x,y-d*.49,base+h*.58,min(w*.66,2.6),.205,"dark",-1)
    for t in (-1,1):
        by=x+t*w*.255
        for face in (-1,1):
            side=y+face*d*.476
            box("Segmental brick lintel",(by,side,base+h*.515),(w*.27,.072,.164),"concrete",.020)
            box("Waterworks sash",(by,side,base+h*.333),(w*.24,.037,h*.32),"glass",.009)
            box("Glazing transom",(by,side+face*.028,base+h*.37),(w*.235,.03,.027),"steel")
            box("Lower stone sill",(by,side+face*.025,base+h*.168),(w*.29,.096,.068),"light concrete",.013)
    roof("Raised pump house roof",x,y,base+shell_height+.014,w+.14,d+.13,.22,"roof")
    for i in range(round(w/.37)):
        cx=x-w/2+.16+i*.37
        bar("Sheet metal seam",(cx,y-d*.51,base+shell_height+.024),(cx,y+d*.51,base+shell_height+.24),(.014,.018),"steel")
    for j in range(3):
        dx=x+(j-1)*w*.18
        pipe_y=y-d*.487
        bar("Penstock branch",(dx,pipe_y,base+.02),(dx,pipe_y,base+.49),(.073,.073),"metal")
        tube("Penstock flange",(dx,pipe_y,base+.22),.061,.024,"bridge red",count=12)
    if pass_index>=2:
        for dx in (x-w*.427,x+w*.427):
            bar("Maintenance drainpipe",(dx,y-d*.486,base+.07),(dx,y-d*.486,base+shell_height),(.039,.041),"copper roof")


def lookout(solid):
    x,y,w,d,h=solid.x,solid.y,solid.sx,solid.sy,solid.height
    base=plinth(solid,"rock",.16)
    box("Lookout service wall",(x,y+d*.31,base+.37),(w,d*.30,.73),"brick",.024)
    for i in range(7):
        cx=x-w*.47+i*w*.94/6
        box("Lookout laminated post",(cx,y-d*.36,base+.44),(.083,.081,.94),"wood",.010)
    roof("Lookout verandah sill",x,y,base+.94,w+.12,d+.18,.16,"copper roof")
    for i in range(13):
        cx=x-w*.48+i*w*.96/12
        bar("Rafter tail",(cx,y-d*.54,base+.87),(cx,y+d*.29,base+1.03),(.035,.040),"wood")
    panel("RIDGE OBSERVATORY",x,y-d*.527,base+.874,2.27,.18,"dark",-1)
    for i in range(29):
        bx=x-w/2+(i+.5)*w/29
        box("Verandah decking",(bx,y-d*.096,base+.012),(w/29-.008,d*.76,.024),"wood")


def cliff(solid,pass_index):
    rng=random.Random(solid.id)
    x,y,w,d,h = solid.x,solid.y,solid.sx,solid.sy,solid.height
    along_x=w>d
    span=max(w,d); depth=min(w,d)
    sections=math.ceil(span/.36)
    bands=5 if pass_index>=2 else 4
    vertices=[]
    for i in range(sections+1):
        shift=(i/sections-.5)*span
        for side in (-1,1):
            for j in range(bands+1):
                edge=side*depth*(.50-rng.uniform(.01,.14)*math.sin(math.pi*j/bands))
                nx,ny = (x+shift,y+edge) if along_x else (x+edge,y+shift)
                z=ground(nx,ny)+h*(j/bands+rng.uniform(-.035,.04))-.031
                vertices.append((nx,ny,z))
    faces=[]
    stride=2*(bands+1)
    for i in range(sections):
        for j in range(bands):
            a=i*stride+j; b=a+bands+1
            faces.extend([(a,a+stride,a+stride+1,a+1),(b+1,b+stride+1,b+stride,b)])
        a=i*stride+bands; b=a+bands+1
        faces.append((a,b,b+stride,a+stride))
    if not along_x:
        faces=[tuple(reversed(face)) for face in faces]
    obj=mesh("Bedded sandstone / "+solid.id,vertices,faces,"rock")
    for name in ("sandstone","slate"):
        obj.data.materials.append(scene.M[name])
    for f in obj.data.polygons:
        layer=f.index%(2*bands+1)//2
        f.material_index=1 if layer in (1,3) else 2 if layer==0 else 0


def foliage(solid,pass_index):
    rng=random.Random("Jialing/"+solid.id)
    x,y,z=solid.x,solid.y,solid.z
    h=solid.height
    radius=rng.uniform(.48,.88)
    trunk=solid.sx/2
    tube("Bark / "+solid.id,(x,y,z+h*.35),trunk,h*.70,"wood",count=9,top=trunk*.44)
    lumps=5 if pass_index==0 else 7
    count=9
    for j in range(lumps):
        theta=j*2.39996+rng.uniform(-.25,.25)
        spread=radius*(.14 if j==0 else rng.uniform(.28,.65))
        cx,cy=x+math.cos(theta)*spread,y+math.sin(theta)*spread
        zc=z+h*((.74+rng.uniform(-.13,.14)) if pass_index>=2 else (.59+(j/(lumps-1))*.27))
        width=radius*rng.uniform(.50,.91)*(1.-j*.037)
        height=width*rng.uniform(.58,1.1)
        vertices=[]
        for band,(r,v) in enumerate(((.11,-.63),(.69,-.45),(1.,-.11),(.72,.28),(.18,.63))):
            for side in range(count):
                a=side*math.tau/count+band*.14
                w=width*r*rng.uniform(.81,1.14)
                vertices.append((cx+w*math.cos(a),cy+w*math.sin(a),zc+height*(v+rng.uniform(-.11,.11))))
        faces=[tuple(reversed(range(count))),tuple(range(count*4,count*5))]
        faces.extend((b*count+i,b*count+(i+1)%count,(b+1)*count+(i+1)%count,(b+1)*count+i)
                     for b in range(4) for i in range(count))
        color=("leaf blue","leaf","leaf","leaf bright","leaf ochre")[(j+rng.randrange(3))%5]
        node=mesh("Camphor canopy / "+solid.id,vertices,faces,color)
        for face in node.data.polygons:
            face.use_smooth=pass_index>=2
        if j in (1,3) and pass_index>=2:
            bar("Forking branch",(x,y,z+h*.39),(cx,cy,zc-height*.4),(.049,.046),"wood")


def bridge_rail(solid):
    x,y,d=solid.x,solid.y,solid.sy
    for i in range(14):
        a=y+d*(i/14-.5)
        b=y+d*((i+1)/14-.5)
        g0=ground(x,a);g1=ground(x,b)
        bar("Concrete parapet toe",(x,a,g0+.092),(x,b,g1+.092),(.19,.186),"light concrete")
        bar("Continuous bridge top rail",(x,a,g0+.54),(x,b,g1+.54),(.102,.088),"bridge red")
        cx=(a+b)/2
        box("Bridge parapet picket",(x,cx,ground(x,cx)+.29),(.067,.050,.48),"bridge red",.009)


def bridge_landmark(tile,pass_index):
    for index,(x,y,_) in enumerate(BRIDGES):
        if not scene.in_tile(tile,x,y):
            continue
        length=5.85
        width=1.13
        z0=ground(x,y)
        samples=12
        for side in (-1,1):
            bx=x+side*width
            lower=[]; upper=[]
            for i in range(samples+1):
                t=i/samples
                by=y+(t-.5)*length
                foot=ground(x,by)+.175
                lower.append((bx,by,foot))
                arch=math.sin(math.pi*t)**.83 if 0<t<1 else 0.
                upper.append((bx,by,ground(x,by)+.83+arch*(.70 if index else .47)))
            for i in range(samples):
                a,b=upper[i:i+2]
                bar("Folded upper chord",a,b,(.105,.117),"bridge red")
                bar("Lower tie chord",lower[i],lower[i+1],(.105,.11),"bridge red")
                if i%2==0:
                    bar("Saddle post",lower[i],upper[i],(.079,.075),"bridge red")
                    bar("Truss diagonal",lower[i+2],upper[i],(.063,.060),"bridge red")
                    if pass_index>=2:
                        cy=lower[i][1]; cz=lower[i][2]+.245
                        box("Gusset plate",(bx+side*.05,cy,cz),(.026,.209,.172),"metal",.007)
                        for dy in (-.067,.067):
                            for dz in (-.043,.043):
                                tube("Gusset bolt",(bx+side*.073,cy+dy,cz+dz),.011,.018,"reflector",axis="x",count=8)
            bar("End post",lower[-1],upper[-1],(.09,.09),"bridge red")
            for cy in (y-2.9,y+2.9):
                pz=ground(x,cy)
                box("Stone abutment bearing",(bx,cy,.5*(CANAL_LEVEL-.38+pz)),(.26,.54,pz-CANAL_LEVEL+.38),"concrete",.022)
            if index and pass_index>=2:
                outer=bx+side*.23
                for i in range(22):
                    cy=y+(i/21-.5)*length
                    zz=ground(x,cy)+.055
                    box("Inspection walkway plate",(outer,cy,zz),(.42,.255,.039),"steel",.008)
                    if i%3==0:
                        box("Walkway end baluster",(outer+side*.193,cy,zz+.24),(.035,.044,.48),"dark")
        for i in (0,3,6,9,12):
            t=i/12; by=y+(t-.5)*length
            arch=math.sin(math.pi*t)**.83 if 0<t<1 else 0.
            h=ground(x,by)+.83+arch*(.70 if index else .47)
            bar("Overhead cross tie",(x-width,by,h),(x+width,by,h),(.056,.065),"bridge red")
        cy=y-length/2-.023
        panel("RED SPAN / 02" if index else "MAINTENANCE / 01",x,cy,ground(x,cy)+.806,1.17,.15,"dark",-1)
        slab("Bridge approach anti-skid",x,y-length*.54,1.40,.35,"gravel",.021)


def retaining_edge(solid):
    x,y,w,d,h=solid.x,solid.y,solid.sx,solid.sy,solid.height
    along_x=w>d
    length=max(w,d)
    count=math.ceil(length/1.24)
    for i in range(count):
        t0=i/count-.5
        t1=(i+1)/count-.5
        a,b=((x+t0*w,y),(x+t1*w,y)) if along_x else ((x,y+t0*d),(x,y+t1*d))
        za,zb=ground(*a),ground(*b)
        bar("Precast roadway boundary",(a[0],a[1],za+h*.27),(b[0],b[1],zb+h*.27),(min(w,d),h*.54),"concrete")
        bar("Weathered guard beam",(a[0],a[1],za+h*.84),(b[0],b[1],zb+h*.84),(.078,.090),"metal")
        cx,cy=(a[0]+b[0])/2,(a[1]+b[1])/2
        box("Guard slot upright",(cx,cy,ground(cx,cy)+h*.51),(.074,.089,h*.96),"steel",.006)


def solid(solid,pass_index):
    if solid.style=="garage":
        workshop(solid,pass_index)
    elif solid.style=="campus":
        faculty(solid,pass_index)
    elif solid.style=="pump":
        hydraulics(solid,pass_index)
    elif solid.style=="strata":
        cliff(solid,pass_index)
    elif solid.style in ("tree","grove"):
        foliage(solid,pass_index)
    elif solid.style=="bridge":
        bridge_rail(solid)
    elif solid.style=="guard":
        retaining_edge(solid)
    elif solid.id=="lookout-building" and pass_index>=3:
        lookout(solid)
    else:
        scene.block(solid)


def district(tile,pass_index):
    bridge_landmark(tile,pass_index)
    if scene.in_tile(tile,-37,-23):
        box("Arrival gate header",(-28.5,-22.56,1.24),(.33,2.68,.23),"roof",.021)
        box("Arrival gate inlay",(-28.671,-22.56,1.17),(.034,2.61,.034),"hazard")
        sign("Arrival marque","J I A L I N G   /   F I E L D   L A B",(-28.694,-22.55,1.228),(math.pi/2,0,-math.pi/2),.087,"inlet white")
        for index in range(8):
            slab("Training bay edge", -42.6+index*1.04,-25.79,.64,.052,"yellow",.018)
    if scene.in_tile(tile,25.5,15):
        for row in range(2):
            for col in range(9):
                if (row+col)%2==0:
                    slab("Circuit timing grid",28.4+row*.138,14.19+col*.200,.125,.185,"paint",.024)
        panel("RIVER CIRCUIT",28,21.10,ground(28,21.10)+1.28,3.3,.27,"dark",-1)
    if scene.in_tile(tile,-21.5,18):
        panel("OLD QUARRY / 04",-21.7,13.42,ground(-21.7,13.42)+1.03,2.33,.21,"dark",1)
    if scene.in_tile(tile,14,-24):
        panel("LOGISTICS / 05",14,-22.23,ground(14,-22.23)+2.15,4.1,.38,"oxide black",1)
    if pass_index>=2:
        shoulder_details(tile)
    if pass_index>=3:
        verge_dressing(tile)


def shoulder_details(tile):
    for key,route,width,style in ROADS:
        if key not in {"quarry","view","ridge","west-bend","service","east"}:
            continue
        rng=random.Random("route dress "+key)
        for arc in range(2,int(route.length)-1,2):
            x,y,heading=route.sample(arc+.18)
            if not scene.in_tile(tile,x,y):
                continue
            for side in (-1,1):
                outward=side*(width/2+.11)
                px=x-math.sin(heading)*outward
                py=y+math.cos(heading)*outward
                center=ground(px,py)
                if center<CANAL_LEVEL+.08 and px>11 and abs(py)<5:
                    continue
                for j in range(3):
                    h=rng.uniform(.030,.079)
                    tipx=px+rng.uniform(-.06,.06)
                    tipy=py+rng.uniform(-.06,.06)
                    mesh("Shoulder herb",[(tipx-.013,tipy,center),(tipx+.013,tipy,center),
                                          (tipx+.03,tipy+.024,center+h)],[(0,1,2)],"leaf bright")


def verge_dressing(tile):
    # Low plants and runoff marks sit beyond the road edge and below the sensor plane.
    for key,route,width,_ in ROADS:
        if key not in {"quarry","campus","view","east","service"}:
            continue
        rng=random.Random("bank clusters "+key)
        vertices=[]
        faces=[]
        for arc in range(3,int(route.length)-2,2):
            x,y,heading=route.sample(arc+.25)
            if not scene.in_tile(tile,x,y):
                continue
            direction=-1 if (arc//7)%2 else 1
            for cluster in range(5):
                inset=direction*(width/2+.16+rng.uniform(.035,.47))
                step=rng.uniform(-.29,.38)
                px=x-math.sin(heading)*inset+math.cos(heading)*step
                py=y+math.cos(heading)*inset+math.sin(heading)*step
                hz=ground(px,py)
                if px>11 and abs(py)<5 and hz<CANAL_LEVEL+.08:
                    continue
                for leaf in range(4):
                    bend=leaf*1.94+rng.random()*.45
                    r=rng.uniform(.018,.075)
                    h=rng.uniform(.028,.072)
                    v=len(vertices)
                    vertices.extend([(px-.01,py,hz),(px+.01,py,hz),
                        (px+math.cos(bend)*r,py+math.sin(bend)*r,hz+h)])
                    faces.append((v,v+1,v+2))
        if faces:
            mesh("Trail grasses",vertices,faces,"leaf ochre" if key=="quarry" else "leaf bright")


def distance_landscape(pass_index):
    """Extend the skyline beyond the collision envelope and hide the square cut."""
    if pass_index>=4:
        river_valley(pass_index)
        return
    if pass_index:
        wide_landscape(pass_index)
        return
    for side in (-1,1):
        sections=27
        vertices=[]
        for i in range(sections+1):
            y=-58+i*126/sections
            rim_x=48*side
            base=ground(rim_x,max(-36,min(36,y)))
            for band in range(5):
                distance=band/4
                x=(48+distance*48)*side
                ridged=(math.sin(y*.123+side*.7)+.36*math.sin(y*.276+band))*2.15
                value=base+distance*(7.2+ridged+band*.58)
                vertices.append((x,y,value))
        faces=[]
        for i in range(sections):
            for j in range(4):
                a=i*5+j
                face=(a,a+1,a+6,a+5)
                faces.append(face if side==1 else tuple(reversed(face)))
        bank=mesh("Folded hillside outside guardrail",vertices,faces,"near ridge")
        for face in bank.data.polygons:
            face.use_smooth=True
    for edge in ("south","north"):
        north=edge=="north"
        vertices=[]
        for i in range(33):
            x=-72+i*144/32
            for j in range(6):
                y=(36+j*8)*(1 if north else -1)
                end=ground(max(-48,min(48,x)),36 if north else -36)
                if j==0:
                    z=end
                elif north and j<4:
                    z=1.32 if j==3 else 1.51
                else:
                    z=end+j*.96+math.sin(x*.107+j)*1.5+math.sin(x*.25)*.80
                vertices.append((x,y,z))
        faces=[]
        for i in range(32):
            for j in range(5):
                a=i*6+j
                face=(a,a+6,a+7,a+1)
                faces.append(face if north else tuple(reversed(face)))
        bank=mesh("Extended valley / "+edge,vertices,faces,"near ridge")
        bank.data.materials.append(scene.M["river"])
        bank.data.materials.append(scene.M["middle ridge"])
        for face in bank.data.polygons:
            if north:
                face.material_index=1 if face.index%5 in (1,2) else 2 if face.index%5>2 else 0
            face.use_smooth=face.material_index!=1
def wide_landscape(pass_index):
    xs=list(range(-124,125,4))
    ys=list(range(-100,125,4))
    def height(x,y):
        px=max(-48,min(48,x)); py=max(-36,min(36,y))
        dx,dy=abs(x-px),abs(y-py)
        border=ground(px,py)
        distance=max(dx,dy)
        blend=min(1.,distance/13.)
        shape=math.sin(x*.092+y*.05)*2.55+math.cos(y*.161-x*.054)*1.22
        if x>48 and pass_index>=3 and abs(y)<9:
            mid=bank_center(48)+3.0*math.sin((x-48)*.063)
            cuts=max(0.,1-abs(y-mid)/5.7)**2
            return border+blend*(dx*.21+shape*.46)-cuts*min(5.2,dx*.51)
        if y>36:
            river_mid=52.8+3.8*math.sin(x*.047)
            ridge=max(0.,y-river_mid-10)
            flank=max(0.,abs(x)-70)*.16
            water=1.05 if abs(y-river_mid)<9.3 else 1.05+min(ridge*.61,18)+max(0,shape)*min(1,ridge/16)+flank
            return border+(water-border)*blend
        return border+blend*((.22*dx+.08*dy)+shape*min(1.,distance/10))
    vertices=[(x,y,height(x,y)) for y in ys for x in xs]
    faces=[]
    colors=[]
    stride=len(xs)
    for j,y in enumerate(ys[:-1]):
        for i,x in enumerate(xs[:-1]):
            if -48<=x<48 and -36<=y<36:
                continue
            a=j*stride+i
            faces.append((a,a+1,a+stride+1,a+stride))
            cx,cy=x+2,y+2
            river_mid=52.8+3.8*math.sin(cx*.047)
            colors.append(1 if cy>40 and abs(cy-river_mid)<10.25 and abs(cx)<75
                          else 2 if cy>65 else 0)
    rim=mesh("Continuous off-course river valley",vertices,faces,"near ridge")
    rim.data.materials.append(scene.M["river"])
    rim.data.materials.append(scene.M["middle ridge"])
    rim.data.materials.append(scene.M["land"])
    for face,index in zip(rim.data.polygons,colors):
        x,y,_=face.center
        close=max(abs(x)-48,abs(y)-36)<11
        face.material_index=(3 if close else (0 if pass_index>=2 and index==1 else index))
        face.use_smooth=face.material_index!=1
    if pass_index>=2:
        water=[]
        for index in range(93):
            x=-110+index*2.40
            y=52.8+3.8*math.sin(x*.047)
            for side in (-1,1):
                water.append((x,y+side*10.3,1.19))
        mesh("Jialing river surface",water,[(i,i+2,i+3,i+1) for i in range(0,len(water)-2,2)],"river")
    if pass_index>=3:
        outlet=[]
        for i in range(35):
            x=47.9+i*1.22
            y=bank_center(48)+3.0*math.sin((x-48)*.063)
            half=1.68+math.sin(i*.23)*.17
            outlet.extend([(x,y-half,CANAL_LEVEL-.018),(x,y+half,CANAL_LEVEL-.018)])
        mesh("Canal continuation outside park",outlet,[(i,i+2,i+3,i+1) for i in range(0,len(outlet)-2,2)],"river")
        outside_groves=[(-49.3,-31),(-51.5,-25),(-50.4,-19),(-51.2,-13),(-50.3,-4),(-51.9,3),
                        (-50.2,12),(-50.5,20),(-53.,27),(-48.9,33),(49.8,14),(51.4,21),
                        (50.,30),(46.8,-37.4),(39.4,-38.2),(30,-37.9),(20,-38.6),(11,-39.4),
                        (3,-38),(-7,-38.2),(-18,-38.2),(-26,-37.4),(-35,-38.4),(-46,-38.2)]
        for index,(x,y) in enumerate(outside_groves):
            for i in range(2 if index%5==0 else 1):
                cx=x-i*.9; cy=y+i*1.1
                foliage(SimpleNamespace(id="outside-"+str(index*2+i),x=cx,y=cy,z=height(cx,cy),
                    height=1.6+((index+3*i)%6)*.235,sx=.15),2)
    for terrace in range(3):
        for i in range(14):
            if (i+terrace)%5==2:
                continue
            x=-74+i*10.4+terrace*2.7
            y=73.+terrace*9.8+math.sin(i*1.39)*2.1
            if not abs(x)<86:
                continue
            z=height(x,y)
            width=1.4+(i*3%5)*.26
            h=1.75+(i*11%7)*.39
            box("Ridge neighbourhood silhouette",(x,y,z+h*.36),(width,1.48,h),"middle ridge",.023)
            if pass_index>=2:
                box("Foundation band",(x,y,z-.38),(width+.10,1.62,1.55),"near ridge")
            if i%3==1:
                roof("Ridge secondary volume",x,y,z+h*.88,width*.53,1.03,.11,"middle ridge")


def river_valley(pass_index):
    """Continue the site's watercourse into a meander with three wooded ridge lines."""
    xs=list(range(-160,181,4))
    ys=list(range(-128,197,4))
    if pass_index>=5:
        xs=sorted(set(xs)|set(range(48,99,2)))
        ys=sorted(set(ys)|set(range(-8,55,2)))

    def river_at(x):
        return 51.5+6.3*math.sin((x+8)*.041)-46/(1+math.exp(-(x-87)*.065))

    def water_distance(x,y):
        return abs(y-river_at(x))

    def outlet_at(x):
        return bank_center(48)+.89*(x-48)+1.82*math.sin((x-48)*.12)

    def topography(x,y):
        px=max(-48,min(48,x)); py=max(-36,min(36,y))
        dx,dy=abs(x-px),abs(y-py)
        distance=max(dx,dy)
        border=ground(px,py)
        blend=min(distance/15.,1.)
        water=water_distance(x,y)
        wash=math.sin(.075*x+.093*y)*1.23+math.cos(.175*x-.039*y)*.52
        if y>river_at(x):
            foothill=max(0.,water-7.)
            main=foothill*.36+ max(0.,math.sin(.054*x+.038*y))*min(20.,foothill*.39)
            ridge=main+max(0.,math.sin(.109*x-.033*y))*min(9.,foothill*.17)
        else:
            ridge=min(13.,.25*dx+.10*dy)*min(1.,max(0.,(water-7.)/15.))
        river_floor=6.5 if pass_index==4 else 8.1+math.sin(.079*x)*.8
        low=.15+min(1.7,max(0.,water-river_floor)*.32)
        landscape=low+ridge+wash*min(1.,max(0.,water-6)/10.)
        blended=border*(1.-blend)+landscape*blend
        if 48<=x<98 and y<54:
            from_outlet=abs(y-outlet_at(x))
            if pass_index==4:
                carve=max(0.,1.-from_outlet/5.9)*blend
            else:
                carve=(1.-smoothstep(3.1,6.8,from_outlet))*smoothstep(48.,53.,x)
            return blended*(1.-carve)+.14*carve
        return blended

    points=[(x,y,topography(x,y)) for y in ys for x in xs]
    faces=[]
    stride=len(xs)
    for row,y in enumerate(ys[:-1]):
        for column,x in enumerate(xs[:-1]):
            if -48<=x<48 and -36<=y<36:
                continue
            i=row*stride+column
            faces.append((i,i+1,i+stride+1,i+stride))
    landscape=mesh("Folded river valley",points,faces,"land")
    if pass_index>=5:
        color_ridges(landscape,water_distance)
    else:
        for surface in ("near ridge","middle ridge","far ridge","sand fill"):
            landscape.data.materials.append(scene.M[surface])
        for face in landscape.data.polygons:
            x,y,z=face.center
            offset=max(abs(x)-48,abs(y)-36)
            faceted=math.sin(.122*x+.171*y)*.35 + .2*math.sin(.28*x)
            if water_distance(x,y)<8 and z<1.4:
                face.material_index=4
            elif offset<8+faceted*11:
                face.material_index=0
            elif y>116+faceted*20 or offset>72+faceted*17:
                face.material_index=3
            elif y>river_at(x)+18+faceted*30 or offset>43+faceted*19:
                face.material_index=2
            else:
                face.material_index=1
            face.use_smooth=True

    water=[]
    for x in range(-160,181,2):
        center=river_at(x)
        for side in (-1,1):
            bank=8.9+1.5*math.sin(.079*x)+.8*math.sin(.17*x+side)
            water.append((x,center+side*bank,.43))
    mesh("Jialing meander",water,[(i,i+2,i+3,i+1) for i in range(0,len(water)-2,2)],"river")
    outlet=[]
    for i in range(42):
        x=47.9+i*1.2
        y=outlet_at(x)
        width=2.4+.28*math.sin(i*.31)
        outlet.extend([(x,y-width,.465),(x,y+width,.465)])
        if water_distance(x,y)<2:
            break
    mesh("Outlet to Jialing",outlet,[(i,i+2,i+3,i+1) for i in range(0,len(outlet)-2,2)],"river")

    # Woodland follows the gullies and bank terraces. No new collision volumes are introduced.
    clumps=[(-54,-30,8,8),(-56,-16,8,5),(-58,0,9,10),(-61,13,8,8),(-58,29,9,10),
            (-37,40,12,4),(-22,41,7,5),(3,41,11,4),(35,38,9,5),(62,-23,9,12),
            (55,21,8,6),(59,30,8,8),(27,-42,15,5),(-16,-45,16,7),(-35,-45,11,6),
            (-59,65,18,5),(-16,66,19,5),(34,66,15,7),(61,57,13,7),(91,35,18,8)]
    rng=random.Random("Jialing riverside woodland")
    points=[]
    faces=[]
    swatches=[]
    for cx,cy,rx,ry in clumps:
        for _ in range(28):
            a=rng.random()*math.tau
            t=math.sqrt(rng.random())
            x,y=cx+math.cos(a)*rx*t,cy+math.sin(a)*ry*t
            if (abs(x)<48.16 and abs(y)<36.16) or water_distance(x,y)<9:
                continue
            z=topography(x,y)
            height=rng.uniform(.7,2.8)
            radius=height*rng.uniform(.28,.45)
            start=len(points)
            theta=rng.random()*math.tau
            for band,(r,h) in enumerate(((.24,.12),(.94,.39),(1.,.63),(.59,.82),(.14,1.))):
                for j in range(6):
                    phi=j*math.tau/6+theta+band*.29
                    factor=rng.uniform(.79,1.22)*r*radius
                    points.append((x+math.cos(phi)*factor,y+math.sin(phi)*factor,z+height*h))
            crown=rng.choices((0,1,2,3),(5,4,2,1))[0]
            for band in range(4):
                for j in range(6):
                    k=start+band*6+j
                    n=start+band*6+(j+1)%6
                    faces.append((k,n,n+6,k+6))
                    swatches.append(crown)
            faces.append(tuple(range(start+24,start+30)))
            swatches.append(crown)
    crowns=mesh("Woodland clumps along valley contours",points,faces,"leaf")
    for surface in ("leaf blue","leaf bright","leaf ochre"):
        crowns.data.materials.append(scene.M[surface])
    for face,index in zip(crowns.data.polygons,swatches):
        face.material_index=index
        face.use_smooth=True


def color_ridges(landscape,water_distance):
    """Blend shore, woodland and aerial perspective without stepped material borders."""
    material=scene.bpy.data.materials.new("JA / River valley ground")
    material.use_nodes=True
    shader=material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=.94
    vertex_color=material.node_tree.nodes.new("ShaderNodeVertexColor")
    vertex_color.layer_name="Contour color"
    material.node_tree.links.new(vertex_color.outputs["Color"],shader.inputs["Base Color"])
    landscape.data.materials[0]=material
    values=landscape.data.color_attributes.new(name="Contour color",type="BYTE_COLOR",domain="POINT")

    def mix(a,b,f):
        return tuple(x+(y-x)*f for x,y in zip(a,b))

    for value,vertex in zip(values.data,landscape.data.vertices):
        x,y,z=vertex.co
        from_park=max(abs(x)-48,abs(y)-36)
        variation=.55+.21*math.sin(.119*x+.091*y)+.17*math.cos(.23*x-.104*y)
        pasture=mix((.069,.103,.052),(.130,.162,.083),variation)
        foothills=mix((.063,.092,.085),(.108,.139,.107),variation)
        sand=mix((.155,.139,.097),(.227,.203,.146),variation)
        shore=(1.-smoothstep(6.8,12.6,water_distance(x,y)))*(1.-smoothstep(.42,1.7,z))
        distance=smoothstep(4,30,from_park)
        base=mix(mix(pasture,foothills,distance),sand,shore)
        valley_haze=smoothstep(28,112,from_park)*.79
        color=mix(base,(.181,.261,.281),valley_haze)
        value.color=(*color,1.)
    for face in landscape.data.polygons:
        face.use_smooth=True
