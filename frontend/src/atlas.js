import { elevation } from './terrain.js';

const C = {
  backdrop:'#283830',grid:'#e2eed90c',grass:'#394c3e',outline:'#6c8171',
  road:'#849487',main:'#ccd2a8',building:'#1e2926',accent:'#e0f396',
};

export class Atlas {
  constructor(canvas,map,large=false) {
    this.canvas=canvas;
    this.map=map;
    this.large=large;
    this.base=document.createElement('canvas');
    this.base.width=canvas.width;
    this.base.height=canvas.height;
    this.scale=Math.min(this.base.width/104,this.base.height/82);
    this.paddingX=(canvas.width-96*this.scale)/2;
    this.paddingY=(canvas.height-72*this.scale)/2;
    this.baseMap();
  }

  world(x,y) {
    return [this.paddingX+(x+48)*this.scale,this.paddingY+(36-y)*this.scale];
  }

  convert(clientX,clientY) {
    const r=this.canvas.getBoundingClientRect();
    const x=(clientX-r.left)*this.canvas.width/r.width;
    const y=(clientY-r.top)*this.canvas.height/r.height;
    return [(x-this.paddingX)/this.scale-48,36-(y-this.paddingY)/this.scale];
  }

  baseMap() {
    const g=this.base.getContext('2d'), [left,top]=this.world(-48,36);
    g.fillStyle=C.backdrop;
    g.fillRect(0,0,this.base.width,this.base.height);
    const gradient=g.createLinearGradient(0,top,0,top+72*this.scale);
    gradient.addColorStop(0,'#495e51');
    gradient.addColorStop(.6,C.grass);
    gradient.addColorStop(1,'#354c3a');
    g.fillStyle=gradient;
    g.fillRect(left,top,96*this.scale,72*this.scale);
    const terrain=this.map.terrain;
    for(let y=-36;y<36;y++) for(let x=-48;x<48;x++) {
      const z=elevation(terrain,x+.5,y+.5);
      const [px,py]=this.world(x,y+1);
      if (x>=11 && Math.abs(y+.5)<6 && z<terrain.canalLevel) {
        g.fillStyle='#487779';
      } else {
        const band=Math.floor(z*2);
        const light=20+band*1.85;
        g.fillStyle='hsl('+String(146-band*1.9)+' 17% '+String(light)+'%)';
      }
      g.fillRect(px-.1,py-.1,this.scale+.25,this.scale+.25);
    }
    g.fillStyle='#355363';
    g.fillRect(left,0,96*this.scale,top);
    for(let x=-48;x<=48;x+=6) {
      const [px,py]=this.world(x,36);
      g.fillStyle=C.grid;
      g.fillRect(px,py,1,72*this.scale);
    }
    for(let y=-36;y<=36;y+=6) {
      const [px,py]=this.world(-48,y);
      g.fillStyle=C.grid;
      g.fillRect(px,py,96*this.scale,1);
    }
    for(const solid of this.map.solids) {
      if (solid.style==='tree'||solid.style==='grove') continue;
      const [x,y]=this.world(solid.x-solid.sx/2,solid.y+solid.sy/2);
      g.fillStyle=solid.style==='guard'?C.outline:C.building;
      g.fillRect(x,y,Math.max(1.2,solid.sx*this.scale),Math.max(1.2,solid.sy*this.scale));
    }
    for(const [name,points,width] of this.map.roads) {
      g.beginPath();
      g.lineCap='round';
      g.lineJoin='round';
      for(let i=0;i<points.length;i++) {
        const xy=this.world(...points[i]);
        if(i) g.lineTo(...xy); else g.moveTo(...xy);
      }
      g.lineWidth=Math.max(2,width*this.scale*.79);
      const branch=['quarry','canal','service','west-bend'].includes(name);
      g.strokeStyle=['campus','works','ring','runway'].includes(name)?C.main:branch?'#d1aa77':C.road;
      g.stroke();
    }
    if(this.large) {
      g.fillStyle='#c4d0bf';
      g.font='600 16px Microsoft YaHei UI, sans-serif';
      g.textAlign='center';
      for(const [x,y,name] of this.map.sites) {
        const [px,py]=this.world(x,y);
        g.fillText(name,px,py-7);
      }
      const x=left+12,y=top+72*this.scale-12;
      g.fillStyle='#1f3129d6';
      g.fillRect(x-6,y-24,10*this.scale+24,30);
      g.beginPath();
      for(const metre of [0,5,10]) {
        g.moveTo(x+metre*this.scale,y);
        g.lineTo(x+metre*this.scale,y-6);
      }
      g.moveTo(x,y);g.lineTo(x+10*this.scale,y);
      g.lineWidth=1.25;
      g.strokeStyle='#e3eedc';
      g.stroke();
      g.font='12px Consolas, monospace';
      g.textAlign='left';
      g.fillText('10 m',x+10*this.scale-17,y-10);
    }
  }

  draw(state,layout) {
    const g=this.canvas.getContext('2d');
    g.drawImage(this.base,0,0);
    if(this.large && state.mode==='free') {
      for(const [x1,y1,x2,y2] of this.map.editAreas) {
        const [a,b]=this.world(Math.min(x1,x2),Math.max(y1,y2));
        const [c,d]=this.world(Math.max(x1,x2),Math.min(y1,y2));
        g.fillStyle='#e0f39652';
        g.strokeStyle='#e0f396bd';
        g.setLineDash([4,4]);
        g.fillRect(a,b,c-a,d-b);
        g.strokeRect(a,b,c-a,d-b);
        g.setLineDash([]);
      }
    }
    for(let i=0;i<this.map.jobs.length;i++) {
      const [x,y]=this.world(...this.map.jobs[i].pose);
      g.beginPath();
      g.arc(x,y,this.large?9:5.2,0,Math.PI*2);
      g.fillStyle=i<=state.progress?C.accent:'#a2afa1';
      g.fill();
      if(this.large) {
        g.fillStyle='#242e25';
        g.font='bold 10px Consolas';
        g.textAlign='center';
        g.textBaseline='middle';
        g.fillText(i+1,x,y);
      }
    }
    for (const item of layout) {
      const [x,y]=this.world(item.x,item.y);
      g.fillStyle=['start','gate','finish'].includes(item.kind)?'#e1f19b':'#ff9d65';
      g.fillRect(x-3,y-3,6,6);
    }
    const [x,y]=this.world(state.car.x,state.car.y);
    g.save();
    g.translate(x,y);
    g.rotate(-state.car.yaw);
    g.beginPath();
    g.moveTo(11,0);
    g.lineTo(-7,-6);
    g.lineTo(-4,0);
    g.lineTo(-7,6);
    g.closePath();
    g.fillStyle='#ffb27b';
    g.shadowBlur=11;
    g.shadowColor='#ffb27b';
    g.fill();
    g.restore();
  }
}
