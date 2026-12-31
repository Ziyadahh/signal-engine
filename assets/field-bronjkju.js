var e=24;function t(e,t,n,r,i){let a=()=>new e.WebGLRenderer({canvas:n,context:t,antialias:!1,alpha:!0,premultipliedAlpha:!0,depth:!1,stencil:!1}),o=!i,s=i?i(a):a();s.setClearColor(0,0);let c=s.domElement,l=r.n_days,u=new Float32Array(l*r.n_assets*3),d=0;r.states.forEach((e,t)=>{for(let n=0;n<l;n+=1)u[d]=n,u[d+1]=t,u[d+2]=e.charCodeAt(n)-97,d+=3});let f=new e.BufferGeometry;f.setAttribute(`position`,new e.BufferAttribute(u,3));let p=r.geometry,m={uField:{value:[1,1]},uPitch:{value:1},uDays:{value:l},uDpr:{value:1},uSettle:{value:1},uDay:{value:-10},uRadius:{value:84},uPush:{value:34},uGeo:{value:[p.bar_half,p.grain_half,p.grain_days,0]},uMark:{value:[p.flight_px,p.grain_px,p.bar_alpha,p.grain_alpha]},uSalt:{value:p.hash_salt>>>0},uDab:{value:new Float32Array(96)},uDabE:{value:new Float32Array(24)},uInk:{value:[0,0,0]},uHeld:{value:[0,0,1]}},h=new e.RawShaderMaterial({glslVersion:e.GLSL3,vertexShader:`precision highp float;
precision highp int;
in vec3 position;
uniform vec2 uField;
uniform float uPitch, uDays, uDpr, uSettle, uDay, uRadius, uPush;
uniform vec4 uGeo;
uniform vec4 uMark;
uniform uint uSalt;
uniform vec4 uDab[24];
uniform float uDabE[24];
uniform vec3 uInk, uHeld;
out vec4 vColor;
out vec2 vHalf;
uint h32(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return x; }
float rnd(uint i, uint k) { return float(h32(i * 4u + k + uSalt)) / 4294967296.0; }
void main() {
  uint i = uint(gl_VertexID);
  float day = position.x, row = position.y, st = position.z;
  bool trend = st > 0.5 && st < 2.5;
  bool held = st > 1.5;
  float a = rnd(i, 0u), b = rnd(i, 1u), c = rnd(i, 2u), e = rnd(i, 3u);
  vec2 home;
  if (trend) {
    home = vec2((day + 0.5) / uDays, row + 0.5);
  } else {
    home.x = (day + 0.5 + (a * 2.0 - 1.0) * uGeo.z) / uDays;
    home.y = row + 0.5 + (b * 2.0 - 1.0) * uGeo.y;
  }
  vec2 p = vec2(clamp(home.x, 0.0, 1.0) * uField.x, home.y * uPitch);
  // Entry: from noise anywhere in the field to home, written left to right like the record.
  float t = clamp((uSettle - 0.45 * day / uDays - 0.15 * c) / 0.4, 0.0, 1.0);
  t = 1.0 - (1.0 - t) * (1.0 - t) * (1.0 - t);
  p = mix(vec2(c, e) * uField, p, t);
  // Pointer: each live dab pushes marks near it away and along the stroke, turned a little per mark.
  float ang = (a - 0.5) * 1.4;
  mat2 turn = mat2(cos(ang), sin(ang), -sin(ang), cos(ang));
  vec2 push = vec2(0.0);
  for (int k = 0; k < 24; k++) {
    float s = uDabE[k];
    if (s <= 0.0) continue;
    vec2 d = p - uDab[k].xy;
    float r = length(d);
    float f = 1.0 - r / uRadius;
    if (f <= 0.0) continue;
    vec2 dir = r > 0.001 ? d / r : vec2(0.0, 1.0);
    push += s * f * f * (turn * dir * uPush + uDab[k].zw) * (0.5 + b);
  }
  p += push;
  float now = step(abs(day - uDay), 0.5) * step(1.0, t);
  float alpha = (trend ? uMark.z : uMark.w) * mix(0.55, 1.0, t);
  vec2 hw;
  float size;
  if (trend) {
    // Home and still: the day's cell of the bar. In flight or pushed: a square particle.
    float home1 = smoothstep(0.9, 1.0, t) * (1.0 - smoothstep(0.5, 4.0, length(push)));
    hw = mix(vec2(0.5 * uMark.x), vec2(0.5 * uField.x / uDays + 0.05, uGeo.x * uPitch), home1);
    size = 2.0 * max(hw.x, hw.y) + 1.0;
  } else {
    size = uMark.y * (1.0 + now);
    hw = vec2(0.5 * size);
    alpha = max(alpha, now);
  }
  gl_PointSize = size * uDpr;
  vHalf = hw / size;
  gl_Position = vec4(p.x / uField.x * 2.0 - 1.0, 1.0 - p.y / uField.y * 2.0, 0.0, 1.0);
  vColor = vec4(held ? uHeld : uInk, alpha);
}`,fragmentShader:`precision highp float;
in vec4 vColor;
in vec2 vHalf;
out vec4 outColor;
void main() {
  vec2 q = abs(gl_PointCoord - 0.5);
  if (q.x > vHalf.x || q.y > vHalf.y) discard;
  outColor = vColor;
}`,uniforms:m,transparent:!0,depthTest:!1,depthWrite:!1}),g=new e.Points(f,h);g.frustumCulled=!1;let _=new e.Scene;_.add(g);let v=new e.Camera;return{canvas:c,resize(e,t,n){s.setPixelRatio(n),s.setSize(e,t,!1),m.uField.value=[e,t],m.uPitch.value=t/r.n_assets,m.uDpr.value=n},colors(e,t){m.uInk.value=[...e],m.uHeld.value=[...t]},draw(e){m.uSettle.value=e.settle,m.uDay.value=e.day,m.uDab.value=e.dabs,m.uDabE.value=e.dabE,s.render(_,v)},dispose(){f.dispose(),h.dispose(),_.remove(g),o&&(s.dispose(),s.forceContextLoss())}}}export{e as MAX_DABS,t as createField};