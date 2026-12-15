"""Materials, the scene assembler, AO baking and the game shader."""
import os, math
import numpy as np
from panda3d.core import (GeomVertexFormat, GeomVertexData, GeomVertexWriter, Geom, GeomTriangles,
                          GeomNode, NodePath, Texture, TextureStage, Vec3, Vec4, Shader, Filename,
                          TransparencyAttrib, Vec2)
from .mesh import Part, vnorm, vsub, vcross, vdot, vlen
from . import textures as T

TEXDIR = T.TEX


class Mat:
    def __init__(self, name, tex=None, color=(1, 1, 1), emissive=(0, 0, 0), emis_strength=0.0,
                 spec=0.15, shin=32.0, uvscale=1.0, alpha=1.0, double=False, ao=1.0, trans=False):
        self.name = name; self.tex = tex; self.color = color; self.emissive = emissive
        self.emis_strength = emis_strength; self.spec = spec; self.shin = shin
        self.uvscale = uvscale; self.alpha = alpha; self.double = double; self.ao = ao; self.trans = trans


MATS = {}

def M(name, tex=None, color=(1,1,1), **kw):
    m = Mat(name, tex, color, **kw); MATS[name] = m; return m


def init_materials():
    MATS.clear()
    M('skin', color=(.82, .411, .221), emissive=(.22, .098, .051), emis_strength=.72, spec=.06)
    M('nose', color=(.78, .315, .15), emissive=(.18, .06, .03), emis_strength=.65, spec=.07)
    M('freckle', color=(.32, .097, .04), spec=.02)
    M('smile', color=(.16, .035, .024), spec=.01)
    M('hair', color=(.041, .018, .014), spec=.055)
    M('curls', color=(.079, .032, .019), spec=.07)
    M('iris', color=(.255, .101, .025), spec=.09)
    M('jacket', color=(.028, .51, .554), emissive=(.01, .14, .16), emis_strength=.6, spec=.06)
    M('trim', color=(.013, .19, .224), spec=.05)
    M('denim', color=(.047, .098, .206), spec=.04)
    M('scarf', color=(1, .162, .038), emissive=(.22, .036, .01), emis_strength=.8, spec=.05)
    M('strap', color=(.26, .092, .033), spec=.08)
    M('canvas', color=(.97, .479, .095), spec=.06)
    M('sandstone', 'sandstone', (1, 1, 1), spec=0.05, shin=12)
    M('sandstone_dark', 'sandstone', (0.86, 0.8, 0.72), spec=0.05)
    M('sand_carve', 'hiero', (1, 1, 1), spec=0.05)
    M('paint', 'paintband', (1, 1, 1), spec=0.1)
    M('sandfloor', 'sandfloor', (1, 1, 1), spec=0.08, shin=24)
    M('stonetile', 'stonetile', (1, 1, 1), spec=0.12, shin=40)
    M('stonelight', 'stonelight', (1, 1, 1), spec=0.14, shin=44)
    M('gold', None, (0.78, 0.58, 0.24), spec=0.30, shin=40)
    M('gold_glow', None, (0.95, 0.78, 0.4), emissive=(1.0, 0.82, 0.42), emis_strength=1.0, spec=0.2)
    M('lapis', None, (0.13, 0.24, 0.55), spec=0.4, shin=48)
    M('turquoise', None, (0.16, 0.6, 0.62), spec=0.35, shin=40)
    M('marble', 'marble', (0.62, 0.65, 0.70), spec=0.18, shin=48)
    M('domecream', None, (0.95, 0.92, 0.84), spec=0.18, shin=40, double=True)
    M('marblefloor', 'marblefloor', (0.56, 0.59, 0.64), spec=0.24, shin=60)
    M('greekkey', 'greekkey', (1, 1, 1), spec=0.15)
    M('banner', 'banner', (1, 1, 1), spec=0.1, double=True)
    M('bronze', None, (0.62, 0.44, 0.26), spec=0.6, shin=50)
    M('islamwall', 'islamtile', (1, 1, 1), spec=0.15, shin=30)
    M('islamfloor', 'islamfloor', (1, 1, 1), spec=0.25, shin=50)
    M('cream', None, (0.93, 0.9, 0.84), spec=0.1)
    M('basalt', 'basalt', (1, 1, 1), spec=0.2, shin=40)
    M('basalt_dark', 'basalt', (0.34, 0.37, 0.44), spec=0.25)
    M('sand_relief', 'hiero', (0.80, 0.74, 0.66), spec=0.05, ao=0.5)
    M('marble_relief', 'marble', (0.52, 0.55, 0.60), spec=0.15, ao=0.5)
    M('basalt_wall', 'basalt', (1.0, 1.0, 1.0), emissive=(0.34, 0.40, 0.52), emis_strength=0.22, spec=0.22)
    M('basalt_relief', 'basalt', (0.46, 0.50, 0.58), spec=0.3, ao=0.5)
    M('glowhiero', 'glowhiero', (0.85, 0.92, 1.0), emissive=(0.45, 0.9, 1.0), emis_strength=0.45)
    M('flame_blue', None, (0.25, 0.6, 0.95), emissive=(0.22, 0.62, 1.0), emis_strength=1.1, spec=0.0)
    M('cyan', None, (0.35, 0.85, 1.0), emissive=(0.4, 0.9, 1.0), emis_strength=1.5, spec=0.3)
    M('cyan_soft', None, (0.3, 0.7, 0.9), emissive=(0.3, 0.75, 1.0), emis_strength=0.8)
    M('wood', 'wood', (1, 1, 1), spec=0.1, shin=20)
    M('water', 'water', (1, 1, 1), spec=0.8, shin=90)
    M('leaf', None, (0.24, 0.5, 0.26), spec=0.2)
    M('leaf_dark', None, (0.16, 0.36, 0.2), spec=0.2)
    M('terracotta', None, (0.68, 0.36, 0.22), spec=0.1)
    M('fire', None, (1.0, 0.45, 0.12), emissive=(1.0, 0.42, 0.10), emis_strength=1.6)
    M('crystal_gold', None, (1, 0.82, 0.4), emissive=(1.0, 0.78, 0.35), emis_strength=1.6, spec=0.6)
    M('crystal_cyan', None, (0.4, 0.9, 1.0), emissive=(0.35, 0.9, 1.0), emis_strength=1.8, spec=0.6)
    M('mirror', 'mirrorglass', (0.16, 0.24, 0.38), emissive=(0.14, 0.26, 0.42), emis_strength=0.26, spec=0.04, shin=30)
    M('mirror_glow', None, (0.6, 0.85, 1.0), emissive=(0.4, 0.7, 0.9), emis_strength=0.7)
    M('dark', None, (0.06, 0.07, 0.09), spec=0.05)
    M('stone_grey', None, (0.44, 0.45, 0.47), spec=0.1)
    M('white', None, (0.95, 0.95, 0.95), spec=0.1)
    M('shadow', 'shadow', (0.03, 0.02, 0.02), trans=True, spec=0.0, ao=0.0)
    M('emb_ankh', 'emb_ankh', (1, 1, 1), emissive=(1.0, 0.80, 0.38), emis_strength=1.9, trans=True, spec=0.0)
    M('emb_laurel', 'emb_laurel', (1, 1, 1), emissive=(1.0, 0.82, 0.42), emis_strength=1.9, trans=True, spec=0.0)
    M('emb_star8', 'emb_star8', (1, 1, 1), emissive=(1.0, 0.84, 0.46), emis_strength=1.9, trans=True, spec=0.0)
    M('emb_triangle', 'emb_triangle', (1, 1, 1), emissive=(0.45, 0.92, 1.0), emis_strength=2.1, trans=True, spec=0.0)


