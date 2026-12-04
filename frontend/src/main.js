import './style.css';
import { EditorView, basicSetup } from 'codemirror';
import { keymap, placeholder } from '@codemirror/view';
import { indentWithTab } from '@codemirror/commands';
import { python } from '@codemirror/lang-python';
import { World, Garage } from './world.js';
import { Atlas } from './atlas.js';
import { Instruments } from './instruments.js';
import manual from '../../examples/manual.py?raw';
import patrol from '../../examples/patrol.py?raw';
import works from '../../examples/works.py?raw';
import parking from '../../examples/parking.py?raw';
import follow from '../../examples/follow.py?raw';
import brake from '../../examples/brake.py?raw';
import manualHttp from '../../examples/manual_http.py?raw';
import sensorProbe from '../../examples/sensor_probe.py?raw';
import drift from '../../examples/drift.py?raw';
import jump from '../../examples/jump.py?raw';

const $=id => document.getElementById(id);
const carList=[
  ['巡山 01','白橙训练车，附带前后视相机、超声波与毫米波雷达。','初始车辆'],
  ['勘路 02','深绿勘测车，带外露护板、铜色细节和车顶载具支架。','施工委托奖励'],
  ['凌峰 03','银蓝旗舰车，配备低位座舱、贯通尾灯与宽体轮拱。','全部委托奖励'],
];
const garageSteps=['向前驶过白线','倒车退过标记','转向进入黄色交接区','松开按键并停稳'];
const slotName={manual:'键盘驾驶',patrol:'沿线巡检',works:'施工绕行',parking:'搜位入库',follow:'弯道跟车',brake:'紧急制动',free:'自由程序'};
const examples=[
  {source:manual,hint:'运行后点击游戏画面。W/S 前进和倒车，A/D 左右转向，也支持方向键。'},
  {source:patrol,hint:'自动沿线巡检。在传感器页可以看前视图、道路二值化和左右白线中心。'},
  {source:works,hint:'自动识别橙色围挡。同一份代码可用于两套施工布置。'},
  {source:parking,hint:'用左侧超声波查找空位，随后自动倒车并停车。日志会显示搜到的车位。'},
  {source:follow,hint:'用实时雷达的距离、相对速度和方位完成弯道跟车。'},
  {source:brake,hint:'根据实时雷达距离和闭合速度触发制动，随后保持停车。'},
];
const drillExamples={
  drift:{source:drift,hint:'从动力学读数识别侧滑，反打并降低速度，观察恢复过程。'},
  jump:{source:jump,hint:'用速度和方向控制起跳，从 grounded 的变化判断落地，再停车。'},
};
const text=(id,value) => {if($(id).textContent!==String(value)) $(id).textContent=value;};
const el=(tag,value,cls) => {
  const item=document.createElement(tag);
  if(value!==undefined) item.textContent=value;
  if(cls) item.className=cls;
  return item;
};
const button=(value,action,filled=false) => {
  const control=el('button',value,'button '+(filled?'filled':'ghost'));
  control.addEventListener('click',action);
  return control;
};
const option=(value,title) => {const item=el('option',title);item.value=value;return item;};
const number=(x,d=2) => Number(x??0).toFixed(d);
let world,minimap,atlas,instruments,model,preview=1,data,viewKey,parkMap,editor,slot,tab='code';
let ws,connected=false,keys=new Set(),payload,galleryReward=false,freeSlot='manual';
let toastTimer,actionSignature,slotSignature,atlasSignature,layoutSignature,lastHud=0;
let hasAnnouncedReward=false;
let exampleIndex=0;
const drafts=new Map();

function toast(message) {
  text('toast',message);
  $('toast').hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(() => {$('toast').hidden=true;},2950);
}

function send(data) {
  if(ws?.readyState===WebSocket.OPEN) ws.send(JSON.stringify(data));
}

function gameFocus() {
  return document.activeElement===$('world') && document.hasFocus() && !document.hidden;
}

function sendKeys() {
  const captured=gameFocus();
  if(!captured) keys.clear();
  send({kind:'keys',captured,codes:[...keys]});
}

function focusWorld() {
  $('world').focus({preventScroll:true});
  sendKeys();
}

