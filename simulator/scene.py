# -*- coding: utf-8 -*-
"""
scene.py — 場景定義 (物體列表 + 背景)

座標系約定 (整個 simulator 共用):
    - 感測器 (LiDAR) 位於原點 (0, 0, 0)
    - +Z 為光軸方向 (射向場景,距離為正)
    - +X 向右,+Y 向上
    - 單位:公尺 (m)

本模組只負責「描述場景」(資料結構 + 工廠函式),不做任何幾何運算。
raycasting 由 geometry.py 負責,反射光學由 optics.py 負責,彼此不耦合 (CLAUDE.md §9.1)。

material_id / object_id 約定:
    0 = 背景 (background wall)
    1, 2, 3, ... = 各前景物體 (依加入順序)
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional
import numpy as np


class ObjectType(Enum):
    """支援的解析幾何物體類型 (對應 geometry.py 的 intersection 實作)。"""
    PLANE = "plane"        # 有限矩形平面,正面朝向感測器 (法向 -Z)
    BOX = "box"            # 軸對齊方塊 (AABB),中心 + 三軸尺寸
    CYLINDER = "cylinder"  # 直立圓柱 (軸平行 +Y),中心 + (半徑, 高度)


@dataclass
class SceneObject:
    """
    單一前景物體。

    欄位:
        obj_type      : ObjectType,幾何類型
        object_id     : int,場景內唯一 id (>=1,0 保留給背景)
        position      : (3,) np.ndarray,物體中心座標 (m)
        size          : (3,) np.ndarray,尺寸 (m),依類型解讀:
                          - PLANE   : (width_x, height_y, _) 後者忽略,平面厚度為 0
                          - BOX     : (size_x, size_y, size_z) 全尺寸 (非半長)
                          - CYLINDER: (radius, height, _) 後者忽略
        rho_specular  : float,鏡面反射率分量 (specular),作為 Cook-Torrance 的 Fresnel F0
        rho_diffuse   : float,漫反射率分量 (diffuse / Lambertian)
        roughness     : float,表面粗糙度 m (Beckmann),越小越像鏡子 (glare 越強);範圍約 (0, 1]
        name          : str,人類可讀名稱 (debug 用)

    反射率約定 (供 optics.py 使用):
        總反射率 rho ≈ rho_specular + rho_diffuse;is_hr 判定用 rho > 0.7 (CLAUDE.md §6.4)
    """
    obj_type: ObjectType
    object_id: int
    position: np.ndarray
    size: np.ndarray
    rho_specular: float
    rho_diffuse: float
    roughness: float = 0.1
    name: str = ""

    def __post_init__(self):
        # 統一轉成 float ndarray,避免 list / int 混入造成後續向量化出錯
        self.position = np.asarray(self.position, dtype=np.float64).reshape(3)
        self.size = np.asarray(self.size, dtype=np.float64).reshape(3)

    @property
    def rho_total(self) -> float:
        """總反射率 (specular + diffuse),供 GT 與 is_hr 判定使用。"""
        return self.rho_specular + self.rho_diffuse

    @property
    def is_hr(self) -> bool:
        """是否為高反射 (High-Reflective) 物體,門檻 rho > 0.7 (CLAUDE.md §6.4)。"""
        return self.rho_total > 0.7


@dataclass
class Background:
    """
    背景牆:位於 z = z_m 的無限大平面,法向朝向感測器 (-Z)。
    object_id 固定為 0。
    """
    z_m: float
    rho_specular: float = 0.0
    rho_diffuse: float = 0.5
    roughness: float = 0.5      # 背景牆通常較粗糙 (漫反射為主),鏡面分量幾乎為 0
    object_id: int = 0

    @property
    def rho_total(self) -> float:
        return self.rho_specular + self.rho_diffuse

    @property
    def is_hr(self) -> bool:
        return self.rho_total > 0.7


@dataclass
class Scene:
    """
    完整場景 = 背景 + 前景物體列表。

    欄位:
        name       : str,場景名稱 (對應 CLAUDE.md §7 的 S1~S6)
        background : Background
        objects    : List[SceneObject]
    """
    name: str
    background: Background
    objects: List[SceneObject] = field(default_factory=list)

    def add(self, obj: SceneObject) -> SceneObject:
        """加入一個前景物體並回傳它 (方便鏈式建構)。"""
        self.objects.append(obj)
        return obj

    def reflectivity_lookup(self):
        """
        建立 object_id -> (rho_specular, rho_diffuse, roughness) 的查表陣列,供 optics.py 向量化使用。

        回傳:
            rho_spec  : (max_id+1,) np.ndarray
            rho_diff  : (max_id+1,) np.ndarray
            roughness : (max_id+1,) np.ndarray
            index 0 為背景。
        """
        max_id = max([self.background.object_id] + [o.object_id for o in self.objects])
        rho_spec = np.zeros(max_id + 1, dtype=np.float64)
        rho_diff = np.zeros(max_id + 1, dtype=np.float64)
        roughness = np.full(max_id + 1, 0.1, dtype=np.float64)
        rho_spec[self.background.object_id] = self.background.rho_specular
        rho_diff[self.background.object_id] = self.background.rho_diffuse
        roughness[self.background.object_id] = self.background.roughness
        for o in self.objects:
            rho_spec[o.object_id] = o.rho_specular
            rho_diff[o.object_id] = o.rho_diffuse
            roughness[o.object_id] = o.roughness
        return rho_spec, rho_diff, roughness

    def summary(self) -> str:
        """回傳場景摘要字串 (英文,debug checkpoint 用)。"""
        lines = [f"Scene '{self.name}': background wall at z={self.background.z_m:.2f}m "
                 f"(rho={self.background.rho_total:.2f}), {len(self.objects)} object(s)"]
        for o in self.objects:
            lines.append(
                f"  - id={o.object_id} {o.obj_type.value:8s} '{o.name}' "
                f"pos={o.position.tolist()} size={o.size.tolist()} "
                f"rho={o.rho_total:.2f} (spec={o.rho_specular:.2f} diff={o.rho_diffuse:.2f} "
                f"m={o.roughness:.2f}){' [HR]' if o.is_hr else ''}"
            )
        return "\n".join(lines)


# =============================================================================
# 工廠函式 (方便 scenes.py 與測試建構物體,id 由呼叫端管理)
# =============================================================================
def make_plane(object_id, center, width_x, height_y, rho_specular, rho_diffuse,
               roughness=0.1, name=""):
    """建立正面朝向感測器 (法向 -Z) 的有限矩形平面。"""
    return SceneObject(ObjectType.PLANE, object_id,
                       np.asarray(center, float), np.array([width_x, height_y, 0.0]),
                       rho_specular, rho_diffuse, roughness, name)


def make_box(object_id, center, size_xyz, rho_specular, rho_diffuse,
             roughness=0.1, name=""):
    """建立軸對齊方塊 (AABB),size_xyz 為三軸全尺寸 (m)。"""
    return SceneObject(ObjectType.BOX, object_id,
                       np.asarray(center, float), np.asarray(size_xyz, float),
                       rho_specular, rho_diffuse, roughness, name)


def make_cylinder(object_id, center, radius, height, rho_specular, rho_diffuse,
                  roughness=0.1, name=""):
    """建立直立圓柱 (軸平行 +Y),center 為圓柱中心。"""
    return SceneObject(ObjectType.CYLINDER, object_id,
                       np.asarray(center, float), np.array([radius, height, 0.0]),
                       rho_specular, rho_diffuse, roughness, name)


if __name__ == "__main__":
    # ---- Debug checkpoint: build a minimal scene and print its summary ----
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG

    scene = Scene(
        name="debug_single_hr",
        background=Background(z_m=SYSTEM_CONFIG['background_z_m'], rho_diffuse=0.5),
    )
    scene.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[0.5, 0.5, 0.5],
                       rho_specular=0.6, rho_diffuse=0.35, roughness=0.1, name="HR_cube"))
    scene.add(make_cylinder(2, center=[1.0, 0.0, 8.0], radius=0.2, height=1.8,
                            rho_specular=0.05, rho_diffuse=0.35, roughness=0.4, name="person_pole"))

    print("[scene.py checkpoint]")
    print(scene.summary())
    rho_spec, rho_diff, roughness = scene.reflectivity_lookup()
    print(f"reflectivity LUT (spec): {rho_spec.tolist()}")
    print(f"reflectivity LUT (diff): {rho_diff.tolist()}")
    print(f"roughness LUT          : {roughness.tolist()}")