class Scene:
    """Collects Parts by material, bakes AO, builds one NodePath."""
    def __init__(self, name='scene'):
        self.name = name
        self.parts = {}
        self.occluders = []      # (min3, max3) boxes used for AO voxelisation
        self.lights = []         # (pos, color, radius, intensity)
        self.extra = []

    def part(self, matname):
        if matname not in self.parts:
            self.parts[matname] = Part(MATS[matname])
        return self.parts[matname]

    def box_occluder(self, center, size):
        c = np.array(center, np.float32); s = np.array(size, np.float32) / 2
        self.occluders.append((c - s, c + s))

    # ------------------------------------------------------------ AO
    def bake_ao(self, cell=0.20, samples=28, radius=1.2, strength=0.8):
        parts = [p for p in self.parts.values() if p.idx]
        if not parts: return
        V = np.concatenate([np.array(p.pos, np.float32) for p in parts], 0)
        N = np.concatenate([np.array(p.nrm, np.float32) for p in parts], 0)
        lo = V.min(0) - radius * 1.5; hi = V.max(0) + radius * 1.5
        dims = (np.ceil((hi - lo) / cell).astype(int) + 2)
        occ = np.zeros(dims, bool)
        for p in parts:
            P = np.array(p.pos, np.float32); I = np.array(p.idx, np.int32)
            A, B, C = P[I[:, 0]], P[I[:, 1]], P[I[:, 2]]
            for (u, v) in ((.33, .33), (0, 0), (1, 0), (0, 1), (.5, 0), (0, .5), (.5, .5), (.2, .6), (.6, .2)):
                Q = A * (1 - u - v) + B * u + C * v
                idx = np.floor((Q - lo) / cell).astype(int)
                idx = np.clip(idx, 0, dims - 1)
                occ[idx[:, 0], idx[:, 1], idx[:, 2]] = True
        rng = np.random.default_rng(11)
        dirs = rng.normal(size=(samples, 3)); dirs[:, 2] *= 0.6
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        steps = np.linspace(cell * 2.2, radius, 5)
        w = 1.0 - steps / (radius * 1.6)
        ao = np.ones(len(V), np.float32)
        base = np.clip(np.floor((V - lo) / cell).astype(int), 0, dims - 1)
        for si in range(samples):
            d = dirs[si]
            dd = np.where(((N * d).sum(1) < 0)[:, None], -d[None, :], d[None, :])
            hit = np.zeros(len(V), np.float32)
            for k, st in enumerate(steps):
                Q = V + N * (cell * 1.6) + dd * st
                idx = np.floor((Q - lo) / cell).astype(int)
                ok = np.all((idx >= 0) & (idx < dims), axis=1)
                ii = np.clip(idx, 0, dims - 1)
                h = np.zeros(len(V), bool)
                h[ok] = occ[ii[ok, 0], ii[ok, 1], ii[ok, 2]]
                same = np.all(ii == base, axis=1)
                hit += np.where(h & ~same, w[k], 0.0)
            ao -= np.clip(hit, 0, 1) / samples * 0.85
        ao = np.clip(ao, 0.22, 1.0)
        ao = 1.0 - (1.0 - ao) * strength
        off = 0
        for p in parts:
            n = len(p.pos)
            p.ao = list(ao[off:off + n]); off += n

    # ------------------------------------------------------------ build
    def build(self, parent, shader, texfn, ao=True, ao_kw=None, split=False):
        """Bake and attach. split=True emits one GeomNode per triangle: a control for
        measuring what the per-material batching is worth, never used in play."""
        if ao:
            self.bake_ao(**(ao_kw or {}))
        root = parent.attachNewNode(self.name)
        for name, part in self.parts.items():
            if not part.idx: continue
            mat = part.mat
            fmt = GeomVertexFormat.getV3n3c4t2()
            vdata = GeomVertexData(name, fmt, Geom.UHStatic)
            vdata.setNumRows(len(part.pos))
            vw = GeomVertexWriter(vdata, 'vertex'); nw = GeomVertexWriter(vdata, 'normal')
            cw = GeomVertexWriter(vdata, 'color'); tw = GeomVertexWriter(vdata, 'texcoord')
            for i, p in enumerate(part.pos):
                vw.addData3(*p)
                nw.addData3(*part.nrm[i])
                a = part.ao[i] if i < len(part.ao) else 1.0
                a = 1.0 - (1.0 - a) * mat.ao
                cw.addData4(a, a, a, 1.0)
                u, v = part.uv[i]
                tw.addData2(u * mat.uvscale, v * mat.uvscale)
            prim = GeomTriangles(Geom.UHStatic)
            for t in part.idx:
                prim.addVertices(*t)
            prim.closePrimitive()
            geom = Geom(vdata); geom.addPrimitive(prim)
            if split:
                for k, tri in enumerate(part.idx):
                    self._emit_split(root, '%s_%d' % (name, k), part, tri, mat, shader, texfn)
                continue
            node = GeomNode(name); node.addGeom(geom)
            self._dress(root.attachNewNode(node), mat, shader, texfn)
        return root

    def _dress(self, np_, mat, shader, texfn):
        np_.setShader(shader)
        np_.setShaderInput('u_color', Vec4(*mat.color, mat.alpha))
        np_.setShaderInput('u_emissive', Vec4(*(list(mat.emissive) + [mat.emis_strength])))
        np_.setShaderInput('u_spec', Vec4(mat.spec, mat.shin, 1.0 if mat.tex else 0.0, 0.0))
        if mat.tex:
            tex = texfn(mat.tex) if callable(texfn) else texfn.get(mat.tex)
            np_.setShaderInput('u_tex', tex)
        if mat.alpha < 1.0 or mat.trans:
            np_.setTransparency(TransparencyAttrib.MAlpha)
        if mat.double:
            np_.setTwoSided(True)
        return np_

    def _emit_split(self, root, name, part, tri, mat, shader, texfn):
        fmt = GeomVertexFormat.getV3n3c4t2()
        vdata = GeomVertexData(name, fmt, Geom.UHStatic)
        vdata.setNumRows(3)
        vw = GeomVertexWriter(vdata, 'vertex'); nw = GeomVertexWriter(vdata, 'normal')
        cw = GeomVertexWriter(vdata, 'color'); tw = GeomVertexWriter(vdata, 'texcoord')
        for i in tri:
            vw.addData3(*part.pos[i]); nw.addData3(*part.nrm[i])
            a = part.ao[i] if i < len(part.ao) else 1.0
            a = 1.0 - (1.0 - a) * mat.ao
            cw.addData4(a, a, a, 1.0)
            u, v = part.uv[i]; tw.addData2(u * mat.uvscale, v * mat.uvscale)
        prim = GeomTriangles(Geom.UHStatic); prim.addVertices(0, 1, 2); prim.closePrimitive()
        geom = Geom(vdata); geom.addPrimitive(prim)
        node = GeomNode(name); node.addGeom(geom)
        return self._dress(root.attachNewNode(node), mat, shader, texfn)


