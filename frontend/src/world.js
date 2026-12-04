import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { elevation } from './terrain.js';
import { PlayerCamera } from './player-camera.js';
import { trainingGeometry } from './training-geometry.js';

const loader = new GLTFLoader();
const vehicles = new Map();

function vehicleAsset(index) {
  if (!vehicles.has(index)) {
    vehicles.set(index,loader.loadAsync('/assets/car-' + index + '.glb').then(file => file.scene).catch(error => {
      vehicles.delete(index);
      throw error;
    }));
  }
  return vehicles.get(index);
}
const deltaAngle = (a,b) => Math.atan2(Math.sin(b-a),Math.cos(b-a));
const vec = (x,y,z) => new THREE.Vector3(x,z,-y);
const cameraStep = 100;
const roadLift = .007;

function setupRenderer(garage=false) {
  const renderer = new THREE.WebGLRenderer({antialias:true, alpha:garage, powerPreference:'high-performance'});
  renderer.setPixelRatio(Math.min(garage?1.5:1.42,window.devicePixelRatio));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = garage?1.04:1.02;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  return renderer;
}

function lightScene(scene, renderer, garage=false) {
  const room = new RoomEnvironment();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const texture = pmrem.fromScene(room,.06);
  scene.environment = texture.texture;
  scene.environmentIntensity = garage?.60:.35;
  room.dispose();
  pmrem.dispose();
  scene.add(new THREE.HemisphereLight(garage?0xd9e8ff:0xd2edff,0x717c63,garage?.91:1.02));
  const sun = new THREE.DirectionalLight(garage?0xffeee0:0xffe6c6,garage?2.8:2.16);
  if(garage) {
    const rim=new THREE.DirectionalLight(0x9ad1ff,2.1);
    rim.position.set(-1,.28,-1);
    scene.add(rim);
  }
  sun.position.set(-3,8,6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(garage?768:1024,garage?768:1024);
  const d = garage?.68:8;
  Object.assign(sun.shadow.camera,{left:-d,right:d,top:d,bottom:-d,near:.1,far:38});
  sun.shadow.normalBias = garage?.004:.025;
  sun.shadow.bias = -.00025;
  scene.add(sun,sun.target);
  return {sun,texture};
}

function shadowMesh(root, enabled=true) {
  root.traverse(object => {
    if (object.isMesh) {
      object.castShadow = enabled;
      object.receiveShadow = true;
    }
  });
}

function dressTerrain(root) {
  const styles=new Set(['road','path','land','grass','light grass','concrete','light concrete','gravel','rock','sandstone','slate','river']);
  root.traverse(obj => {
    if(!obj.isMesh) return;
    for(const mat of Array.isArray(obj.material)?obj.material:[obj.material]) {
      if(!styles.has(mat.name)||mat.userData.grain) continue;
      mat.userData.grain=true;
      mat.onBeforeCompile=shader => {
        shader.vertexShader='varying vec2 vPaving;\n'+shader.vertexShader.replace(
          '#include <worldpos_vertex>','#include <worldpos_vertex>\nvPaving = (modelMatrix * vec4(transformed, 1.0)).xz;');
        const surface=mat.name==='river'?
          'float swell = sin(vPaving.y * 21.0 + sin(vPaving.x * 4.9) + sin(vPaving.y * 4.3 + vPaving.x));\n'+
          'diffuseColor.rgb *= 0.9 + smoothstep(.22, .92, swell) * .25;' :
          'vec2 grainP = floor(vPaving * 84.0); float grain = fract(sin(dot(grainP, vec2(12.9898,78.233)))*43758.5453);\n'+
          'grain = mix(grain, .5, smoothstep(.32, 1.3, max(length(dFdx(vPaving)), length(dFdy(vPaving)))*84.0));\n'+
          'float broad = sin(vPaving.x*1.56)*sin(vPaving.y*1.13);\n'+
          'diffuseColor.rgb *= 0.93 + 0.17*grain + 0.063*broad;';
        shader.fragmentShader='varying vec2 vPaving;\n'+shader.fragmentShader.replace(
          '#include <color_fragment>','#include <color_fragment>\n'+surface);
      };
      mat.customProgramCacheKey=() => mat.name==='river'?'park-water':'park-terrain';
    }
  });
}

function place(object, car) {
  object.position.set(car.x,car.z+roadLift,-car.y);
  object.rotation.set(car.roll || 0,car.yaw,car.pitch || 0,'YXZ');
}

function meshWith(geometry,color) {
  return new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({color,roughness:.73}));
}

