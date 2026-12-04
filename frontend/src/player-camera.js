import { MathUtils, Vector3 } from 'three';

const {clamp, degToRad}=MathUtils;
const presets={
  chase:{back:1.50,side:.77,height:.72,lookHeight:.27,zoom:[.65,2.5],minPitch:.08},
  survey:{back:7.8,side:4.4,height:10.4,lookHeight:.01,zoom:[.60,1.9],minPitch:.24},
  field:{eye:new Vector3(-20,79,45),look:new Vector3(0,1,2),zoom:[.42,1.16],minPitch:.48},
};
const chaseLead=.53;

export class PlayerCamera {
  constructor(camera,host,map,ground) {
    this.camera=camera;
    this.host=host;
    this.ground=ground;
    this.size=map.size;
    this.mode='chase';
    this.eye=new Vector3();
    this.look=new Vector3();
    this.target=new Vector3();
    this.direction=new Vector3();
    this.pan=new Vector3();
    this.reset();
  }

  setMode(mode) {
    this.mode=mode;
    this.reset();
  }

  reset() {
    this.yaw=0;
    this.pitch=0;
    this.zoom=1;
    this.pan.set(0,0,0);
  }

  orbit(dx,dy) {
    const preset=presets[this.mode];
    const pitch=preset.eye?Math.atan2(preset.eye.y-preset.look.y,
      Math.hypot(preset.eye.x-preset.look.x,preset.eye.z-preset.look.z)):
      Math.atan2(preset.height-preset.lookHeight,Math.hypot(preset.back+chaseLead,preset.side));
    const yaw=this.yaw-dx*.007;
    this.yaw=Math.atan2(Math.sin(yaw),Math.cos(yaw));
    this.pitch=clamp(this.pitch+dy*.005,preset.minPitch-pitch,1.42-pitch);
  }

  scale(delta) {
    const [min,max]=presets[this.mode].zoom;
    this.zoom=clamp(this.zoom*Math.exp(delta*.0013),min,max);
  }

  panOverview(dx,dy) {
    this.camera.getWorldDirection(this.direction);
    this.direction.y=0;
    this.direction.normalize();
    const [width,depth]=this.size;
    const perPixel=2*this.camera.position.distanceTo(this.look)*Math.tan(degToRad(this.camera.fov/2))
      /Math.max(1,this.host.clientHeight);
    const {x,z}=this.direction;
    this.pan.x=clamp(this.pan.x+(z*dx+x*dy)*perPixel,-width/2,width/2);
    this.pan.z=clamp(this.pan.z+(-x*dx+z*dy)*perPixel,-depth/2,depth/2);
  }

  update(car,dt,initial,workspace) {
    const preset=presets[this.mode];
    const field=this.mode==='field';
    if (field) {
      this.target.copy(preset.look).add(this.pan);
      this.eye.copy(preset.eye).add(this.pan);
    } else {
      const c=Math.cos(car.yaw),s=Math.sin(car.yaw);
      const lead=chaseLead*Math.max(0,1-Math.abs(this.yaw)/1.15);
      this.target.set(car.x+lead*c,car.z+preset.lookHeight,-car.y-lead*s);
      this.eye.set(car.x-preset.back*c-preset.side*s,car.z+preset.height,-car.y+preset.back*s-preset.side*c);
    }
    const {x,y,z}=this.eye.sub(this.target);
    const horizontal=Math.hypot(x,z);
    const distance=Math.hypot(horizontal,y)*this.zoom;
    const heading=Math.atan2(z,x)+this.yaw;
    const pitch=clamp(Math.atan2(y,horizontal)+this.pitch,preset.minPitch,1.42);
    const radius=distance*Math.cos(pitch);
    this.eye.set(Math.cos(heading)*radius,Math.sin(pitch)*distance,Math.sin(heading)*radius).add(this.target);

    const blend=initial?1:1-Math.exp(-dt*10);
    this.look.lerp(this.target,blend);
    this.camera.position.lerp(this.eye,blend);
    const position=this.camera.position;
    const ground=this.ground(position.x,-position.z);
    position.y=Math.max(position.y,ground+.24);
    this.camera.lookAt(this.look);
    const offset=workspace&&!field&&this.host.clientWidth>760?7.7:0;
    this.camera.near=field?Math.min(12,distance*.18,(position.y-ground)*.65):this.mode==='survey'?.48:.09;
    this.camera.filmOffset+=(offset-this.camera.filmOffset)*Math.min(1,dt*9);
    this.camera.updateProjectionMatrix();
  }
}