VERT = """#version 120
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform float u_cutaway;
uniform mat4 p3d_ModelViewMatrix;
uniform mat3 p3d_NormalMatrix;
attribute vec4 p3d_Vertex;
attribute vec3 p3d_Normal;
attribute vec4 p3d_Color;
attribute vec2 p3d_MultiTexCoord0;
varying vec3 v_n;
varying vec3 v_p;
varying vec2 v_uv;
varying vec4 v_c;
void main() {
  vec4 vertex = p3d_Vertex;
  // In the high camera only, lower tall architecture above the playable floor.
  vertex.z -= u_cutaway * max(0.0, vertex.z - 1.25);
  vec4 pv = p3d_ModelViewMatrix * vertex;
  v_p = pv.xyz;
  v_n = normalize(p3d_NormalMatrix * p3d_Normal);
  v_uv = p3d_MultiTexCoord0;
  v_c = p3d_Color;
  gl_Position = p3d_ModelViewProjectionMatrix * vertex;
}
"""

FRAG = """#version 120
uniform sampler2D u_tex;
uniform vec4 p3d_ColorScale;
uniform vec4 u_color;
uniform vec4 u_emissive;
uniform vec4 u_spec;
uniform vec3 u_sky;
uniform vec3 u_ground;
uniform float u_ambient;
uniform vec3 u_upView;
uniform vec3 u_sunDir;
uniform vec3 u_sunColor;
uniform vec3 u_fogColor;
uniform float u_fogNear;
uniform float u_fogFar;
uniform float u_aoPower;
uniform vec4 u_l0; uniform vec3 u_lc0; uniform vec3 u_lp0;
uniform vec4 u_l1; uniform vec3 u_lc1; uniform vec3 u_lp1;
uniform vec4 u_l2; uniform vec3 u_lc2; uniform vec3 u_lp2;
uniform vec4 u_l3; uniform vec3 u_lc3; uniform vec3 u_lp3;
uniform vec4 u_l4; uniform vec3 u_lc4; uniform vec3 u_lp4;
uniform vec4 u_l5; uniform vec3 u_lc5; uniform vec3 u_lp5;
varying vec3 v_n;
varying vec3 v_p;
varying vec2 v_uv;
varying vec4 v_c;

vec3 lightPt(vec3 N, vec3 V, vec3 lp, vec3 lc, float radius, vec3 base, float spec, float shin) {
  if (radius <= 0.001) return vec3(0.0);
  vec3 L = lp - v_p;
  float d = length(L);
  L = L / max(d, 0.0001);
  float att = clamp(1.0 - pow(d / radius, 2.0), 0.0, 1.0);
  att *= att;
  float ndl = max(dot(N, L), 0.0);
  vec3 diff = base * lc * ndl * att;
  vec3 H = normalize(L + V);
  float sp = pow(max(dot(N, H), 0.0), shin) * spec * att * (ndl > 0.0 ? 1.0 : 0.0);
  return diff + lc * sp;
}

void main() {
  vec4 tex = vec4(1.0);
  if (u_spec.z > 0.5) tex = texture2D(u_tex, v_uv);
  vec3 base = u_color.rgb * tex.rgb * v_c.rgb;
  float ao = pow(v_c.r, u_aoPower);
  vec3 N = normalize(v_n);
  vec3 V = normalize(-v_p);
  if (dot(N, V) < 0.0 && !gl_FrontFacing) N = -N;
  float hemi = 0.5 + 0.5 * dot(N, normalize(u_upView));
  vec3 amb = mix(u_ground, u_sky, hemi) * u_ambient;
  amb *= mix(1.0, ao, 0.9);
  float ndl = max(dot(N, normalize(u_sunDir)), 0.0);
  vec3 sun = u_sunColor * ndl * mix(1.0, ao, 0.55);
  vec3 col = base * (amb + sun);
  col += lightPt(N, V, u_lp0, u_lc0, u_l0.w, base, u_spec.x, u_spec.y);
  col += lightPt(N, V, u_lp1, u_lc1, u_l1.w, base, u_spec.x, u_spec.y);
  col += lightPt(N, V, u_lp2, u_lc2, u_l2.w, base, u_spec.x, u_spec.y);
  col += lightPt(N, V, u_lp3, u_lc3, u_l3.w, base, u_spec.x, u_spec.y);
  col += lightPt(N, V, u_lp4, u_lc4, u_l4.w, base, u_spec.x, u_spec.y);
  col += lightPt(N, V, u_lp5, u_lc5, u_l5.w, base, u_spec.x, u_spec.y);
  col += u_emissive.rgb * u_emissive.a;
  float d = length(v_p);
  float fog = clamp((d - u_fogNear) / max(u_fogFar - u_fogNear, 0.001), 0.0, 1.0);
  col = mix(col, u_fogColor, fog * fog);
  col = col * p3d_ColorScale.rgb + .045 * sqrt(max(base, vec3(0.0)));
  // Keep bright stone and metal from clipping to featureless white.
  col = col / (1.0 + 0.36 * col);
  gl_FragColor = vec4(pow(max(col, vec3(0.0)), vec3(0.83)), u_color.a * tex.a * p3d_ColorScale.a);
}
"""


def make_shader():
    return Shader.make(Shader.SL_GLSL, VERT, FRAG)