function restorePlayFocus() {
  if(document.querySelector('dialog[open]')) return;
  if($('drawer').hidden) focusWorld();
  else if(tab==='code') editor.focus();
  else $('drawer-close').focus();
}

function captureCamera(index,generation,revision,image) {
  if(ws?.readyState!==WebSocket.OPEN || ws.bufferedAmount>180_000) return;
  const header=new DataView(new ArrayBuffer(9));
  header.setUint8(0,index);
  header.setUint32(1,generation);
  header.setUint32(5,revision);
  ws.send(new Blob([header.buffer,image]));
}

async function request(action,values={}) {
  const response=await fetch('/api/control',{
    method:'POST',headers:{'Content-Type':'application/json','X-Park-View':viewKey},
    body:JSON.stringify({action,...values}),
  });
  const json=await response.json();
  if(!response.ok) throw new Error(json.detail || '操作失败');
  apply(json,true);
  return json;
}

function call(action,options={},after) {
  return request(action,options).then(json => {after?.(json);return json;}).catch(error => {
    toast(error.message);
    if($('atlas').open) text('challenge-status',error.message);
    return null;
  });
}

function currentDraft() {
  if(editor && slot) drafts.set(slot,editor.state.doc.toString());
}

function showSlot(value,force=false) {
  if(!force && slot===value) return;
  currentDraft();
  slot=value;
  const saved=data.codes[value];
  const source=drafts.get(value) ?? (value==='manual'&&payload.manualReady&&!saved?.trim()?manual:saved ?? '');
  editor.dispatch({changes:{from:0,to:editor.state.doc.length,insert:source}});
  $('code-slot').value=value;
  const name=value.startsWith('practice:')?value.slice(9)+'-example':value.startsWith('free:')?value.slice(5):value;
  text('code-file',name+'.py');
}

function renderSlots() {
  const free=payload.state.mode==='free';
  const slots=free?['manual','free',...new Set([...Object.keys(data.codes),...drafts.keys()].filter(key => key.startsWith('free:')))]
    :[payload.slot];
  const signature=slots.join('|');
  if(signature!==slotSignature) {
    slotSignature=signature;
    $('code-slot').replaceChildren(...slots.map(name => option(name,name.startsWith('practice:')
      ?(data.drills[payload.state.drill]||parkMap.jobs[payload.state.job]).title+' · 试跑':slotName[name]||name.slice(5))));
  }
  $('create-code').hidden=!free;
  const desired=free && slots.includes(freeSlot)?freeSlot:slots[0];
  showSlot(desired);
}

function openDrawer(next=true) {
  $('drawer').hidden=!next;
  world.workspace=next;
  $('park').classList.toggle('drawer-visible',next);
  $('drawer-toggle').setAttribute('aria-expanded',String(next));
  if(next) {
    keys.clear();
    if(tab==='code') editor.focus();
    else $('drawer-close').focus();
    sendKeys();
  } else focusWorld();
}

function setTab(name) {
  tab=name;
  for(const control of document.querySelectorAll('[data-tab]')) {
    const active=control.dataset.tab===name;
    control.setAttribute('aria-selected',String(active));
    $('tab-'+control.dataset.tab).hidden=!active;
  }
  if(name==='sensors') refreshMedia(true);
}

function activeExample() {
  if(payload.state.drill) return payload.state.drill;
  if(payload.state.job!==null) return payload.state.job;
  return slot==='manual'?0:-1;
}

function renderExamples() {
  const example=drillExamples[exampleIndex]||examples[exampleIndex];
  text('example-title',(data.drills[exampleIndex]||parkMap.jobs[exampleIndex]).title);
  text('example-hint',example.hint);
  $('keyboard-options').hidden=exampleIndex!==0;
  text('example-source',exampleSource(exampleIndex));
  $('example-load').disabled=activeExample()!==exampleIndex;
  const choice=(title,index) => {
    const item=button(title,() => {exampleIndex=index;renderExamples();});
    item.dataset.example=String(index);
    item.setAttribute('aria-pressed',String(index===exampleIndex));
    return item;
  };
  $('example-list').replaceChildren(...examples.map((_,index) => choice(parkMap.jobs[index].title,index)));
  $('drill-list').replaceChildren(...Object.entries(data.drills).map(([id,drill]) => choice(drill.title,id)));
}