function worldProp(data) {
  const group = new THREE.Group();
  const {sx,sy,height,style} = data;
  if (style === 'cone') {
    const base = meshWith(new THREE.BoxGeometry(sx,.035,sy),0x232a2c);
    base.position.y=.0175;
    const body = meshWith(new THREE.CylinderGeometry(.018,sx*.39,height-.03,12),0xf65522);
    body.position.y=(height+.03)/2;
    const band = meshWith(new THREE.CylinderGeometry(.033,.050,.042,12,1,true),0xf0e9da);
    band.position.y=.15;
    group.add(base,body,band);
  } else {
    const wall=meshWith(new THREE.BoxGeometry(sx,height,sy),0xe36a31);
    wall.position.y=height/2;
    group.add(wall);
    for (let i=0;i<5;i++) {
      const band=meshWith(new THREE.BoxGeometry(sx+.002,height*.31,sy*.093),0xf3e9ce);
      band.position.set(0,height*.67,-sy*.4+i*sy*.20);
      group.add(band);
    }
  }
  shadowMesh(group);
  return group;
}

function label(text, marker=false) {
  const canvas=document.createElement('canvas');
  canvas.width=512;
  canvas.height=104;
  const ctx=canvas.getContext('2d');
  ctx.fillStyle=marker?'#25352b':'#242f2a';
  ctx.beginPath();
  ctx.roundRect(12,9,488,86,17);
  ctx.fill();
  ctx.strokeStyle=marker?'#d9f18b':'#a9b7a1';
  ctx.lineWidth=2;
  ctx.stroke();
  ctx.fillStyle=marker?'#e6f7b9':'#e5ecdf';
  ctx.font='600 47px Microsoft YaHei UI, sans-serif';
  ctx.textAlign='center';
  ctx.textBaseline='middle';
  ctx.fillText(text,256,54,450);
  const texture=new THREE.CanvasTexture(canvas);
  texture.colorSpace=THREE.SRGBColorSpace;
  const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,transparent:true,depthTest:!marker}));
  sprite.scale.set(marker?.96:2.15,marker?.196:.44,1);
  return sprite;
}

export class World {
  constructor(container,map,onPacket,drills) {
    this.map=map;
    this.drills=drills;
    this.art=map.art;
    this.mapPrefix=this.art?.prefix||'/assets';
    this.ground=(x,y) => elevation(map.terrain,x,y);
    this.host=container;
    this.packet=onPacket;
    this.state=null;
    this.objects=new Map();
    this.marks=new THREE.Group();
    this.labels=new THREE.Group();
    this.carType=0;
    this.pendingType=0;
    this.capture=[0,0];
    this.revision=0;
    this.initial=true;
    this.renderer=setupRenderer();
    this.scene=new THREE.Scene();
    this.scene.background=new THREE.Color(this.art?0xb6cbd0:0xcbdcd8);
    this.scene.fog=new THREE.FogExp2(this.art?0xafc3c4:0xbdcfcb,.014);
    this.camera=new THREE.PerspectiveCamera(49,1,.035,185);
    this.playerCamera=new PlayerCamera(this.camera,container,map,this.ground);
    this.sensor=new THREE.PerspectiveCamera(68,4/3,.014,32);
    this.target=new THREE.WebGLRenderTarget(320,240,{depthBuffer:true});
    this.target.texture.colorSpace=THREE.SRGBColorSpace;
    this.pixels=new Uint8Array(320*240*4);
    this.frame=document.createElement('canvas');
    this.frame.width=320; this.frame.height=240;
    this.ctx=this.frame.getContext('2d');
    this.framePixels=this.ctx.createImageData(320,240);
    this.car=new THREE.Group();
    this.scene.add(this.car,this.labels,this.marks);
    this.host.append(this.renderer.domElement);
    this.lighting=lightScene(this.scene,this.renderer);
    if (this.art) {
      this.renderer.shadowMap.autoUpdate=false;
      this.renderer.shadowMap.needsUpdate=true;
      this.lighting.sun.color.setHex(0xffdfb9);
      this.lighting.sun.intensity=2.35;
    }
    this.tiles=map.chunks.map(tile => ({...tile,asset:null,pending:null,distance:Infinity}));
    for (const [x,y,name] of map.sites) {
      const billboard=label(name);
      billboard.position.copy(vec(x,y,this.ground(x,y)+1.55));
      this.labels.add(billboard);
    }
    this.resize();
    this.observer=new ResizeObserver(() => this.resize());
    this.observer.observe(container);
    this.last=performance.now();
    requestAnimationFrame(now => this.render(now));
  }

