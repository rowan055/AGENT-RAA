"""Headless render harness: environment, lights, camera, capture."""
import os
import numpy as np
from panda3d.core import (loadPrcFileData, Filename, Texture, TexturePool, Vec3, Vec4, Mat4, Point3,
                          PNMImage, NodePath, Camera, WindowProperties, PerspectiveLens, AmbientLight,
                          TransparencyAttrib, Vec2)
from direct.showbase.ShowBase import ShowBase
from . import mats

loadPrcFileData('', """
win-size 1600 900
framebuffer-srgb false
sync-video false
textures-power-2 none
gl-coordinate-system default
notify-level-display error
notify-level-glgsg error
""")
if os.name == "nt":
    # Match the Windows file system. The strict VFS check walks parent folders
    # that the game may be allowed to traverse but cannot enumerate.
    loadPrcFileData("", "vfs-case-sensitive false")


class Game(ShowBase):
    def __init__(self, w=1600, h=900, fov=50.0, post=True, ss=1.5, windowed=False):
        # Window size must be requested before the window is opened:
        # GraphicsWindow (onscreen) has no setSize(); only GraphicsBuffer (offscreen) does.
        loadPrcFileData('', 'win-size %d %d' % (w, h))
        loadPrcFileData("", "audio-library-name %s" % ("p3openal_audio" if windowed else "null"))
        ShowBase.__init__(self, windowType='onscreen' if windowed else 'offscreen')
        self.disableMouse()
        self.setFrameRateMeter(False)
        if (self.win.getXSize(), self.win.getYSize()) != (w, h):
            if hasattr(self.win, 'setSize'):
                self.win.setSize(w, h)
            else:
                props = WindowProperties()
                props.setSize(w, h)
                self.win.requestProperties(props)
        self.w, self.h = w, h
        self.render.setShaderInput("u_cutaway", 0.0)
        self.shader = mats.make_shader()
        self.texcache = {}
        self.env = dict(sky=(0.30, 0.33, 0.40), ground=(0.12, 0.10, 0.09), ambient=0.55,
                        sunDir=(0.4, 0.7, -0.9), sunColor=(1.0, 0.92, 0.80), fog=(0.05, 0.05, 0.07),
                        fogNear=14.0, fogFar=40.0, aoPower=1.0)
        self.plights = []
        self.camLens.setFov(fov)
        self.camLens.setAspectRatio(float(w) / float(h))
        self.camLens.setNearFar(0.1, 120)
        self.setup = None
        self.root = self.render.attachNewNode('world')
        # Default 1x1 white texture so untextured meshes still satisfy the shader's
        # u_tex sampler (strict drivers/Panda builds report a missing shader input).
        _white = PNMImage(1, 1)
        _white.fill(1.0, 1.0, 1.0)
        self.white_tex = Texture('white')
        self.white_tex.load(_white)
        self.root.setShaderInput('u_tex', self.white_tex)
        self.post = None
        # The shader needs its u_* inputs (view-space light/sun/up vectors depend on the
        # camera) before EVERY frame. draw() does this for offscreen captures; in windowed
        # mode Panda3D renders from its own igLoop, so refresh the inputs just before it.
        self.taskMgr.add(self._uniform_task, 'agentraa-apply-uniforms', sort=45)
        if post:
            from .post import PostFX
            self.post = PostFX(self, w, h, ss=ss)

    # ------------------------------------------------------------------ assets
    def tex(self, name):
        if name in self.texcache:
            return self.texcache[name]
        path = os.path.join(mats.TEXDIR, name + '.png')
        t = TexturePool.loadTexture(Filename.fromOsSpecific(path))
        if t is None:
            print('MISSING TEXTURE', name)
            t = TexturePool.loadTexture('models/maps/noise.rgb')
            if t is None:
                t = Texture(); t.setup2dTexture(4, 4, Texture.TUnsignedByte, Texture.FRgba)
        t.setWrapU(Texture.WMRepeat); t.setWrapV(Texture.WMRepeat)
        t.setMinfilter(Texture.FTLinearMipmapLinear); t.setMagfilter(Texture.FTLinear)
        t.setAnisotropicDegree(8)
        self.texcache[name] = t
        return t

    def set_bg(self, color):
        self.win.setClearColor(Vec4(*color, 1.0))
        if self.post:
            self.post.scene_buf.setClearColor(Vec4(*color, 1.0))
            for b in self.post.bufs:
                b.setClearColor(Vec4(0, 0, 0, 1))

    def set_env(self, **kw):
        self.env.update(kw)

    def add_light(self, pos, color, radius, intensity=1.0):
        self.plights.append((Vec3(*pos), Vec3(*color) * intensity, float(radius)))

    # ------------------------------------------------------------------ camera
    def look(self, eye, target, fov=None, roll=0.0):
        if fov: self.camLens.setFov(fov)
        self.cam.setPos(*eye)
        self.cam.lookAt(*target)
        if roll:
            self.cam.setR(self.cam.getR() + roll)

    def _apply_uniforms(self):
        e = self.env
        # Match p3d_ModelViewMatrix: world to camera, then Panda to GL axes.
        view = self.render.getMat(self.cam)
        def gl_axes(v):
            return Vec3(v.x, v.z, -v.y)

        up = gl_axes(view.xformVec(Vec3(0, 0, 1))).normalized()
        sd = e['sunDir']
        sun = gl_axes(view.xformVec(Vec3(-sd[0], -sd[1], -sd[2]))).normalized()
        R = self.root
        R.setShaderInput('u_sky', Vec3(*e['sky']))
        R.setShaderInput('u_ground', Vec3(*e['ground']))
        R.setShaderInput('u_ambient', float(e['ambient']))
        R.setShaderInput('u_upView', up)
        R.setShaderInput('u_sunDir', sun)
        R.setShaderInput('u_sunColor', Vec3(*e['sunColor']))
        R.setShaderInput('u_fogColor', Vec3(*e['fog']))
        R.setShaderInput('u_fogNear', float(e['fogNear']))
        R.setShaderInput('u_fogFar', float(e['fogFar']))
        R.setShaderInput('u_aoPower', float(e.get('aoPower', 1.0)))
        for i in range(6):
            if i < len(self.plights):
                p, c, r = self.plights[i]
                vp = gl_axes(view.xform(Vec4(p[0], p[1], p[2], 1.0)))
                R.setShaderInput('u_l%d' % i, Vec4(vp.x, vp.y, vp.z, r))
                R.setShaderInput('u_lc%d' % i, Vec3(c))
                R.setShaderInput('u_lp%d' % i, Vec3(vp.x, vp.y, vp.z))
            else:
                R.setShaderInput('u_l%d' % i, Vec4(0, 0, 0, 0))
                R.setShaderInput('u_lc%d' % i, Vec3(0, 0, 0))
                R.setShaderInput('u_lp%d' % i, Vec3(0, 0, 0))

    def _uniform_task(self, task):
        self._apply_uniforms()
        return task.cont

    def draw(self, n=3):
        for _ in range(n):
            self._apply_uniforms()
            self.graphicsEngine.renderFrame()

    def capture(self, path, n=5, **postkw):
        if self.post:
            if postkw: self.post.set(**postkw)
            self.post.params['time'] = 0.37
            self.post.apply()
        self.draw(n)
        img = PNMImage()
        if self.win.getScreenshot(img):
            img.write(Filename.fromOsSpecific(path))
        else:
            self.win.saveScreenshot(Filename.fromOsSpecific(path))
        return path

    def clear(self):
        self.root.removeNode()
        self.root = self.render.attachNewNode('world')
        self.plights = []