function exampleSource(index) {
  if(index===0&&$('keyboard-implementation').value==='http') return manualHttp;
  return (drillExamples[index]||examples[index]).source;
}

function putEditorSource(source) {
  editor.dispatch({changes:{from:0,to:editor.state.doc.length,insert:source}});
  currentDraft();
  setTab('code');
  openDrawer();
}

function loadExample(index) {
  const source=exampleSource(index);
  $('example-dialog').close();
  putEditorSource(source);
}
function travelAfter(outcome) {
  if(outcome==='passed' && payload.state.progress>=parkMap.jobs.length && payload.state.job===5) {
    openGarage(3,true);
    return;
  }
  call('travel',{},focusWorld);
}

function jobDescription(state) {
  if(state.drill) return data.drills[state.drill].title;
  if(state.job!==null) return parkMap.jobs[state.job].title;
  return state.mode==='free'?'开放探索':state.progress===6?'园区已通关':'驶往下个委托';
}

function renderMission(state) {
  const index=state.job??state.progress;
  const job=data.drills[state.drill]||parkMap.jobs[index];
  text('section-no',state.drill?'操控练习':state.mode==='free'?'FREE DRIVE':
    (payload.practice?'试跑 · ':'')+String(Math.min(index+1,6)).padStart(2,'0')+' / 06');
  text('mission-title',jobDescription(state));
  const tag=state.outcome==='passed'?(state.drill?'练习完成':'委托完成'):state.outcome==='again'?'通过一套':state.outcome==='failed'?'等待重试'
    :state.paused?'已暂停':payload.runningSlot==='manual'&&payload.manualReady?'键盘驾驶':
      state.running?'正在运行':payload.manualReady?'键盘就绪':'等待程序';
  text('mission-status',tag);
  const helper=state.mode==='free'?'自由调用全部传感器，打开园区地图布置挑战。'
    :state.mode==='travel'?(job?'驾驶前往'+job.site+'，到达后接取「'+job.title+'」。':'所有委托已完成，可以进入开放世界。')
    :job.goal;
  text('mission-goal',state.message || helper);
  $('drill-metrics').hidden=!state.drill;
  const result=state.drillResult;
  if(state.drill==='drift') {
    text('drill-metrics','连续侧滑 '+number(result.slip_s)+' / 0.28 s\n稳定恢复 '+number(result.recovery_s)+' / 0.36 s');
  }
  if(state.drill==='jump') {
    const measure=state.stage===2||result.landing_x_m!==null?
      ' · 跳距 '+number(result.jump_distance_m)+' m':' · 高度 '+number(payload.dynamics.height_above_ground_m)+' m';
    text('drill-metrics','腾空 '+number(result.air_time_s)+' s'+measure);
  }
  const sig=JSON.stringify([state.job,state.drill,state.mode,state.stage,state.progress,state.outcome,state.paused,state.running,state.available[index],payload.practice]);
  if(sig===actionSignature) return;
  actionSignature=sig;
  const lines=state.job===0?garageSteps.map((item,stage) => {
    const done=state.outcome==='passed'||stage<state.stage;
    const node=el('div',undefined,'step-line'+(done?' done':stage===state.stage?' current':''));
    node.append(el('i',done?'✓':String(stage+1).padStart(2,'0')),el('span',item));
    return node;
  }):[];
  if(job && !lines.length) {
    const details=el('div',undefined,'step-line');
    details.append(el('i','◎'),el('span',job.site+' · '+job.device));
    lines.push(details);
  }
  $('mission-steps').replaceChildren(...lines);
  const actions=[];
  if(state.paused) {
    actions.push(button('继续',() => call('resume',{},focusWorld),true));
    actions.push(button('回到起点',() => call('retry',{},() => openDrawer())));
  }
  else if(state.outcome==='passed' && payload.practice) actions.push(button('再试一次',() => call('retry',{},() => openDrawer()),true));
  else if(state.outcome==='passed') actions.push(button(state.progress===6&&state.job===5?'领取奖励':'继续探索',() => travelAfter('passed'),true));
  else if(state.outcome==='again') actions.push(button('开始第二套',() => call('retry',{},() => openDrawer()),true));
  else if(state.outcome==='failed') {
    actions.push(button('重试委托',() => call('retry',{},() => openDrawer()),true));
    if(!payload.practice) actions.push(button('返回道路',() => call('travel',{},focusWorld)));
  } else if(state.mode==='travel' && state.available[index]) {
    actions.push(button('接取委托',() => call('job',{index},() => openDrawer()),true));
  } else if(state.mode==='travel' && state.progress===6) {
    actions.push(button('进入开放世界',() => call('free',{},focusWorld),true));
  } else if(!state.running) {
    actions.push(button('打开编辑器',() => openDrawer(),true));
    actions.push(button('回到起点',() => call('retry',{},focusWorld)));
  } else {
    actions.push(button('暂停',() => call('pause'),true));
    if(state.mode==='free') actions.push(button('布置挑战',openAtlas));
  }
  if(state.mode==='free' && !state.running) actions.push(button('布置挑战',openAtlas));
  if(payload.practice) actions.push(button('退出试跑',() => call('practice-end')));
  $('mission-actions').replaceChildren(...actions);
  const rows=parkMap.jobs.map((item,i) => {
    const row=el('li');
    const title=el('div',item.title);title.append(el('small',item.site));
    row.append(el('span',String(i+1).padStart(2,'0')),title,el('span',i<state.progress?'已完成':i===state.progress?'进行中':'尚未解锁'));
    return row;
  });
  $('job-list').replaceChildren(...rows);
}

