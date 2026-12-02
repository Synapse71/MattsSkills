"""
spec → glb：声明式场景构建器（Blender 5.x，headless）

为什么存在：让 agent 写 **JSON 规格**，而不是每次几百行 bpy。
所有坐标/尺寸都按 **Y-up（three.js / glTF 约定，米）** 书写，
内部自动换算到 Blender 的 Z-up，导出时再由 glTF 导出器保证 +Y up。

图元尺寸语义（全部 Y-up）：
  box     size = [w, h, d]
  cyl     size = [radius, height, segments?]
  cone    size = [radius, height, segments?]
  sphere  size = [radius, segments?, rings?]
  torus   size = [major_r, minor_r, major_seg?, minor_seg?]
公共字段：
  loc [x,y,z]  rot [rx,ry,rz] 角度  scale [sx,sy,sz]
  material     材质名
  bevel {width,segments,angle}      导出时 Apply
  ground: true 自动落到 y=0（按包围盒底）
  repeat {count, offset}            复制排列（篱笆/立柱/树）
  mirror_x: true                    镜像复制一份

用法：
  blender -b -P build_scene.py -- spec.json out.glb
"""
import bpy
import json
import math
import os
import sys
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------- 参数
argv = sys.argv
args = argv[argv.index("--") + 1:] if "--" in argv else []
if len(args) < 2:
    raise SystemExit("usage: blender -b -P build_scene.py -- spec.json out.glb")
spec_path, out_path = args[0], args[1]
spec = json.load(open(spec_path))
os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

UP = (spec.get("up") or "y").lower()
# spec(Y-up) → blender(Z-up)
M = Matrix.Rotation(math.radians(90), 4, "X") if UP == "y" else Matrix.Identity(4)
M_INV = M.inverted()

# ---------------------------------------------------------------- 材质
MATS = {}


def s2l(c):
    """sRGB → linear"""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def make_material(name, d):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    if d.get("color"):
        b.inputs["Base Color"].default_value = tuple(s2l(c) for c in d["color"]) + (1.0,)
    b.inputs["Metallic"].default_value = float(d.get("metallic", 0.0))
    b.inputs["Roughness"].default_value = float(d.get("roughness", 0.5))
    if d.get("emission"):
        if "Emission Color" in b.inputs:
            b.inputs["Emission Color"].default_value = tuple(s2l(c) for c in d["emission"]) + (1.0,)
        b.inputs["Emission Strength"].default_value = float(d.get("emission_strength", 1.0))
    if d.get("alpha") is not None and float(d["alpha"]) < 1.0:
        b.inputs["Alpha"].default_value = float(d["alpha"])
        mat.blend_method = "BLEND"
    return mat


for n, d in (spec.get("materials") or {}).items():
    MATS[n] = make_material(n, d)
FALLBACK = make_material("_default", {"color": [0.72, 0.72, 0.74], "roughness": 0.6})

SEG_DEFAULT = {"cyl": 24, "cone": 20, "sphere": 20, "torus": 24}


def add_primitive(kind, size, name):
    """创建单位图元；返回 (obj, 缩放向量)。
    几何被转到 spec 轴（Y-up），尺寸通过 matrix_world 的缩放给出。"""
    s = list(size)
    if kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        obj = bpy.context.object
        scale = (s[0], s[1], s[2])
    elif kind == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=int(s[2]) if len(s) > 2 else SEG_DEFAULT["cyl"], radius=1.0, depth=1.0)
        obj = bpy.context.object
        scale = (s[0], s[1], s[0])
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(
            vertices=int(s[2]) if len(s) > 2 else SEG_DEFAULT["cone"],
            radius1=1.0, radius2=0.0, depth=1.0)
        obj = bpy.context.object
        scale = (s[0], s[1], s[0])
    elif kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=int(s[1]) if len(s) > 1 else SEG_DEFAULT["sphere"],
            ring_count=int(s[2]) if len(s) > 2 else 12,
            radius=1.0)
        obj = bpy.context.object
        scale = (s[0], s[0], s[0])
    elif kind == "torus":
        bpy.ops.mesh.primitive_torus_add(
            major_radius=s[0], minor_radius=s[1],
            major_segments=int(s[2]) if len(s) > 2 else SEG_DEFAULT["torus"],
            minor_segments=int(s[3]) if len(s) > 3 else 10)
        obj = bpy.context.object
        scale = (1.0, 1.0, 1.0)
    else:
        raise ValueError(f"unknown primitive: {kind}")

    obj.name = name
    obj.data.name = name
    # 单位图元的几何转到 spec 轴，之后用 matrix_world 摆放
    obj.data.transform(M_INV)
    return obj, scale