  resize() {
    const w=this.host.clientWidth,h=this.host.clientHeight;
    this.renderer.setSize(w,h,false);
    this.camera.aspect=w/Math.max(h,1);
    this.camera.updateProjectionMatrix();
  }

  async loadTile(tile) {
    if (!tile.pending) {
      tile.pending=loader.loadAsync(this.mapPrefix+'/'+tile.id+'.glb').then(file => {
        tile.asset=file.scene;
        shadowMesh(tile.asset);
        dressTerrain(tile.asset);
        this.scene.add(tile.asset);
        tile.detail=tile.asset.getObjectByName('JA_NEAR_DETAIL');
        this.updateTileVisibility(tile);
        if (this.art) this.renderer.shadowMap.needsUpdate=true;
      }).catch(error => {
        tile.pending=null;
        console.error(error);
        throw error;
      });
    }
    return tile.pending;
  }

  async ready(car,index) {
    const skyline=loader.loadAsync(this.mapPrefix+'/horizon.glb').then(file => this.scene.add(file.scene));
    await Promise.all([this.setCar(index),this.stream(car,true),skyline]);
  }

  stream(car, first=false) {
    const mode=this.playerCamera.mode;
    const loaded=[];
    for (const tile of this.tiles) {
      const [a,b,c,d]=tile.bounds;
      tile.distance=Math.hypot(Math.max(a-car.x,car.x-c,0),Math.max(b-car.y,car.y-d,0));
      this.updateTileVisibility(tile);
      if ((mode==='field'||tile.distance<(first?19:mode==='survey'?82:39)) && !tile.asset) loaded.push(this.loadTile(tile));
    }
    return Promise.all(loaded);
  }

  updateTileVisibility(tile,sensor=false) {
    if (!tile.asset) return;
    const mode=sensor?'chase':this.playerCamera.mode;
    tile.asset.visible=mode==='field'||tile.distance<(mode==='survey'?82:45);
    if (tile.detail) tile.detail.visible=mode==='chase'&&tile.distance<(this.art?.near_detail_m || 19);
  }

  async setCar(index) {
    if (this.carType===index || this.pendingType===index) return;
    this.pendingType=index;
    const model=(await vehicleAsset(index)).clone(true);
    if (this.pendingType!==index) return;
    this.car.clear();
    this.car.add(model);
    shadowMesh(model);
    this.wheels=['fl','fr','rl','rr'].map(p => model.getObjectByName('wheel_'+p)).filter(Boolean);
    this.steers=['fl','fr'].map(p => model.getObjectByName('steer_'+p)).filter(Boolean);
    this.carType=index;
    this.pendingType=0;
  }

  update(payload) {
    const s=payload.state;
    this.setCar(s.vehicle).catch(console.error);
    if (!this.state || Math.hypot(this.state.car.x-s.car.x,this.state.car.y-s.car.y)>1.05) this.initial=true;
    this.state=s;
    this.generation=payload.generation;
    this.syncDrill(s.drill);
    this.syncObjects(s.objects);
    this.syncMarkers(s,payload.layout);
  }

  syncDrill(id) {
    if (this.drillId===id) return;
    if (this.drillField) {
      this.scene.remove(this.drillField);
      const materials=new Set();
      this.drillField.traverse(part => {
        if (part.isMesh) {part.geometry.dispose();materials.add(part.material);}
      });
      materials.forEach(material => material.dispose());
      this.drillField=null;
    }
    this.drillId=id;
    if (id) {
      this.drillField=trainingGeometry(this.drills[id],this.ground);
      this.scene.add(this.drillField);
    }
  }