function renderAtlas(state) {
  if(!$('atlas').open) return;
  atlas.draw(state,payload.layout);
  const sig=[state.mode,state.progress,state.running,payload.runningSlot,payload.practice,...state.available].join(':');
  if(sig!==atlasSignature) {
    atlasSignature=sig;
    $('atlas-sites').replaceChildren(...parkMap.jobs.map((job,index) => {
      const item=button(String(index+1).padStart(2,'0')+' · '+job.title,() => {
        const done=() => {$('atlas').close();if(state.mode==='free') focusWorld();else openDrawer();};
        call(state.mode==='free'?'visit':'job',{index},done);
      });
      item.disabled=payload.practice||(state.mode==='free'?state.running&&payload.runningSlot!=='manual':!state.available[index]);
      return item;
    }));
  }
  const list=payload.layouts.join('|');
  if(list!==layoutSignature) {
    layoutSignature=list;
    $('load-layout').replaceChildren(option('','载入挑战'),...payload.layouts.map(name => option(name,name)));
  }
  $('challenge-area').hidden=state.mode!=='free';
  const gates=payload.layout.filter(item => ['start','gate','finish'].includes(item.kind)).length;
  if(!state.running && state.challengeTime===null) text('challenge-status',payload.layout.length+' / 32 件道具');
  else text('challenge-status',state.challengeTime!==null?'挑战完成 · '+number(state.challengeTime)+' 秒':('检查点 '+state.gate+' / '+gates));
}

function openAtlas() {
  if(!$('atlas').open) $('atlas').showModal();
  sendKeys();
  renderAtlas(payload.state);
}

function garageCards() {
  const state=payload.state;
  const [name,details]=carList[preview-1];
  text('car-index',String(preview).padStart(2,'0'));
  text('car-title',name);
  const chassis=parkMap.vehicleSpec;
  text('car-text',details+' 车长 '+number(chassis.length_m*100,1)+' cm · 轴距 '+number(chassis.wheelbase_m*100,0)+' cm');
  const unlocked=state.unlocked.includes(preview);
  $('use-car').disabled=!unlocked || (!galleryReward && state.vehicle===preview);
  text('use-car',!unlocked?'尚未解锁':galleryReward?'启用旗舰车并进入开放世界':state.vehicle===preview?'当前车辆':'使用这辆车');
  $('garage-list').replaceChildren(...carList.map((entry,i) => {
    const card=button(entry[0],() => {
      preview=i+1;
      model?.show(preview).catch(console.error);
      garageCards();
    });
    if(i+1===preview) card.classList.add('active');
    card.append(el('small',state.unlocked.includes(i+1)?entry[2]:('待解锁 · '+entry[2])));
    return card;
  }));
}

