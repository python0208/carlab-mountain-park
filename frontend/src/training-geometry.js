import {BufferGeometry, DoubleSide, Float32BufferAttribute, Group, Mesh, MeshStandardMaterial} from 'three';

export function trainingGeometry(drill,ground) {
  const group=new Group();
  const paint=new MeshStandardMaterial({color:0xdce9a2,roughness:.7,side:DoubleSide});
  const landing=new MeshStandardMaterial({color:0x81ac76,roughness:.7,side:DoubleSide});

  function surface(points,indices,material) {
    const geometry=new BufferGeometry();
    geometry.setAttribute('position',new Float32BufferAttribute(points.flatMap(([x,y,z]) => [x,z,-y]),3));
    geometry.setIndex(indices);
    geometry.computeVertexNormals();
    const part=new Mesh(geometry,material);
    part.receiveShadow=true;
    group.add(part);
    return part;
  }

  function strip(x0,y0,x1,y1,material,height=(x,y) => ground(x,y)+.032) {
    const points=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]].map(([x,y]) => [x,y,height(x,y)]);
    surface(points,[0,1,2,0,2,3],material);
  }

  function outline(bounds,width,material) {
    const [x0,y0,x1,y1]=bounds;
    strip(x0,y0,x1,y0+width,material);
    strip(x0,y1-width,x1,y1,material);
    strip(x0,y0+width,x0+width,y1-width,material);
    strip(x1-width,y0+width,x1,y1-width,material);
  }

  outline(drill.limits,.045,paint);
  for (const zone of drill.zones) outline(zone,.045,landing);
  const ramp=drill.ramp;
  if(ramp) {
    const asphalt=new MeshStandardMaterial({color:0x303935,roughness:.9,side:DoubleSide});
    const steel=new MeshStandardMaterial({color:0x8d5d3c,metalness:.28,roughness:.72,side:DoubleSide});
    const {start,end,y,width,rise}=ramp;
    const x0=start,x1=end,y0=y-width/2,y1=y+width/2;
    const floor=ground(end,y);
    const roof=x => floor+(x-start)*rise/(end-start)+.01;
    const wedge=surface([[x0,y0,roof(x0)],[x0,y1,roof(x0)],[x1,y0,floor],
      [x1,y1,floor],[x1,y0,roof(x1)],[x1,y1,roof(x1)]],
      [0,2,4,1,5,3,2,3,5,2,5,4],steel);
    wedge.castShadow=true;
    const top=surface([[x0,y0,roof(x0)],[x1,y0,roof(x1)],[x1,y1,roof(x1)],[x0,y1,roof(x0)]],
      [0,1,2,0,2,3],asphalt);
    top.castShadow=true;
    const onRamp=x => roof(x)+.006;
    for (const edge of [y0+.026,y1-.063]) strip(x0,edge,x1,edge+.037,paint,onRamp);
    strip(x1-.065,y0,x1,y1,paint,onRamp);
    surface([[x1-.18,y,onRamp(x1-.18)],[x1-.61,y-.16,onRamp(x1-.61)],
      [x1-.47,y,onRamp(x1-.47)],[x1-.61,y+.16,onRamp(x1-.61)]],
      [0,1,2,0,2,3],paint);
  }
  return group;
}