def place(obj, loc, rot_deg, scale):
    """把 spec 空间的变换写成 Blender 世界矩阵：W_b = M · W_s"""
    W_s = (Matrix.Translation(Vector(loc))
           @ Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
           @ Matrix.Diagonal((*scale, 1.0)))
    obj.matrix_world = M @ W_s


def add_bevel(obj, d):
    m = obj.modifiers.new("Bevel", "BEVEL")
    m.width = float(d.get("width", 0.01))
    m.segments = int(d.get("segments", 2))
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(float(d.get("angle", 40)))


def add_smooth(obj, angle=35.0):
    for p in obj.data.polygons:
        p.use_smooth = True
    try:
        obj.modifiers.new("SmoothByAngle", "SMOOTH_BY_ANGLE").angle = math.radians(angle)
    except Exception:
        pass


# ---------------------------------------------------------------- 人形
def build_humanoid(o):
    """低模人形（Y-up，脚底 y=0 前的局部坐标），join 成一个 mesh"""
    h = float(o.get("height", 1.7))
    s = h / 1.7
    skin = MATS.get(o.get("skin", ""), FALLBACK)
    cloth = MATS.get(o.get("cloth", ""), FALLBACK)
    dark = MATS.get(o.get("dark", ""), FALLBACK)
    arm_sw = math.radians(float(o.get("arm_swing", 0.0)))
    leg_sw = math.radians(float(o.get("leg_swing", 0.0)))

    parts = []

    def part(kind, size, loc, rot=(0, 0, 0), mat=None, name="p"):
        ob, sc = add_primitive(kind, size, name)
        place(ob, loc, rot, sc)
        if mat:
            ob.data.materials.append(mat)
        parts.append(ob)
        return ob

    leg_len = 0.78 * s
    for sx in (-1, 1):
        part("cyl", [0.075 * s, leg_len, 10], (sx * 0.10 * s, leg_len / 2, 0),
             (leg_sw * (1 if sx > 0 else -1), 0, 0), dark, f"{o['name']}_leg")
        part("box", [0.13 * s, 0.07 * s, 0.22 * s], (sx * 0.10 * s, 0.035 * s, 0.03 * s),
             (0, 0, 0), dark, f"{o['name']}_foot")
    part("box", [0.26 * s, 0.20 * s, 0.16 * s], (0, leg_len + 0.10 * s, 0), (0, 0, 0), cloth, f"{o['name']}_hips")
    torso_h = 0.52 * s
    part("box", [0.30 * s, torso_h, 0.19 * s], (0, leg_len + 0.20 * s + torso_h / 2, 0), (0, 0, 0), cloth, f"{o['name']}_torso")

    arm_len = 0.62 * s
    for sx in (-1, 1):
        shoulder_y = leg_len + 0.20 * s + torso_h - 0.10 * s
        ob, sc = add_primitive("cyl", [0.06 * s, arm_len, 8], f"{o['name']}_arm")
        # 单位圆柱先沿局部 -Y 偏移 0.5：缩放后变成「肩为原点、向下垂」
        ob.data.transform(Matrix.Translation((0, -0.5, 0)))
        place(ob, (sx * 0.20 * s, shoulder_y, 0), (arm_sw * (1 if sx > 0 else -1), 0, 0), sc)
        ob.data.materials.append(skin)
        parts.append(ob)

    neck_h = 0.05 * s
    head_y = leg_len + 0.20 * s + torso_h + neck_h
    part("cyl", [0.05 * s, neck_h, 8], (0, head_y + neck_h / 2, 0), (0, 0, 0), skin, f"{o['name']}_neck")
    part("sphere", [0.115 * s, 16, 10], (0, head_y + neck_h + 0.11 * s, 0), (0, 0, 0), skin, f"{o['name']}_head")

    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    # 关键：join 前先把各件的 rotation/scale 烘进网格。
    # 否则 join 结果停留在第一件的非均匀缩放空间里，再换矩阵就会整体变形。
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = o["name"]
    obj.data.name = o["name"]
    # 把 join 后的原点/缩放彻底烘平，再统一摆到 spec 空间的位置
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    loc = Vector(o.get("loc", [0, 0, 0]))
    rot = Euler([math.radians(a) for a in o.get("rot", [0, 0, 0])], "XYZ")
    obj.matrix_world = M @ (Matrix.Translation(loc) @ rot.to_matrix().to_4x4()) @ M_INV

    # 归一化到请求的准确身高（脚底仍在 y=0）
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    cur_h = max(p.z for p in pts) - min(p.z for p in pts)
    if cur_h > 1e-6:
        k = h / cur_h
        obj.scale = (obj.scale[0] * k, obj.scale[1] * k, obj.scale[2] * k)
    return obj


