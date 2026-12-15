"""HDR-ish post chain: bloom, ACES tonemap, grade, vignette, grain, supersample downscale."""
from panda3d.core import (CardMaker, Filename, Shader, Texture, NodePath, Vec4, Vec2,
                          ColorWriteAttrib, TransparencyAttrib)

BRIGHT = """#version 120
uniform sampler2D u_src;
uniform vec2 u_texel;
uniform float u_thresh;
varying vec2 v_uv;
void main() {
  vec3 c = vec3(0.0);
  c += texture2D(u_src, v_uv + u_texel * vec2(-1.0, -1.0)).rgb;
  c += texture2D(u_src, v_uv + u_texel * vec2( 1.0, -1.0)).rgb;
  c += texture2D(u_src, v_uv + u_texel * vec2(-1.0,  1.0)).rgb;
  c += texture2D(u_src, v_uv + u_texel * vec2( 1.0,  1.0)).rgb;
  c *= 0.25;
  float l = max(max(c.r, c.g), c.b);
  float k = max(0.0, l - u_thresh) / max(l, 0.0001);
  gl_FragColor = vec4(c * k, 1.0);
}
"""

BLUR = """#version 120
uniform sampler2D u_src;
uniform vec2 u_dir;
varying vec2 v_uv;
void main() {
  vec3 c = texture2D(u_src, v_uv).rgb * 0.227027;
  c += texture2D(u_src, v_uv + u_dir * 1.3846).rgb * 0.316216;
  c += texture2D(u_src, v_uv - u_dir * 1.3846).rgb * 0.316216;
  c += texture2D(u_src, v_uv + u_dir * 3.2308).rgb * 0.070270;
  c += texture2D(u_src, v_uv - u_dir * 3.2308).rgb * 0.070270;
  gl_FragColor = vec4(c, 1.0);
}
"""

