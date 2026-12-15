"""Low-poly mesh construction helpers (pure python, Z-up, right handed)."""
import math
from panda3d.core import GeomVertexFormat, GeomVertexData, GeomVertexWriter, Geom, GeomTriangles, GeomNode, Vec3, Vec4, NodePath

TAU = math.pi * 2


def vadd(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def vsub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def vmul(a, s): return (a[0]*s, a[1]*s, a[2]*s)
def vdot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def vcross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def vlen(a): return math.sqrt(vdot(a, a))
def vnorm(a):
    l = vlen(a) or 1.0
    return (a[0]/l, a[1]/l, a[2]/l)
def vlerp(a, b, t): return (a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t, a[2]+(b[2]-a[2])*t)


def rotz(p, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (p[0]*c - p[1]*s, p[0]*s + p[1]*c, p[2])


class Part:
    """One material batch: triangles with per-vertex pos/normal/uv/ao."""
    def __init__(self, mat):
        self.mat = mat
        self.pos = []
        self.nrm = []
        self.uv = []
        self.ao = []
        self.idx = []

    def vert(self, p, n, uv, ao=1.0):
        self.pos.append(p); self.nrm.append(n); self.uv.append(uv); self.ao.append(ao)
        return len(self.pos) - 1

    def tri(self, a, b, c, n=None, uvs=((0, 0), (1, 0), (1, 1))):
        n = n or vnorm(vcross(vsub(b, a), vsub(c, a)))
        i = [self.vert(p, n, uvs[k]) for k, p in enumerate((a, b, c))]
        self.idx.append(tuple(i))

    def quad(self, a, b, c, d, n=None, uvs=((0, 0), (1, 0), (1, 1), (0, 1)), flip=False):
        n = n or vnorm(vcross(vsub(b, a), vsub(c, a)))
        i = [self.vert(p, n, uvs[k]) for k, p in enumerate((a, b, c, d))]
        if flip:
            self.idx += [(i[0], i[2], i[1]), (i[0], i[3], i[2])]
        else:
            self.idx += [(i[0], i[1], i[2]), (i[0], i[2], i[3])]

    def poly(self, pts, n=None, uvs=None, flip=False):
        """Fan triangulate a convex polygon."""
        n = n or vnorm(vcross(vsub(pts[1], pts[0]), vsub(pts[2], pts[0])))
        uvs = uvs or [(p[0], p[1]) for p in pts]
        base = len(self.pos)
        for k, p in enumerate(pts):
            self.vert(p, n, uvs[k])
        for k in range(1, len(pts) - 1):
            t = (base, base + k, base + k + 1)
            self.idx.append((t[0], t[2], t[1]) if flip else t)

    def box_geo(self, c, size, rot=0.0, uvscale=1.0):
        sx, sy, sz = size[0] / 2, size[1] / 2, size[2] / 2
        corners = [(-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
                   (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz)]
        corners = [vadd(rotz(p, rot), c) for p in corners]
        faces = [(0, 1, 2, 3, (0, 0, -1)), (4, 7, 6, 5, (0, 0, 1)),
                 (0, 4, 5, 1, (0, -1, 0)), (1, 5, 6, 2, (1, 0, 0)),
                 (2, 6, 7, 3, (0, 1, 0)), (3, 7, 4, 0, (-1, 0, 0))]
        for f in faces:
            a, b, cc, d, n = f
            self._quad_out([corners[a], corners[b], corners[cc], corners[d]], rotz(n, rot), uvscale)

    def _quad_out(self, pts, n, uvscale=1.0):
        gn = vnorm(vcross(vsub(pts[1], pts[0]), vsub(pts[2], pts[0])))
        if vdot(gn, n) < 0:
            pts = [pts[0], pts[3], pts[2], pts[1]]
        w = vlen(vsub(pts[1], pts[0])) * uvscale
        h = vlen(vsub(pts[3], pts[0])) * uvscale
        self.quad(pts[0], pts[1], pts[2], pts[3], n, ((0, 0), (w, 0), (w, h), (0, h)))

    def _tri_out(self, pts, n):
        gn = vnorm(vcross(vsub(pts[1], pts[0]), vsub(pts[2], pts[0])))
        if vdot(gn, n) < 0:
            pts = [pts[0], pts[2], pts[1]]
        self.tri(pts[0], pts[1], pts[2], n, ((0, 0), (1, 0), (0.5, 1)))

    def bevel_box(self, c, size, b=0.04, rot=0.0, uvscale=1.0):
        """Chamfered box: six inset faces, twelve edge chamfers, eight corner tris."""
        ext = [size[0] / 2, size[1] / 2, size[2] / 2]
        b = min(b, ext[0] * 0.48, ext[1] * 0.48, ext[2] * 0.48)
        def P(vals):
            return tuple(vals)
        def rot_pt(p):
            q = rotz(p, rot)
            return vadd(q, c)
        def rot_n(n):
            return rotz(n, rot)
        # faces
        for a in range(3):
            for sgn in (-1, 1):
                u, v = [i for i in range(3) if i != a]
                n = [0.0, 0.0, 0.0]; n[a] = float(sgn)
                pts = []
                for (su, sv) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    p = [0.0, 0.0, 0.0]
                    p[a] = sgn * (ext[a] - b); p[u] = su * (ext[u] - b); p[v] = sv * (ext[v] - b)
                    pts.append(rot_pt(P(p)))
                self._quad_out(pts, rot_n(n), uvscale)
        # edges
        for a in range(3):
            for a2 in range(a + 1, 3):
                a3 = 3 - a - a2
                for s in (-1, 1):
                    for s2 in (-1, 1):
                        n = [0.0, 0.0, 0.0]; n[a] = s; n[a2] = s2
                        def mk(fa, fa2, s3):
                            p = [0.0, 0.0, 0.0]
                            p[a] = s * (ext[a] - b) if fa else s * ext[a]
                            p[a2] = s2 * (ext[a2] - b) if fa2 else s2 * ext[a2]
                            p[a3] = s3 * (ext[a3] - b)
                            return rot_pt(P(p))
                        pts = [mk(True, False, 1), mk(False, True, 1), mk(False, True, -1), mk(True, False, -1)]
                        self._quad_out(pts, rot_n(vnorm(n)), uvscale)
        # corners
        for s0 in (-1, 1):
            for s1 in (-1, 1):
                for s2 in (-1, 1):
                    ss = (s0, s1, s2)
                    pts = []
                    for k in range(3):
                        p = [ss[i] * (ext[i] - b) for i in range(3)]
                        p[k] = ss[k] * ext[k]
                        pts.append(rot_pt(P(p)))
                    self._tri_out(pts, rot_n(vnorm(ss)))

    def frustum(self, c, sb, st, h, rot=0.0, uvscale=1.0):
        """Box with different bottom/top footprints (battered walls, tapered towers)."""
        bx, by = sb[0] / 2, sb[1] / 2
        tx, ty = st[0] / 2, st[1] / 2
        z0, z1 = c[2] - h / 2, c[2] + h / 2
        bot = [(-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0)]
        top = [(-tx, -ty, z1), (tx, -ty, z1), (tx, ty, z1), (-tx, ty, z1)]
        bot = [vadd(rotz(p, rot), (c[0], c[1], 0)) for p in bot]
        top = [vadd(rotz(p, rot), (c[0], c[1], 0)) for p in top]
        for i in range(4):
            j = (i + 1) % 4
            n = vnorm(vcross(vsub(bot[j], bot[i]), vsub(top[i], bot[i])))
            w = vlen(vsub(bot[j], bot[i])) * uvscale
            self.quad(bot[i], bot[j], top[j], top[i], n, ((0, 0), (w, 0), (w, h * uvscale), (0, h * uvscale)))
        self.poly(top, (0, 0, 1), [(p[0] * uvscale, p[1] * uvscale) for p in top])
        self.poly(bot, (0, 0, -1), [(p[0] * uvscale, p[1] * uvscale) for p in bot], flip=True)

    def cylinder(self, c, r, h, seg=24, rot=0.0, cap=True, r_top=None, uvscale=1.0, capmat=None):
        rt = r if r_top is None else r_top
        z0, z1 = c[2] - h / 2, c[2] + h / 2
        ring0, ring1 = [], []
        for i in range(seg):
            a = TAU * i / seg + rot
            ring0.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a), z0))
            ring1.append((c[0] + rt * math.cos(a), c[1] + rt * math.sin(a), z1))
        circ = TAU * max(r, rt) * uvscale
        for i in range(seg):
            j = (i + 1) % seg
            a = TAU * (i + 0.5) / seg + rot
            n = (math.cos(a), math.sin(a), 0.0)
            u0, u1 = circ * i / seg, circ * (i + 1) / seg
            self.quad(ring0[i], ring0[j], ring1[j], ring1[i], n,
                      ((u0, 0), (u1, 0), (u1, h * uvscale), (u0, h * uvscale)))
        if cap:
            self.poly(ring1, (0, 0, 1), [(p[0] * uvscale, p[1] * uvscale) for p in ring1])
            self.poly(ring0, (0, 0, -1), [(p[0] * uvscale, p[1] * uvscale) for p in ring0], flip=True)

    def cone(self, c, r, h, seg=20, rot=0.0, uvscale=1.0):
        apex = (c[0], c[1], c[2] + h)
        ring = [(c[0] + r * math.cos(TAU * i / seg + rot), c[1] + r * math.sin(TAU * i / seg + rot), c[2]) for i in range(seg)]
        for i in range(seg):
            j = (i + 1) % seg
            a = TAU * (i + 0.5) / seg + rot
            n = vnorm((math.cos(a) * h, math.sin(a) * h, r))
            self.tri(ring[i], ring[j], apex, n, ((0, 0), (1, 0), (0.5, 1)))
        self.poly(ring, (0, 0, -1), [(p[0], p[1]) for p in ring], flip=True)

    def sphere(self, c, r, seg=20, rings=12, uvscale=1.0, squash=(1, 1, 1)):
        pts = []
        for j in range(rings + 1):
            phi = math.pi * j / rings
            row = []
            for i in range(seg):
                th = TAU * i / seg
                row.append((c[0] + r * math.sin(phi) * math.cos(th) * squash[0],
                            c[1] + r * math.sin(phi) * math.sin(th) * squash[1],
                            c[2] + r * math.cos(phi) * squash[2]))
            pts.append(row)
        for j in range(rings):
            for i in range(seg):
                k = (i + 1) % seg
                a, b, cc, d = pts[j][i], pts[j][k], pts[j + 1][k], pts[j + 1][i]
                u0, u1 = i / seg, (i + 1) / seg
                v0, v1 = j / rings, (j + 1) / rings
                start = len(self.pos)
                # Latitude grows downwards. Wind the outside counterclockwise
                # and use the ellipsoid gradient for smooth vertex normals.
                for point, uv in ((a, (u0, v0)), (d, (u0, v1)), (cc, (u1, v1)), (b, (u1, v0))):
                    normal = tuple((p - center) / (scale * scale)
                                   for p, center, scale in zip(point, c, squash))
                    self.vert(point, vnorm(normal), uv)
                if j < rings - 1:
                    self.idx.append((start, start + 1, start + 2))
                if j > 0:
                    self.idx.append((start, start + 2, start + 3))

    def lathe(self, profile, c=(0, 0, 0), seg=24, rot=0.0, uvscale=1.0, cap_top=False, cap_bottom=False):
        """profile: [(radius, z), ...] bottom to top."""
        rings = []
        for (r, z) in profile:
            rings.append([(c[0] + r * math.cos(TAU * i / seg + rot), c[1] + r * math.sin(TAU * i / seg + rot), c[2] + z) for i in range(seg)])
        for k in range(len(rings) - 1):
            r0, z0 = profile[k]; r1, z1 = profile[k + 1]
            dr, dz = r1 - r0, z1 - z0
            for i in range(seg):
                j = (i + 1) % seg
                a = TAU * (i + 0.5) / seg + rot
                n = vnorm((dz * math.cos(a), dz * math.sin(a), -dr))
                self.quad(rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i], n,
                          ((i / seg * 3, k / 3.0), ((i + 1) / seg * 3, k / 3.0), ((i + 1) / seg * 3, (k + 1) / 3.0), (i / seg * 3, (k + 1) / 3.0)))
        if cap_top and profile[-1][0] > 1e-5:
            self.poly(rings[-1], (0, 0, 1), [(p[0], p[1]) for p in rings[-1]])
        if cap_bottom and profile[0][0] > 1e-5:
            self.poly(rings[0], (0, 0, -1), [(p[0], p[1]) for p in rings[0]], flip=True)

    def torus(self, c, R, r, seg=24, sides=10, axis='z', uvscale=1.0):
        rings = []
        for i in range(seg):
            th = TAU * i / seg
            row = []
            for j in range(sides):
                ph = TAU * j / sides
                x = (R + r * math.cos(ph)) * math.cos(th)
                y = (R + r * math.cos(ph)) * math.sin(th)
                z = r * math.sin(ph)
                if axis == 'y': x, y, z = x, z, y
                elif axis == 'x': x, y, z = z, y, x
                row.append((c[0] + x, c[1] + y, c[2] + z))
            rings.append(row)
        for i in range(seg):
            for j in range(sides):
                i2, j2 = (i + 1) % seg, (j + 1) % sides
                a, b, cc, d = rings[i][j], rings[i2][j], rings[i2][j2], rings[i][j2]
                mid = vnorm(((a[0]+b[0]+cc[0]+d[0])/4 - c[0], (a[1]+b[1]+cc[1]+d[1])/4 - c[1], (a[2]+b[2]+cc[2]+d[2])/4 - c[2]))
                self.quad(a, b, cc, d, mid, ((i / seg, j / sides), ((i+1) / seg, j / sides), ((i+1) / seg, (j+1) / sides), (i / seg, (j+1) / sides)))

    def extrude(self, poly2d, z0, z1, plane='xz', offset=(0, 0, 0), uvscale=1.0, cap=True):
        """Extrude a 2D polygon. plane xz: poly is (x,z) extruded along y."""
        def to3(p, d):
            if plane == 'xz': q = (p[0], d, p[1])
            elif plane == 'xy': q = (p[0], p[1], d)
            else: q = (d, p[0], p[1])
            return vadd(q, offset)
        n = len(poly2d)
        front = [to3(p, z1) for p in poly2d]
        back = [to3(p, z0) for p in poly2d]
        # sides
        for i in range(n):
            j = (i + 1) % n
            a, b = poly2d[i], poly2d[j]
            if plane == 'xz':
                nrm = vnorm((b[1] - a[1], 0, -(b[0] - a[0])))
            elif plane == 'xy':
                nrm = vnorm((-(b[1] - a[1]), b[0] - a[0], 0))
            else:
                nrm = vnorm((0, -(b[1] - a[1]), b[0] - a[0]))
            self.quad(back[i], back[j], front[j], front[i], nrm,
                      ((0, 0), (vlen(vsub(front[j], front[i])) * uvscale, 0), (vlen(vsub(front[j], front[i])) * uvscale, (z1 - z0) * uvscale), (0, (z1 - z0) * uvscale)))
        if cap:
            nz = (0, -1, 0) if plane == 'xz' else (0, 0, 1)
            self.poly(front, nz, [(p[0] * uvscale, p[1] * uvscale) for p in poly2d])
            self.poly(back, vmul(nz, -1), [(p[0] * uvscale, p[1] * uvscale) for p in poly2d], flip=True)

    def arch_wall(self, width, height, thick, opening_w, opening_h, c=(0, 0, 0), seg=16, pointed=0.0, uvscale=0.5):
        """Wall in XZ plane (thickness along Y) with an arched opening. pointed>0 gives a pointed arch."""
        hw, hw2 = width / 2, opening_w / 2
        # side piers
        for sgn in (-1, 1):
            x0 = sgn * hw2 if sgn > 0 else -hw
            x1 = hw if sgn > 0 else -hw2
            cx = (x0 + x1) / 2
            self.box_geo((c[0] + cx, c[1], c[2] + opening_h / 2), (abs(x1 - x0), thick, opening_h), uvscale=uvscale)
        # spandrel above the arch: approximate with vertical slices
        top = opening_h + hw2 * (1.0 + pointed)
        y0, y1 = c[1] - thick / 2, c[1] + thick / 2
        cols = seg
        for i in range(cols):
            xa = -hw2 + opening_w * i / cols
            xb = -hw2 + opening_w * (i + 1) / cols
            za = self._arch_z(xa, hw2, opening_h, pointed)
            zb = self._arch_z(xb, hw2, opening_h, pointed)
            # quad from curve to top
            a = (c[0] + xa, y0, c[2] + za); b = (c[0] + xb, y0, c[2] + zb)
            cc = (c[0] + xb, y0, c[2] + top); d = (c[0] + xa, y0, c[2] + top)
            self.quad(a, b, cc, d, (0, -1, 0), ((xa, za), (xb, zb), (xb, top), (xa, top)))
            a2 = (c[0] + xa, y1, c[2] + za); b2 = (c[0] + xb, y1, c[2] + zb)
            cc2 = (c[0] + xb, y1, c[2] + top); d2 = (c[0] + xa, y1, c[2] + top)
            self.quad(a2, b2, cc2, d2, (0, 1, 0), ((xa, za), (xb, zb), (xb, top), (xa, top)), flip=True)
        # top band + sides of wall (thin edges)
        self.box_geo((c[0], c[1], c[2] + top + (height - top) / 2), (width, thick, max(0.01, height - top)), uvscale=uvscale)

    @staticmethod
    def _arch_z(x, hw2, oh, pointed):
        t = max(0.0, 1.0 - (x / hw2) ** 2)
        return oh + hw2 * math.sqrt(t) * (1.0 + pointed * (1.0 - math.sqrt(t)))

    def stairs(self, c, w, total_h, total_d, steps, uvscale=0.5, rot=0.0):
        sh = total_h / steps; sd = total_d / steps
        for i in range(steps):
            z = c[2] + sh * (i + 0.5)
            y = c[1] - total_d / 2 + sd * (i + 0.5)
            p = vadd((c[0], y, z), (0, 0, 0))
            pr = rotz((p[0] - c[0], p[1] - c[1], 0), rot)
            self.box_geo((c[0] + pr[0], c[1] + pr[1], z), (w, sd * 1.02, sh), rot=rot, uvscale=uvscale)