function openGarage(index=payload.state.vehicle,reward=false) {
  galleryReward=reward;
  preview=index;
  if(reward) hasAnnouncedReward=true;
  text('garage-kicker',reward?'ALL COMMISSIONS COMPLETE':'VEHICLE COLLECTION');
  text('garage-title',reward?'旗舰交付':'车库');
  if(!$('garage-dialog').open) {
    $('garage-dialog').showModal();
    model=new Garage($('garage-model'));
  }
  sendKeys();
  model.show(preview).catch(error => toast(error.message));
  garageCards();
}

function renderHud() {
  const s=payload.state;
  const near=parkMap.sites.reduce((best,item) => !best||Math.hypot(s.car.x-item[0],s.car.y-item[1])<Math.hypot(s.car.x-best[0],s.car.y-best[1])?item:best,null);
  text('district',s.drill?data.drills[s.drill].site:near[2]);
  text('minimap-spot',near[2]);
  text('speed',number(s.car.speed_mps));
  text('speed-command',number(s.command[0]));
  text('steer',number(s.car.steering_rad*180/Math.PI,1)+'°');
  text('pressed-keys',s.keys.join(' · ')||'未按下');
  text('logs',payload.logs.join('\n')||'程序日志会显示在这里。');
  text('code-state',s.paused?'仿真暂停':s.running?(payload.runningSlot==='manual'&&payload.manualReady?'键盘程序运行中':'Python 运行中'):
    payload.manualReady?'键盘就绪':payload.practice?'独立试跑':'本机运行');
  $('save-code').disabled=payload.practice;
  $('run-code').disabled=!connected || !!s.outcome;
  $('stop-code').disabled=!s.running;
  $('contact').hidden=!s.contact;
  if(s.contact) text('contact','发生接触 · 可倒车脱困');
  const isManual=s.job===0||payload.runningSlot==='manual'||(payload.manualReady&&!s.running);
  $('drive-help').hidden=!isManual;
  if(isManual) {
    const instruction=payload.manualReady?
      (gameFocus()?'键盘就绪 · 按驾驶键出发':'点击画面 · 直接按键驾驶'):
      (gameFocus()?'驾驶焦点 · '+(s.running?'程序接收按键':'请先运行 Python'):'点击画面 · 向 Python 提供按键');
    text('drive-help',instruction);
  }
  renderMission(s);
  minimap.draw(s,payload.layout);
  renderSlots();
  renderAtlas(s);
  if(!payload.practice && s.outcome==='passed' && s.job===5 && s.progress===6 && !hasAnnouncedReward && !$('atlas').open) openGarage(3,true);
}

function refreshMedia(force=false) {
  if(!$('drawer').hidden&&tab==='sensors') instruments.render(payload,force);
}

function apply(json,force=false) {
  payload=json;
  if(!world||!editor) return;
  world.update(json);
  const now=performance.now();
  if(force||now-lastHud>100) {renderHud();lastHud=now;}
  refreshMedia();
}

function connect() {
  const protocol=location.protocol==='https:'?'wss:':'ws:';
  ws=new WebSocket(protocol+'//'+location.host+'/view/'+viewKey);
  ws.onopen=() => {
    connected=true;
    text('connection','本机联机');
    $('live-dot').classList.add('on');
    sendKeys();
  };
  ws.onmessage=event => apply(JSON.parse(event.data));
  ws.onclose=() => {
    connected=false;
    keys.clear();
    text('connection','连接断开');
    $('live-dot').classList.remove('on');
    $('run-code').disabled=true;
    setTimeout(connect,2500);
  };
}