# ---------------------------------------------------------------- 构建
created = []
for o in spec.get("objects", []):
    kind = o.get("type", "box")
    name = o.get("name") or f"obj_{len(created)}"

    if kind == "humanoid":
        created.append(build_humanoid(o))
        continue

    obj, sc = add_primitive(kind, o.get("size", [1, 1, 1]), name)
    obj.data.materials.append(MATS.get(o.get("material", ""), FALLBACK))
    us = o.get("scale", [1, 1, 1])
    place(obj, o.get("loc", [0, 0, 0]), o.get("rot", [0, 0, 0]),
          (sc[0] * us[0], sc[1] * us[1], sc[2] * us[2]))
    if o.get("bevel"):
        add_bevel(obj, o["bevel"])
    if o.get("smooth"):
        add_smooth(obj, o.get("smooth_angle", 35.0))

    if o.get("ground"):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
        min_z = min(p.z for p in pts)
        obj.matrix_world = Matrix.Translation((0, 0, -min_z)) @ obj.matrix_world

    rep = o.get("repeat") or {}
    for i in range(1, int(rep.get("count", 1))):
        off = Vector(rep.get("offset", [0, 0, 0])) * i
        c = obj.copy()
        c.data = obj.data.copy()
        c.name = f"{name}_{i}"
        c.data.name = c.name
        c.matrix_world = Matrix.Translation(M @ off) @ obj.matrix_world
        scene.collection.objects.link(c)
        created.append(c)

    if o.get("mirror_x"):
        c = obj.copy()
        c.data = obj.data.copy()
        c.name = f"{name}_mx"
        c.data.name = c.name
        c.matrix_world = (Matrix.Diagonal((-1, 1, 1, 1)) @ M @ Matrix.Translation((0, 0, 0)) @ M.inverted()) @ obj.matrix_world
        scene.collection.objects.link(c)
        created.append(c)

    created.append(obj)

# ---------------------------------------------------------------- join
if spec.get("join"):
    bpy.ops.object.select_all(action="DESELECT")
    meshes = [o for o in scene.objects if o.type == "MESH"]
    for o in meshes:
        o.select_set(True)
    if meshes:
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()

# ---------------------------------------------------------------- 导出
bpy.ops.object.select_all(action="DESELECT")
meshes = [o for o in scene.objects if o.type == "MESH"]
for o in meshes:
    o.select_set(True)
if meshes:
    bpy.context.view_layer.objects.active = meshes[0]

bpy.ops.export_scene.gltf(
    filepath=out_path,
    export_format="GLB",
    use_selection=False,
    export_apply=True,
    export_yup=True,
    export_animations=True,
    export_skins=True,
    export_materials="EXPORT",
    export_extras=True,
)

print("BUILD_OK", out_path, os.path.getsize(out_path), "bytes", len(meshes), "meshes")