  syncObjects(items) {
    const ids=new Set(items.map(item => item.id));
    for (const [id,object] of this.objects) {
      if (!ids.has(id)) {
        this.scene.remove(object);
        if (object.userData.disposable) object.traverse(mesh => {
          if (mesh.isMesh) {mesh.geometry.dispose(); mesh.material.dispose();}
        });
        this.objects.delete(id);
      }
    }
    for (const obj of items) {
      let mesh=this.objects.get(obj.id);
      const shape=[obj.style,obj.sx,obj.sy,obj.height].join('/');
      if (mesh && mesh.userData.shape!==shape) {
        this.scene.remove(mesh);
        mesh.traverse(node => {if(node.isMesh){node.geometry.dispose();node.material.dispose();}});
        this.objects.delete(obj.id);
        mesh=null;
      }
      if (!mesh) {
        mesh=obj.style==='vehicle'?new THREE.Group():worldProp(obj);
        mesh.userData.shape=shape;
        this.objects.set(obj.id,mesh);
        this.scene.add(mesh);
        if (obj.style==='vehicle') {
          const parent=mesh;
          vehicleAsset(2).then(asset => {
            const copy=asset.clone(true);
            copy.position.x=-this.map.vehicleSpec.body_center_m;
            shadowMesh(copy);
            parent.add(copy);
          }).catch(console.error);
        } else mesh.userData.disposable=true;
      }
      place(mesh,obj);
    }
  }

  syncMarkers(state,layout) {
    const key=JSON.stringify([state.job,state.drill,state.stage,state.progress,state.mode,state.outcome,layout,state.gate]);
    if (key===this.markerKey) return;
    this.markerKey=key;
    for (const child of [...this.marks.children]) {
      child.material?.map?.dispose();
      child.material?.dispose();
      if (child.isMesh) child.geometry.dispose();
      this.marks.remove(child);
    }
    const markers=[];
    if (state.drill) {
      const [left,lower,right,upper,title]=this.drills[state.drill].zones[state.drill==='jump'&&state.stage===2?1:0];
      markers.push([(left+right)/2,(lower+upper)/2,title,state.outcome==='passed']);
    } else if (state.job===0) {
      const points=[[-36,-23,'前进标记'],[-37.2,-23,'倒车标记'],[-33.4,-21.1,'交接区'],[-33.4,-21.1,'松键停稳']];
      if (!state.outcome) markers.push(points[state.stage]);
    } else if (state.mode==='travel' && state.progress<6) {
      const job=this.map.jobs[state.progress];
      markers.push([job.pose[0],job.pose[1],job.title]);
    }
    if (state.mode==='free') {
      const points=['start','gate','finish'].flatMap(kind => layout.filter(i => i.kind===kind));
      markers.push(...points.map((item,index) => [item.x,item.y,
        item.kind==='start'?'起点':item.kind==='finish'?'终点':'检查点 '+index,index<state.gate]));
    }
    for (const [x,y,text,passed] of markers) {
      const marker=label(text,true);
      marker.position.copy(vec(x,y,this.ground(x,y)+.72));
      const ring=new THREE.Mesh(new THREE.RingGeometry(.29,.35,40),
        new THREE.MeshBasicMaterial({color:passed?0x86aa91:0xf44747,side:THREE.DoubleSide}));
      ring.rotation.x=-Math.PI/2;
      ring.position.copy(vec(x,y,this.ground(x,y)+.029));
      this.marks.add(marker,ring);
    }
  }

  drawCamera(index,generation,now) {
    this.capture[index]=now;
    const car=this.state.car;
    const mount=this.map.vehicleSpec.camera[index===0?'front':'rear'];
    const transform=new THREE.Quaternion().setFromEuler(new THREE.Euler(car.roll,car.yaw,car.pitch,'YXZ'));
    const offset=new THREE.Vector3(mount.x,mount.z,-mount.y).applyQuaternion(transform);
    this.sensor.position.copy(offset.add(vec(car.x,car.y,car.z+roadLift)));
    const aim=new THREE.Vector3(Math.cos(mount.yaw),-.23,-Math.sin(mount.yaw)).applyQuaternion(transform).add(this.sensor.position);
    this.sensor.up.set(0,1,0).applyQuaternion(transform);
    this.sensor.lookAt(aim);
    this.car.visible=false;
    this.marks.visible=false;
    this.labels.visible=false;
    const fog=this.scene.fog.density;
    this.scene.fog.density=.014;
    const shadowUpdate=this.renderer.shadowMap.autoUpdate;
    this.renderer.shadowMap.autoUpdate=false;
    for (const tile of this.tiles) this.updateTileVisibility(tile,true);
    this.renderer.setRenderTarget(this.target);
    this.renderer.render(this.scene,this.sensor);
    this.renderer.readRenderTargetPixels(this.target,0,0,320,240,this.pixels);
    this.renderer.setRenderTarget(null);
    this.renderer.shadowMap.autoUpdate=shadowUpdate;
    for (const tile of this.tiles) this.updateTileVisibility(tile);
    this.scene.fog.density=fog;
    this.car.visible=this.marks.visible=this.labels.visible=true;
    for (let row=0;row<240;row++) {
      this.framePixels.data.set(this.pixels.subarray(row*1280,(row+1)*1280),(239-row)*1280);
    }
    this.ctx.putImageData(this.framePixels,0,0);
    const revision=++this.revision;
    this.frame.toBlob(blob => {if(blob) this.packet(index,generation,revision,blob);},'image/jpeg',.79);
  }

