"""Original, tileable PBR swatches for the Jialing map."""
import json

import bpy
import numpy as np


SURFACES = {
    "road": ((.225,.236,.235),.70,.12,"bitumen",3.3),
    "path": ((.36,.355,.32),.79,.14,"bitumen",2.25),
    "gravel": ((.37,.35,.285),.89,.20,"rock",3.2),
    "concrete": ((.55,.53,.47),.76,.16,"cast",2.5),
    "light concrete": ((.65,.616,.548),.78,.13,"cast",2.8),
    "curb": ((.56,.535,.485),.78,.16,"cast",2.2),
    "sandstone": ((.49,.42,.338),.87,.28,"rock",1.8),
    "rock": ((.36,.343,.298),.88,.26,"rock",2.2),
    "bridge red": ((.52,.225,.155),.59,.17,"oxide",1.6),
    "brick": ((.39,.269,.211),.83,.19,"brick",1.35),
    "land": ((.318,.370,.245),.88,.19,"earth",17.5),
    "grass": ((.303,.355,.228),.92,.19,"earth",17.5),
    "light grass": ((.340,.380,.238),.89,.17,"earth",17.5),
    "river": ((.154,.319,.314),.37,.06,"water",2.7),
}

UV_METRES = {name: spec[4] for name,spec in SURFACES.items()}

PALETTE = {
    "paint":((.83,.85,.795),.72,0.), "yellow":((.85,.55,.132),.64,0.),
    "dark":((.024,.040,.038),.75,.15), "steel":((.13,.175,.17),.57,.38),
    "metal":((.16,.20,.187),.49,.5), "roof":((.065,.092,.092),.65,.37),
    "copper roof":((.168,.219,.178),.69,.38), "copper":((.34,.198,.113),.62,.16),
    "glass":((.027,.056,.061),.26,.36), "slate":((.103,.131,.12),.85,0.),
    "leaf":((.081,.158,.075),.87,0.),"leaf blue":((.071,.143,.100),.88,0.),
    "leaf bright":((.159,.233,.091),.88,0.),"wood":((.187,.133,.091),.88,0.),
    "near ridge":((.143,.220,.209),.93,0.),"middle ridge":((.184,.284,.302),.97,0.),
    "far ridge":((.267,.365,.407),.96,0.),"waterline":((.105,.205,.184),.45,.05),
    "inlet white":((.76,.714,.57),.77,0.),"oxide black":((.068,.078,.063),.82,0.),
    "hazard":((.59,.32,.092),.65,0.),"leaf ochre":((.239,.195,.076),.9,0.),
    "reflector":((.68,.663,.511),.35,.13),"sand fill":((.407,.366,.278),.9,0.),
}


def field(n, rng, frequency):
    """Small deterministic Fourier fields make non-repeating features tile cleanly."""
    coords = np.arange(n,dtype=np.float32)/n * np.pi*2
    x,y = np.meshgrid(coords,coords)
    result=np.zeros((n,n),dtype=np.float32)
    for _ in range(7):
        k,l=rng.integers(1,frequency+1,size=2)
        result+=np.sin(x*k+y*l*rng.choice((-1,1))+rng.random()*np.pi*2)
    return result/7


def image(folder,name,data,space):
    target=folder/(name+".png")
    n=data.shape[0]
    if data.ndim==2:
        data=np.repeat(data[...,None],3,axis=2)
    rgba=np.concatenate((np.clip(data,0,1),np.ones((n,n,1),dtype=np.float32)),axis=2)
    asset=bpy.data.images.new(name,width=n,height=n,alpha=False)
    asset.colorspace_settings.name=space
    asset.pixels.foreach_set(rgba.astype(np.float32,copy=False).ravel())
    asset.filepath_raw=str(target)
    asset.file_format="PNG"
    asset.save()
    asset.pack()
    return asset


def material(name,color,rough,metal=0.):
    mat=bpy.data.materials.new("JA / "+name)
    mat.use_nodes=True
    mat.diffuse_color=(*color,1)
    shader=mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value=(*color,1)
    shader.inputs["Roughness"].default_value=rough
    shader.inputs["Metallic"].default_value=metal
    return mat,shader


