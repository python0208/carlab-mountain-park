const at=id => document.getElementById(id);
const fixed=(value,places=3) => Number(value).toFixed(places);
const direction={front:'前向',rear:'后向',left:'左侧',right:'右侧'};
const cameraTitle={front:'前视相机',rear:'后视相机'};
const degrees=radians => radians*180/Math.PI;

function rows(id,values) {
  at(id).replaceChildren(...values.map(columns => {
    const row=document.createElement('tr');
    for (const value of columns) {
      const cell=document.createElement('td');
      cell.textContent=value;
      row.append(cell);
    }
    return row;
  }));
}

function drawRadar(radar) {
  const canvas=at('radar-plot'), ctx=canvas.getContext('2d');
  const x0=canvas.width/2,y0=canvas.height-22;
  const range=radar.max_range_m || 8;
  const sweep=(radar.fov_deg || 70)*Math.PI/360;
  const scale=(y0-13)/range;
  const point=(distance,angle) => [x0-Math.sin(angle)*distance*scale,y0-Math.cos(angle)*distance*scale];
  ctx.clearRect(0,0,canvas.width,canvas.height);
  ctx.strokeStyle='#557066';
  ctx.fillStyle='#a6b8ad';
  ctx.font='11px monospace';
  for (let radius=2;radius<=range;radius+=2) {
    ctx.beginPath();
    ctx.arc(x0,y0,radius*scale,-Math.PI/2-sweep,-Math.PI/2+sweep);
    ctx.stroke();
    const [x,y]=point(radius,-sweep);
    ctx.fillText(String(radius)+' m',x+6,y);
  }
  for (const angle of [-sweep,0,sweep]) {
    ctx.beginPath();
    ctx.moveTo(x0,y0);
    ctx.lineTo(...point(range,angle));
    ctx.stroke();
  }
  ctx.fillText('前向',x0-11,y0+15);
  ctx.fillText('左',x0-78,y0+15);
  ctx.fillText('右',x0+72,y0+15);
  for (const [index,hit] of (radar.sample?.detections || []).entries()) {
    const [x,y]=point(hit.range_m,hit.azimuth_rad);
    ctx.fillStyle=hit.range_rate_mps<0?'#f5b78d':'#c8e797';
    ctx.beginPath();
    ctx.arc(x,y,3.5,0,2*Math.PI);
    ctx.fill();
    ctx.fillText(String(index+1),x+6,y-4);
  }
}

export class Instruments {
  constructor(viewKey) {
    this.viewKey=viewKey;
    this.media=new Map();
    this.frozen=false;
    this.lastDraw=0;
    at('sensor-freeze').onclick=() => {
      if(!this.snapshot) return;
      this.frozen=!this.frozen;
      at('sensor-freeze').textContent=this.frozen?'恢复实时':'冻结';
      at('sensor-freeze').setAttribute('aria-pressed',String(this.frozen));
      if(!this.frozen) this.render(this.latest,true);
      else this.updateClock();
    };
    at('sensor-export').onclick=() => this.exportSnapshot();
  }

  updateClock() {
    const {time,running,paused}=this.snapshot;
    const status=this.frozen?'监视器已冻结':paused?'仿真暂停':running?'实时':'最近一组数据';
    at('sensor-clock').textContent=status+' · 仿真 '+fixed(time,2)+' s';
  }