  render(now) {
    requestAnimationFrame(time => this.render(time));
    if (!this.state || document.hidden) return;
    const dt=Math.min(.06,(now-this.last)/1000);
    this.last=now;
    const target=this.state.car;
    const blend=1-Math.exp(-dt*21);
    if (this.initial || !this.current) {
      this.current={...target};
    } else {
      for (const k of ['x','y','z','pitch','roll']) this.current[k]+=(target[k]-this.current[k])*blend;
      this.current.yaw+=deltaAngle(this.current.yaw,target.yaw)*blend;
    }
    const car=this.current;
    place(this.car,car);
    this.wheels?.forEach(wheel => {wheel.rotation.z-=target.speed_mps*dt/this.map.vehicleSpec.wheel_radius_m;});
    this.steers?.forEach(pivot => {pivot.rotation.y=target.steering_rad;});
    this.playerCamera.update(car,dt,this.initial,this.workspace);
    this.scene.fog.density=this.playerCamera.mode==='field'?.0048:.014;
    this.initial=false;
    const sun=this.lighting.sun;
    const lx=Math.round(car.x*8)/8, ly=Math.round(car.y*8)/8;
    sun.target.position.copy(vec(lx,ly,car.z));
    sun.position.copy(this.art?vec(lx-7.8,ly-6.4,car.z+10):vec(lx-3.5,ly-4.2,car.z+8));
    if(this.art&&(!this.lastShadow||now-this.lastShadow>90)) {
      this.lastShadow=now;
      this.renderer.shadowMap.needsUpdate=true;
    }
    if (!this.lastStream || now-this.lastStream>280) {
      this.stream(car).catch(console.error);
      this.lastStream=now;
    }
    this.renderer.render(this.scene,this.camera);
    if (this.state.running && !this.state.paused) {
      for (let index=0;index<2;index++) {
        if (this.state.devices[index===0?'front':'rear'] && now-this.capture[index]>=cameraStep) {
          this.drawCamera(index,this.generation,now);
        }
      }
    }
  }
}

export class Garage {
  constructor(host) {
    this.host=host;
    this.renderer=setupRenderer(true);
    this.scene=new THREE.Scene();
    this.lighting=lightScene(this.scene,this.renderer,true);
    this.lighting.sun.position.set(-.35,.85,.40);
    this.camera=new THREE.PerspectiveCamera(36,1,.02,10);
    this.car=new THREE.Group();
    this.scene.add(this.car);
    const stand=meshWith(new THREE.CylinderGeometry(.27,.287,.022,64),0x263536);
    stand.position.set(.105,-.013,0);
    stand.receiveShadow=true;
    this.scene.add(stand);
    this.host.append(this.renderer.domElement);
    this.loop=now => {
      this.handle=requestAnimationFrame(this.loop);
      const {clientWidth:w,clientHeight:h}=this.host;
      if (!w || !h) return;
      this.renderer.setSize(w,h,false);
      this.camera.aspect=w/h;
      this.camera.updateProjectionMatrix();
      const rotation=.7+Math.sin(now*.00035)*.46;
      this.camera.position.set(.12+Math.cos(rotation)*.74,.36,Math.sin(rotation)*.74);
      this.camera.lookAt(.043,.072,.09);
      this.renderer.render(this.scene,this.camera);
    };
    this.handle=requestAnimationFrame(this.loop);
  }

  async show(index) {
    this.index=index;
    const asset=(await vehicleAsset(index)).clone(true);
    if (this.index!==index) return;
    this.car.clear();
    this.car.add(asset);
    shadowMesh(asset);
  }

  close() {
    this.index=0;
    cancelAnimationFrame(this.handle);
    this.renderer.dispose();
    this.lighting.texture.dispose();
    this.host.replaceChildren();
  }
}
