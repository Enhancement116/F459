/* Home hero star field: original WebGL shader (three twinkling star layers + faint nebula band, pointer parallax).
   DPR capped at 1.5; stops offscreen, in hidden tabs, and under reduced motion (still frame). */
(function () {
  var cv = document.getElementById('sky-galaxy');
  /* subpages: no hero canvas, so lay one full-page sky behind everything */
  var page = !cv;
  if (page) { cv = document.createElement('canvas'); cv.id = 'sky-galaxy'; cv.className = 'sky-page'; cv.setAttribute('aria-hidden', 'true'); document.body.prepend(cv); document.documentElement.classList.add('sky-on'); }
  var rm = matchMedia('(prefers-reduced-motion: reduce)');
  var playing = !rm.matches;
  var gl = cv && cv.getContext('webgl', { antialias: false, alpha: false, powerPreference: 'low-power' });
  var api = { playing: playing, set: function () {} };
  window.skyMotion = api;
  if (!gl) { if (cv) cv.remove(); return; }

  var VS = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}';
  var FS = [
    'precision highp float;uniform vec2 uR;uniform float uT;uniform vec2 uM;',
    'float hash(vec2 p){p=fract(p*vec2(233.34,851.73));p+=dot(p,p+23.45);return fract(p.x*p.y);}',
    'mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}',
    'float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);',
    ' return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);}',
    'float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<4;i++){v+=a*noise(p);p=p*2.03+17.;a*=.5;}return v;}',
    'vec3 stars(vec2 uv,float seed){vec2 g=floor(uv),f=fract(uv);vec3 c=vec3(0.);',
    ' for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){',
    '  vec2 o=vec2(float(x),float(y));vec2 id=g+o;float n=hash(id+seed);',
    '  if(n<.58)continue;',
    '  vec2 q=o+vec2(hash(id*1.7+seed),hash(id*2.3+seed))-f;float d=length(q);',
    '  float sz=fract(n*91.7);',
    '  float tw=.55+.45*sin(uT*(.8+2.6*fract(n*13.1))+n*40.);',
    '  float core=1.-smoothstep(0.,.035*sz+.01,d);',
    '  float glow=.0012*sz/(d*d+.0015)*(1.-smoothstep(.15,1.,d));',
    '  vec3 tint=mix(vec3(.74,.86,1.),vec3(1.,.85,.66),step(.8,fract(n*7.3)));',
    '  tint=mix(tint,vec3(.55,.95,1.),step(.88,fract(n*5.1)));',
    '  c+=tint*(core+glow)*tw;}',
    ' return c;}',
    'void main(){vec2 uv=(gl_FragCoord.xy-.5*uR)/uR.y;',
    ' vec3 col=vec3(.016,.024,.047);',
    ' vec2 q=rot(-.38)*(uv+uM*.03);',
    ' float band=exp(-pow(q.y*2.4-.25,2.));',
    ' float n1=fbm(q*1.7+vec2(uT*.012,0.));float n2=fbm(q*3.3-vec2(0.,uT*.009)+4.);',
    ' col+=band*n1*n1*vec3(.04,.12,.19)+band*n2*n2*vec3(.07,.04,.13)*.8;',
    ' for(int i=0;i<3;i++){float fi=float(i);',
    '  vec2 p=rot(uT*.003*(1.+fi*.4))*uv*(12.+fi*13.)+uM*(.5+fi*.9)+fi*31.7;',
    '  col+=stars(p,fi*13.)*(1.-fi*.28)*(1.+band*.6);}',
    ' col=1.-exp(-col*1.3);gl_FragColor=vec4(col,1.);}'
  ].join('\n');
  function sh(t, s) { var o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; }
  var pr = gl.createProgram();
  gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); gl.useProgram(pr);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  var loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  var uR = gl.getUniformLocation(pr, 'uR'), uT = gl.getUniformLocation(pr, 'uT'), uM = gl.getUniformLocation(pr, 'uM');

  var t = 7, last = 0, raf = 0, mx = 0, my = 0, tx = 0, ty = 0, inView = true;
  function size() {
    var d = Math.min(window.devicePixelRatio || 1, page ? 1 : 1.5);
    var w = Math.round(innerWidth * d), h = Math.round(innerHeight * d);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; gl.viewport(0, 0, w, h); }
  }
  function draw() { size(); gl.uniform2f(uR, cv.width, cv.height); gl.uniform1f(uT, t); gl.uniform2f(uM, mx, my); gl.drawArrays(gl.TRIANGLES, 0, 3); }
  function frame(now) {
    raf = 0; var dt = Math.min((now - last) / 1000, .05); last = now; t += dt;
    mx += (tx - mx) * .04; my += (ty - my) * .04; draw();
    kick();
  }
  function kick() { if (!raf && playing && inView && !document.hidden) { if (!last || performance.now() - last > 100) last = performance.now(); raf = requestAnimationFrame(frame); } }
  api.set = function () { kick(); };
  addEventListener('pointermove', function (e) { tx = e.clientX / innerWidth - .5; ty = -(e.clientY / innerHeight - .5); }, { passive: true });
  addEventListener('resize', function () { if (!raf) draw(); });
  document.addEventListener('visibilitychange', kick);
  var hero = document.querySelector('.sc-hero');
  if (hero) new IntersectionObserver(function (es) { inView = es[0].isIntersecting; kick(); }).observe(hero);
  draw(); kick();
})();