function cameraHandlers() {
  const surface=$('world');
  const camera=world.playerCamera;
  const modes=['chase','survey','field'];
  const names=['跟车','俯瞰','全景'];
  let drag=null;

  $('view-change').onclick=() => {
    const index=(modes.indexOf(camera.mode)+1)%modes.length;
    const next=names[(index+1)%names.length];
    camera.setMode(modes[index]);
    text('view-change',next);
    $('view-change').title='当前'+names[index]+' · 切换到'+next;
    text('view-help',camera.mode==='field'?
      '左键拖动旋转 · 右键拖动平移 · 滚轮缩放':'左键拖动看四周 · 滚轮缩放');
    focusWorld();
  };
  $('view-reset').onclick=() => {
    camera.reset();
    focusWorld();
  };

  surface.addEventListener('pointerdown',event => {
    if (drag || !event.isPrimary) return;
    const pan=event.button===2&&camera.mode==='field';
    if (event.button!==0&&!pan) return;
    focusWorld();
    drag={id:event.pointerId,x:event.clientX,y:event.clientY,pan};
    surface.setPointerCapture(drag.id);
    surface.classList.add('dragging');
  });
  surface.addEventListener('pointermove',event => {
    if (event.pointerId!==drag?.id) return;
    const dx=event.clientX-drag.x,dy=event.clientY-drag.y;
    if (drag.pan) camera.panOverview(dx,dy);
    else camera.orbit(dx,dy);
    drag.x=event.clientX;
    drag.y=event.clientY;
  });
  const finishDrag=event => {
    if (event.pointerId!==drag?.id) return;
    drag=null;
    surface.classList.remove('dragging');
  };
  for (const type of ['pointerup','pointercancel','lostpointercapture']) {
    surface.addEventListener(type,finishDrag);
  }
  surface.addEventListener('contextmenu',event => {
    if(camera.mode==='field') event.preventDefault();
  });
  surface.addEventListener('wheel',event => {
    if(event.ctrlKey||event.metaKey) return;
    event.preventDefault();
    const scale=event.deltaMode===1?16:event.deltaMode===2?surface.clientHeight:1;
    camera.scale(event.deltaY*scale);
  },{passive:false});
}

