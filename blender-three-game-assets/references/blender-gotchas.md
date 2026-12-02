# Blender → glTF → three.js 坑位清单

每条都是真踩过的，按发生频率排序。

## 1. 坐标系：Y-up（three/glTF） vs Z-up（Blender）

**症状**：模型躺在地上、悬空 8 米、树是横的、包围盒高度离谱。

**规则**：spec 一律 Y-up 米制（x 右、y 上、z 朝观察者）。`build_scene.py` 内部用
`W_b = M · W_s`（`M = Rx(+90°)`）换算，几何创建后 `data.transform(M_inv)`；
导出仍用 `export_yup=True`。

**注意**：`matrix_world` 里若同时含非均匀缩放和旋转，Blender 会丢剪切。所以尺寸必须
通过 `W_s` 的缩放项给出——先 `obj.scale = ...` 再覆盖 `matrix_world` 会把尺寸清掉。

## 2. join 前必须 apply 变换

**症状**：人物变成 4.5 米宽、矮胖、部件飞散；整体只剩第一件的尺寸。

**原因**：`bpy.ops.object.join()` 把其他物体变换到**活动物体**的局部空间。活动物体带
非均匀缩放（例如腿 0.075/0.78/0.075）时，join 结果活在那个空间里，之后换矩阵就变形。

**修法**：
```python
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)  # 先烘
bpy.ops.object.join()
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)   # 原点归世界
obj.matrix_world = M @ (Matrix.Translation(loc) @ rot) @ M_INV            # 再摆位
```

## 3. 程序化节点 / Geometry Nodes 不导出

glTF 只有 PBR 槽位：base color、metallic-roughness、normal、occlusion、emissive、alpha。
Noise / Voronoi / Mix / 自定义 shader 节点**全部丢失**。

**修法**：Cycles 烘焙（Base Color、Roughness、Normal）成贴图再导出。这是从 Blender 到
three.js 视觉落差最大的单一原因。

## 4. 尺度不对

导出后 bbox 高度和预期差 100 倍 = 单位问题（Blender unit scale / 场景单位）。
three.js 里 1 unit = 1m。用 `validate_glb.py --expect-height` 卡住。

## 5. 修改器没烘

`export_apply=True` 才会把倒角/镜像/阵列烘进网格。导出后可用顶点数反查：立方体 8 顶点，
3 段倒角约 384 顶点。

## 6. Emission 强度 > 1

需要 `KHR_materials_emissive_strength`。Blender 5.x 的 Principled BSDF 输入名是
`Emission Color` + `Emission Strength`；导出后查 `extensionsUsed`。

## 7. 多个动作 → 多个 clip

`export_animation_mode="ACTIONS"`；Action 名即 clip 名。骨架动画挂在 Armature 的
`animation_data.action`，物体动画挂在 object 的 action，两者都会导出。

## 8. 网格名

glb 里 `mesh.name` 来自 **mesh data** 名，不是 object 名。两个都设：
```python
obj.name = name; obj.data.name = name
```

## 9. 法线与 UV

- 缺 `NORMAL` → three 里黑面/塑料感
- 用 `DoubleSide` 掩盖背面问题是假通过；验收时切 `FrontSide` 看有没有面消失
- 有贴图却没 `TEXCOORD_0` → UV 丢了

## 10. three.js 侧

- 多实例必须 `SkeletonUtils.clone(gltf.scene)`；`.clone()` 共享骨骼，动画互串
- `map.colorSpace = THREE.SRGBColorSpace`
- 打开 `renderer.debug.checkShaderErrors = true`，否则 shader 编译失败是静默的
- 阴影：模型内部要 `castShadow/receiveShadow`，`shadow.camera` 必须覆盖包围盒

## 11. 相机取景（伪"模型坏了"）

物体看着巨大/穿模，往往是机位在模型里或 `dist` 太小。检查顺序：包围盒 → 相机位置与
目标 → `near/far` → FOV。Y-up 下"机位高于目标"是 `dir.y > 0`。
