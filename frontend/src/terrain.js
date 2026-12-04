export function elevation(terrain,x,y) {
  const xx=Math.max(0,Math.min(terrain.width,x-terrain.origin[0]));
  const yy=Math.max(0,Math.min(terrain.depth,y-terrain.origin[1]));
  const i=Math.min(terrain.width-1,Math.floor(xx));
  const j=Math.min(terrain.depth-1,Math.floor(yy));
  const u=xx-i,v=yy-j;
  const stride=terrain.width+1;
  const offset=j*stride+i;
  const [a,b,c,d]=[terrain.z[offset],terrain.z[offset+1],terrain.z[offset+stride],terrain.z[offset+stride+1]];
  return v<=u?a+(b-a)*u+(d-b)*v:a+(d-c)*u+(c-a)*v;
}