function handlers() {
  $('drawer-toggle').onclick=() => openDrawer($('drawer').hidden);
  $('drawer-close').onclick=() => openDrawer(false);
  document.querySelectorAll('[data-tab]').forEach(control => {control.onclick=() => setTab(control.dataset.tab);});
  $('jobs-toggle').onclick=() => {$('jobs').hidden=!$('jobs').hidden;};
  $('jobs-close').onclick=() => {$('jobs').hidden=true;};
  cameraHandlers();
  $('fullscreen').onclick=async () => {
    try {
      if(document.fullscreenElement) await document.exitFullscreen();
      else await $('park').requestFullscreen();
      focusWorld();
    } catch {toast('浏览器暂未开启全屏权限');}
  };
  $('world').onfocus=sendKeys;
  $('world').onblur=() => {keys.clear();send({kind:'keys',captured:false,codes:[]});};
  window.addEventListener('keydown',event => {
    if(!gameFocus()||event.ctrlKey||event.metaKey||event.altKey||!event.code) return;
    if(event.code==='Escape') {
      if(!event.repeat&&!document.fullscreenElement&&payload?.state.running) {
        event.preventDefault();
        keys.clear();
        sendKeys();
        call(payload.state.paused?'resume':'pause');
      }
      return;
    }
    if(['Space','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.code)) event.preventDefault();
    if(!keys.has(event.code)) {keys.add(event.code);sendKeys();}
  });
  window.addEventListener('keyup',event => {if(keys.delete(event.code)) sendKeys();});
  window.addEventListener('blur',() => {keys.clear();send({kind:'keys',captured:false,codes:[]});});
  document.addEventListener('visibilitychange',() => {
    send({kind:'visibility',visible:!document.hidden});
    keys.clear();
    sendKeys();
  });
  setInterval(sendKeys,145);
  $('atlas-open').onclick=openAtlas;
  $('minimap').onclick=openAtlas;
  $('garage-open').onclick=() => openGarage();
  $('garage-dialog').addEventListener('close',() => {model?.close();model=null;restorePlayFocus();});
  $('atlas').addEventListener('close',restorePlayFocus);
  $('example-dialog').addEventListener('close',restorePlayFocus);
  $('example-open').onclick=() => {
    const active=activeExample();
    exampleIndex=active===-1?0:active;
    renderExamples();
    $('example-dialog').showModal();
    sendKeys();
  };
  $('example-load').onclick=() => loadExample(exampleIndex);
  $('keyboard-implementation').onchange=() => text('example-source',exampleSource(exampleIndex));
  $('sensor-probe').onclick=() => putEditorSource(sensorProbe);
  $('example-practice').onclick=async () => {
    const index=exampleIndex;
    const control=$('example-practice');
    control.disabled=true;
    try {
      if (typeof index==='string') await call('drill',{drill:index},() => loadExample(index));
      else await call('practice',{index},() => loadExample(index));
    } finally {
      control.disabled=false;
    }
  };
  document.querySelectorAll('[data-close]').forEach(control => {control.onclick=() => $(control.dataset.close).close();});
  $('use-car').onclick=async () => {
    const chosen=await call('vehicle',{index:preview});
    if(chosen && galleryReward) {await call('free',{},() => $('garage-dialog').close());}
    else if(chosen) {garageCards();toast('已启用 '+carList[preview-1][0]);}
  };
  $('code-slot').onchange=e => {freeSlot=e.target.value;showSlot(freeSlot);};
  $('create-code').onclick=() => $('new-code').showModal();
  $('new-code-form').onsubmit=async event => {
    event.preventDefault();
    const name=$('new-code-name').value.trim();
    if(!name) return;
    freeSlot='free:'+name;
    if(!drafts.has(freeSlot) && !(freeSlot in data.codes)) drafts.set(freeSlot,'');
    $('new-code').close();
    $('new-code-name').value='';
    renderSlots();
    editor.focus();
  };
  async function submitCode(action) {
    currentDraft();
    const editedSlot=slot;
    const code=drafts.get(editedSlot)??'';
    const reply=await call(action,{code,slot:editedSlot},json => {
      if(action==='run') focusWorld();
      else toast(editedSlot==='manual'&&json.manualReady?'键盘程序已保存，回到画面按键生效':'程序已保存');
    });
    if(reply && !reply.practice) data.codes[editedSlot]=code;
  }
  $('save-code').onclick=() => submitCode('save');
  $('run-code').onclick=() => submitCode('run');
  $('stop-code').onclick=() => call('stop');
  $('atlas-map').onclick=event => {
    if(payload.state.mode!=='free') return;
    const [x,y]=atlas.convert(event.clientX,event.clientY);
    const kind=$('prop-kind').value;
    const incoming=['start','finish'].includes(kind)?payload.layout.filter(item => item.kind!==kind):payload.layout;
    call('layout',{items:[...incoming,{kind,x,y}]});
  };
  $('undo-prop').onclick=() => call('layout',{items:payload.layout.slice(0,-1)});
  $('clear-props').onclick=() => call('layout-reset');
  $('save-layout').onsubmit=event => {
    event.preventDefault();
    call('layout-save',{name:$('layout-name').value},() => text('challenge-status','挑战已保存'));
  };
  $('load-layout').onchange=event => {
    const name=event.target.value;
    if(name) call('layout-open',{name});
    event.target.value='';
  };
}

async function boot() {
  const response=await fetch('/api/bootstrap');
  if(!response.ok) throw new Error('本机服务未连接');
  data=await response.json();
  viewKey=data.view;parkMap=data.map;
  instruments=new Instruments(viewKey);
  editor=new EditorView({doc:'',extensions:[
    basicSetup,python(),keymap.of([indentWithTab]),placeholder('在这里写下你的 Python 程序'),
    EditorView.theme({
      '&':{backgroundColor:'#1a211f',color:'#e8f1df',fontSize:'13px'},
      '.cm-content':{caretColor:'#d9f18b',padding:'12px 0'},
      '.cm-scroller':{fontFamily:'Cascadia Mono, Consolas, monospace',lineHeight:'1.68'},
      '.cm-gutters':{backgroundColor:'#202a25',color:'#a2afa5',border:'none'},
      '.cm-activeLine':{backgroundColor:'#4f655333'},'.cm-activeLineGutter':{backgroundColor:'#405041'},
      '.cm-cursor':{borderLeftColor:'#d9f18b'},'.cm-placeholder':{color:'#87978c'},
    },{dark:true}),
  ],parent:$('editor')});
  minimap=new Atlas($('minimap'),parkMap);
  atlas=new Atlas($('atlas-map'),parkMap,true);
  world=new World($('world'),parkMap,captureCamera,data.drills);
  handlers();
  await world.ready(data.state.car,data.state.vehicle);
  apply(data,true);
  connect();
  $('loading').hidden=true;
}

boot().catch(error => {
  const target=$('loading');
  target.lastElementChild.textContent='载入游戏失败 · '+error.message;
  console.error(error);
});