FINAL = """#version 120
uniform sampler2D u_scene;
uniform sampler2D u_bloom;
uniform vec2 u_res;
uniform float u_exposure;
uniform float u_bloom_amt;
uniform float u_vignette;
uniform float u_sat;
uniform float u_contrast;
uniform vec3 u_lift;
uniform float u_grain;
uniform float u_time;
varying vec2 v_uv;

vec3 aces(vec3 x) {
  const float a = 2.51; const float b = 0.03; const float c = 2.43; const float d = 0.59; const float e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void main() {
  vec2 uv = v_uv;
  // slight chromatic aberration at the edges
  vec2 d = (uv - 0.5);
  float r2 = dot(d, d);
  vec3 col;
  col.r = texture2D(u_scene, uv - d * r2 * 0.004).r;
  col.g = texture2D(u_scene, uv).g;
  col.b = texture2D(u_scene, uv + d * r2 * 0.004).b;
  vec3 bloom = texture2D(u_bloom, uv).rgb;
  col += bloom * u_bloom_amt;
  col *= u_exposure;
  col = aces(col);
  // grade
  float l = dot(col, vec3(0.299, 0.587, 0.114));
  col = mix(vec3(l), col, u_sat);
  col = (col - 0.5) * u_contrast + 0.5 + u_lift;
  // vignette
  float vig = smoothstep(1.05, 0.25, length(d) * 1.35);
  col *= mix(1.0, vig, u_vignette);
  // grain
  float g = hash(uv * u_res + u_time) - 0.5;
  col += g * u_grain;
  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

VERT = """#version 120
uniform mat4 p3d_ModelViewProjectionMatrix;
attribute vec4 p3d_Vertex;
attribute vec2 p3d_MultiTexCoord0;
varying vec2 v_uv;
void main() {
  v_uv = p3d_MultiTexCoord0;
  gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
}
"""


class PostFX:
    def __init__(self, base, w, h, ss=1.5, bloom_div=4):
        self.base = base
        self.w, self.h = w, h
        self.sw, self.sh = int(w * ss), int(h * ss)
        self.scene_buf = base.win.makeTextureBuffer('scene', self.sw, self.sh)
        self.scene_tex = self.scene_buf.getTexture()
        self.scene_tex.setMagfilter(Texture.FTLinear)
        self.scene_tex.setMinfilter(Texture.FTLinear)
        self.scene_cam = base.makeCamera(self.scene_buf)
        self.scene_cam.reparentTo(base.cam)
        self.scene_cam.node().setLens(base.camLens)
        base.cam.node().setActive(False)
        # bloom chain at 1/bloom_div
        bw, bh = max(1, self.sw // bloom_div), max(1, self.sh // bloom_div)
        self.bufs = []
        self.texs = []
        for i in range(3):
            b = base.win.makeTextureBuffer('bloom%d' % i, bw, bh)
            t = b.getTexture(); t.setMagfilter(Texture.FTLinear); t.setMinfilter(Texture.FTLinear)
            self.bufs.append(b); self.texs.append(t)
        self.bright_sh = Shader.make(Shader.SL_GLSL, VERT, BRIGHT)
        self.blur_sh = Shader.make(Shader.SL_GLSL, VERT, BLUR)
        self.final_sh = Shader.make(Shader.SL_GLSL, VERT, FINAL)
        self.quads = []
        self.bright_card = self._quad(self.bufs[0], self.scene_tex, self.bright_sh)
        self.bright_card.setShaderInput('u_texel', Vec2(1.0 / self.sw, 1.0 / self.sh))
        self.bright_card.setShaderInput('u_thresh', 1.0)
        self.blur1 = self._quad(self.bufs[1], self.texs[0], self.blur_sh)
        self.blur1.setShaderInput('u_dir', Vec2(1.6 / bw, 0.0))
        self.blur2 = self._quad(self.bufs[2], self.texs[1], self.blur_sh)
        self.blur2.setShaderInput('u_dir', Vec2(0.0, 1.6 / bh))
        self.out = self._quad(base.win, self.texs[2], self.final_sh, direct=True)
        try:
            base.win.getDisplayRegion(0).setSort(100)
            base.win.getDisplayRegion(0).setClearDepthActive(False)
            base.win.getDisplayRegion(0).setClearColorActive(False)
        except Exception:
            pass
        for i, b in enumerate([self.scene_buf] + self.bufs):
            try:
                b.getDisplayRegion(0).setSort(i)
            except Exception:
                pass
        self.out.setShaderInput('u_scene', self.scene_tex)
        self.out.setShaderInput('u_bloom', self.texs[2])
        self.out.setShaderInput('u_res', Vec2(w, h))
        self.params = dict(exposure=1.0, bloom=0.55, vignette=0.55, sat=1.02, contrast=1.04,
                           lift=(0, 0, 0), grain=0.012, time=0.0)
        self.apply()

    def _quad(self, buf, tex, shader, direct=False):
        cm = CardMaker('q')
        cm.setFrame(-1, 1, -1, 1)
        cm.setUvRange((0, 0), (1, 1))
        node = NodePath(cm.generate())
        node.setShader(shader)
        node.setShaderInput('u_src', tex)
        node.setDepthTest(False); node.setDepthWrite(False)
        node.setBin('fixed', 0)
        cam = self.base.makeCamera2d(buf)
        cam.reparentTo(node)
        node.setPos(0, 0, 0)
        node.setLightOff(True)
        return node

    def set(self, **kw):
        self.params.update(kw); self.apply()

    def apply(self):
        p = self.params
        self.out.setShaderInput('u_exposure', p['exposure'])
        self.out.setShaderInput('u_bloom_amt', p['bloom'])
        self.out.setShaderInput('u_vignette', p['vignette'])
        self.out.setShaderInput('u_sat', p['sat'])
        self.out.setShaderInput('u_contrast', p['contrast'])
        self.out.setShaderInput('u_lift', Vec4(*(list(p['lift']) + [1.0])))
        self.out.setShaderInput('u_grain', p['grain'])
        self.out.setShaderInput('u_time', p['time'])

    def render(self):
        ge = self.base.graphicsEngine
        for b in [self.scene_buf] + self.bufs:
            ge.renderFrame()