def textures(folder,pass_index):
    folder.mkdir(parents=True,exist_ok=True)
    results={}
    n=384
    maps={}
    for index,(name,(color,rough,strength,family,_)) in enumerate(SURFACES.items()):
        shared={"light concrete":"concrete","curb":"concrete","grass":"land","light grass":"land",
                "path":"road","gravel":"rock","sandstone":"rock"}
        if name in shared and shared[name] in maps:
            color_texture,rough_texture,normal_texture=maps[shared[name]]
        else:
            rng=np.random.default_rng(4070+index)
            broad=field(n,rng,6)
            mid=field(n,rng,24)
            grain=rng.normal(0,.34,size=(n,n)).astype(np.float32)
            variation=broad*.13+mid*.12+grain*.058
            relief=mid*.028+grain*.018
            if family=="earth" and pass_index>=2:
                variation=broad*.075+mid*.055+grain*.027
            if family=="water":
                s=np.arange(n)/n * np.pi*2
                x,y=np.meshgrid(s,s)
                relief=np.sin(y*19+np.sin(x*4)+mid*2)*.05 + np.sin(y*29-x*6)*.024
                variation=broad*.095+relief*.55
            if family=="brick":
                u,v=np.meshgrid(np.arange(n)/n,np.arange(n)/n)
                row=(v*10).astype(int)
                course=(v*10)%1
                joint=(u*5+(row%2)*.5)%1
                mortar=(course<.095)|(joint<.055)
                variation+=np.where(mortar,.22,-.04)
                relief+=np.where(mortar,-.11,.018)
            if family=="cast" and pass_index>=2:
                variation+=np.minimum(0,broad)*.24
                relief+=broad*.013
            if family in ("oxide","rock") and pass_index>=2:
                fractures=np.clip(np.abs(mid*2)-.27,0,.8)
                variation-=fractures*.17
                relief+=fractures*.022
            r=np.clip(rough+variation*.65,.21,.96)
            slope_x=(np.roll(relief,-1,axis=1)-np.roll(relief,1,axis=1))*strength
            slope_y=(np.roll(relief,-1,axis=0)-np.roll(relief,1,axis=0))*strength
            norm=np.sqrt(slope_x*slope_x+slope_y*slope_y+1.)
            normal=np.stack((.5-slope_x/norm*.5,.5-slope_y/norm*.5,.5+.5/norm),axis=2)
            base=np.clip(np.asarray(color)[None,None,:]*(1.+variation[...,None]),0,1)
            color_texture=image(folder,name+"-base",base,"sRGB")
            rough_texture=image(folder,name+"-roughness",r,"Non-Color")
            normal_texture=image(folder,name+"-normal",normal,"Non-Color")
            maps[name]=(color_texture,rough_texture,normal_texture)
        mat,shader=material(name,color,rough,.29 if family=="oxide" else .02)
        nodes=mat.node_tree.nodes
        links=mat.node_tree.links
        for target,asset,location in (("Base Color",color_texture,(-620,170)),("Roughness",rough_texture,(-620,-110)),
                                      ("Normal",normal_texture,(-620,-390))):
            node=nodes.new("ShaderNodeTexImage")
            node.image=asset
            node.location=location
            if target=="Normal":
                normal_map=nodes.new("ShaderNodeNormalMap")
                normal_map.location=(-280,-190)
                normal_map.inputs["Strength"].default_value=1.25 if family=="water" else .85
                links.new(node.outputs["Color"],normal_map.inputs["Color"])
                links.new(normal_map.outputs["Normal"],shader.inputs["Normal"])
            else:
                links.new(node.outputs["Color"],shader.inputs[target])
        results[name]=mat
    for name,(color,rough,metal) in PALETTE.items():
        results[name]=material(name,color,rough,metal)[0]
    (folder/"README.json").write_text(json.dumps({"origin":"Original CARLAB procedural textures","seed":4070,
                                                  "size":n,"surfaces":list(maps)},indent=2),encoding="utf-8")
    return results