  render(payload,force=false) {
    if(!payload) return;
    this.latest=payload;
    if(this.frozen||(!force && performance.now()-this.lastDraw<235)) return;
    this.lastDraw=performance.now();
    const s=payload.state;
    const cameras=Object.fromEntries(Object.entries(s.devices).map(([name,enabled]) =>
      [name,{enabled,frame:payload.cameraMetadata?.[name] ?? null}]));
    const sonar=Object.fromEntries(Object.keys(direction).map(name => [name,s.ranges[name] ?? null]));
    this.snapshot={time:s.time,running:s.running,paused:s.paused,cameras,ultrasonic:sonar,
      radar:s.radar,odometry:payload.odometry ?? null,dynamics:payload.dynamics ?? null,
      drillResult:s.drillResult,debug:payload.debug.map(({name,frame_id})=>({name,frame_id}))};
    this.updateClock();
    at('sensor-export').disabled=false;
    at('sensor-status').textContent=Object.entries(cameras).map(([name,entry]) =>
      cameraTitle[name]+' '+(!entry.enabled?'关闭':entry.frame?'已收到图像':'等待首帧')).join('　·　');
    rows('sonar-rows',Object.entries(sonar).map(([name,reading]) => [
      direction[name], !reading?'关闭':reading.valid?'有回波':'无回波',
      reading?.valid?fixed(reading.distance_m)+' m':'—',reading?fixed(reading.time,2)+' s':'—'
    ]));
    const sample=s.radar.sample;
    const summary='量程 '+s.radar.max_range_m+' m · 视场 '+s.radar.fov_deg+'° · 采样 '+s.radar.rate_hz+' Hz';
    const reading=!s.radar.enabled?'关闭':!sample?'等待首帧':
      '帧 '+sample.frame_id+' · '+fixed(sample.time,2)+' s · '+sample.detections.length+' 个检测';
    at('radar-meta').textContent=summary+' ｜ '+reading;
    rows('radar-rows',sample?.detections.map((hit,index) => [
      index+1,fixed(hit.range_m),fixed(degrees(hit.azimuth_rad),1),fixed(hit.range_rate_mps)
    ]) || []);
    drawRadar(s.radar);
    const odo=payload.odometry;
    at('odometry-meta').textContent=odo?'前向 '+fixed(odo.forward_m)+' m · 左向 '+fixed(odo.left_m)+
      ' m · 航向 '+fixed(degrees(odo.heading_rad),1)+'° · 车速 '+fixed(odo.speed_mps,2)+' m/s':'等待里程计数据';
    const motion=payload.dynamics;
    at('dynamics-meta').textContent=motion?[
      motion.grounded?(motion.slipping?'侧滑':'接地'):'腾空',
      '横向 '+fixed(motion.lateral_speed_mps)+' m/s','偏航 '+fixed(motion.yaw_rate_rps)+' rad/s',
      '高度 '+fixed(motion.height_above_ground_m)+' m','垂直速度 '+fixed(motion.vertical_speed_mps)+' m/s',
    ].join(' · '):'等待动力学量测';
    at('sensor-json').textContent=JSON.stringify(this.snapshot,null,2);
    this.renderPictures(payload);
  }

  exportSnapshot() {
    if(!this.snapshot) return;
    const json=JSON.stringify(this.snapshot,null,2)+'\n';
    const url=URL.createObjectURL(new Blob([json],{type:'application/json'}));
    const a=document.createElement('a');
    a.href=url;
    a.download='carlab-sensors-'+fixed(this.snapshot.time,2)+'s.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url),1000);
  }

  renderPictures(payload) {
    const views=[...Object.entries(payload.frames).map(([name,version]) => ['photo',name,version,cameraTitle[name]]),
      ...payload.debug.map(item => ['stage',item.name,item.id,item.name])];
    at('debug-instrument').hidden=!payload.debug.length;
    const ids=new Set(views.map(([type,name]) => type+'/'+name));
    for (const [id,item] of this.media) {
      if(ids.has(id)) continue;
      item.figure.remove();
      if(item.url) URL.revokeObjectURL(item.url);
      this.media.delete(id);
    }
    for (const [type,name,version,title] of views) {
      const id=type+'/'+name;
      let item=this.media.get(id);
      if(!item) {
        const figure=document.createElement('figure');
        const img=document.createElement('img');
        const caption=document.createElement('figcaption');
        img.alt=title;
        caption.textContent=title;
        figure.append(img,caption);
        at(type==='photo'?'sensor-photos':'debug-photos').append(figure);
        item={figure,img,caption};
        this.media.set(id,item);
      }
      if(item.loading||item.version===version) continue;
      item.loading=true;
      fetch('/api/'+type+'/'+encodeURIComponent(name),{headers:{'X-Park-View':this.viewKey}})
        .then(async response => {
          if(!response.ok||response.status===204) return;
          const blob=await response.blob();
          if(this.frozen||this.media.get(id)!==item) return;
          const frame=response.headers.get('x-frame');
          const elapsed=response.headers.get('x-time');
          const actual=response.headers.get(type==='photo'?'x-frame':'x-version');
          item.version=actual===null?version:Number(actual);
          if(item.url) URL.revokeObjectURL(item.url);
          item.url=URL.createObjectURL(blob);
          item.img.src=item.url;
          item.caption.textContent=title+(frame===null?'':' · 帧 '+frame)+
            (elapsed===null?'':' · '+fixed(elapsed,2)+' s');
        }).catch(console.error).finally(() => {item.loading=false;});
    }
  }
}
