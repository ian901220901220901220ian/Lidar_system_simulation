# -*- coding: utf-8 -*-
"""
scenes.py — 6 個預定義測試場景 (CLAUDE.md §7)

組織方式:
  - 靜態場景 builder:s1 / s2 / s3,吃 config 回傳 Scene
  - 參數掃描 generator:s4(ambient,config 掃描)/ s5(橫向解析度)/ s6(縱向解析度)
  - 統一迭代器 iter_benchmark_scenes(config):展開所有 case,
    yield (case_name, scene, config_override),供 evaluation/runner.py 批次跑

座標系見 scene.py:感測器原點,+Z 光軸,+X 右,+Y 上。FOV 30°×30°。
參考可見半寬 ≈ R·tan(15°) ≈ 0.268·R (m),物體大小/位置據此設計使其落在 FOV 內。

材質慣例 (rho = spec + diff,is_hr 門檻 0.7):
  HR_SIGN  rho=0.95 低粗糙度 → 強鏡面眩光
  HR_CONE  rho=0.90
  MEDIUM   rho=0.40 (人體柱等漫反射物)
"""

from .scene import Scene, Background, ObjectType, make_box, make_cylinder, make_plane

# --- 材質 preset (展開成 make_* 的 kwargs) ---
HR_SIGN = dict(rho_specular=0.60, rho_diffuse=0.35, roughness=0.08)   # rho 0.95
HR_CONE = dict(rho_specular=0.55, rho_diffuse=0.35, roughness=0.10)   # rho 0.90
MEDIUM = dict(rho_specular=0.05, rho_diffuse=0.35, roughness=0.40)    # rho 0.40
WALL = dict(rho_specular=0.0, rho_diffuse=0.50, roughness=0.50)       # rho 0.50

# --- 掃描範圍 (CLAUDE.md §7) ---
S4_AMBIENT_KCPS = [100.0, 300.0, 1000.0, 3000.0, 10000.0, 30000.0, 100000.0]
S5_RANGES_M = [3.0, 5.0, 7.5, 10.0, 15.0]
S5_GAPS_CM = [50, 30, 20, 15, 10, 8, 6, 4, 2, 1]
S6_DELTA_R_M = [5.0, 3.0, 2.0, 1.5, 1.0, 0.5, 0.3, 0.1]
S6_FOREGROUND_M = 5.0


# 主要訓練/偵測物體用「目標像素寬度」反推物理尺寸 (U-net 訓練需物體佔 ~20-40px),
# 與 FOV/距離無關地保證像素覆蓋率。解析度測試的細特徵 (S5 stripe) 維持物理尺寸。
import numpy as np


def _size_for_px(config, px_width, distance_m):
    """回傳在 distance_m 處投影成約 px_width 像素寬所需的物理橫向尺寸 (m)。"""
    fx = (config['W'] / 2.0) / np.tan(np.deg2rad(config['fov_x_deg'] / 2.0))
    return px_width * distance_m / fx


def _fov_half_width_m(config, distance_m):
    """指定距離的 FOV 半寬 (m),供放置物體確認在畫面內。"""
    return distance_m * np.tan(np.deg2rad(config['fov_x_deg'] / 2.0))


def _background(config):
    """依 config 建立預設背景牆。"""
    return Background(z_m=config['background_z_m'],
                      rho_specular=WALL['rho_specular'],
                      rho_diffuse=WALL['rho_diffuse'],
                      roughness=WALL['roughness'])


# =============================================================================
# 靜態場景
# =============================================================================
def s1_flat_background(config) -> Scene:
    """S1:只有背景牆,無 HR 物體 (健全性檢查,預期所有演算法 RMSE < 1cm)。"""
    return Scene(name="s1_flat_background", background=_background(config))


def s2_single_hr(config) -> Scene:
    """S2:背景牆 + 5m 處 50×50cm HR 方塊 (基準 glare 場景)。"""
    sc = Scene(name="s2_single_hr", background=_background(config))
    w = _size_for_px(config, 30, 5.0)    # 5m 處約 30px 寬
    sc.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[w, w, 0.5],
                    name="HR_cube", **HR_SIGN))
    return sc


def s3_multi_object(config) -> Scene:
    """
    S3:背景牆 + 三物體 (多目標、不同距離、不同反射率)。
      id1: 5m  HR 交通標誌 (平板,ρ=0.95)
      id2: 8m  中等反射人體柱 (圓柱,ρ=0.40)
      id3: 12m HR 反光錐 (圓柱近似,ρ=0.90)
    三者放不同 x 避免互相遮擋,皆落在各自距離的 FOV 內。
    """
    sc = Scene(name="s3_multi_object", background=_background(config))
    # HR 標誌 5m,~30px;放左側 (在 5m FOV 半寬內)
    w1 = _size_for_px(config, 30, 5.0)
    sc.add(make_plane(1, center=[-0.4 * _fov_half_width_m(config, 5.0), 0.0, 5.0],
                      width_x=w1, height_y=w1, name="HR_sign", **HR_SIGN))
    # 人體柱 8m,~28px 寬、高為寬的 2 倍 (細長);置中
    w2 = _size_for_px(config, 28, 8.0)
    sc.add(make_cylinder(2, center=[0.0, 0.0, 8.0], radius=w2 / 2, height=w2 * 2,
                         name="person_pole", **MEDIUM))
    # 反光錐 12m,~26px;放右側
    w3 = _size_for_px(config, 26, 12.0)
    sc.add(make_cylinder(3, center=[0.45 * _fov_half_width_m(config, 12.0), 0.0, 12.0],
                         radius=w3 / 2, height=w3, name="HR_cone", **HR_CONE))
    return sc


# =============================================================================
# 參數掃描場景
# =============================================================================
def s5_lateral_resolution(config, range_m, gap_cm) -> Scene:
    """
    S5:同距離 range_m 上兩條垂直 HR stripe (5cm 寬, ρ=0.95),邊到邊間距 gap_cm。
    中間縫隙露出背景牆 → 判定演算法能否在縫隙報出背景距離 (可解析)。
    需 range_m < background_z 才有意義。
    """
    sc = Scene(name=f"s5_R{range_m}_d{gap_cm}cm", background=_background(config))
    stripe_w = 0.05                                  # 5cm 物理寬 (細解析度特徵,不依 px 縮放)
    half = gap_cm / 100.0 / 2.0 + stripe_w / 2.0     # stripe 中心到光軸
    for i, x in enumerate([-half, +half]):
        sc.add(make_box(i + 1, center=[x, 0.0, range_m],
                        size_xyz=[stripe_w, 1.0, 0.05],   # 高 1m (垂直填滿近距畫面)
                        name=f"stripe{i+1}", **HR_SIGN))
    return sc


def s6_range_resolution(config, delta_r_m, foreground_m=S6_FOREGROUND_M) -> Scene:
    """
    S6:同水平位置前後兩個 HR 方塊,深度差 delta_r_m。
    前景方塊較小 (半遮擋),其邊緣 pixel 同時看到前景+背景 → 深度雙回波,
    判定 OURS 能否在 peak_1 + peak_2 同時抓到兩物體。
    """
    sc = Scene(name=f"s6_dR{delta_r_m}", background=_background(config))
    back_z = foreground_m + delta_r_m
    # 前景小方塊 ~24px (部分遮擋);深度差 ΔR 不縮放
    wf = _size_for_px(config, 24, foreground_m)
    sc.add(make_box(1, center=[0.0, 0.0, foreground_m], size_xyz=[wf, wf, 0.1],
                    name="front_box", **HR_SIGN))
    # 後景大方塊 ~36px (投影較寬,邊緣露出 → 形成深度混合像素)
    wb = _size_for_px(config, 36, back_z)
    sc.add(make_box(2, center=[0.0, 0.0, back_z], size_xyz=[wb, wb, 0.1],
                    name="back_box", **HR_SIGN))
    return sc


# =============================================================================
# 統一迭代器:展開所有 benchmark case
# =============================================================================
STATIC_SCENE_BUILDERS = {
    "s1_flat_background": s1_flat_background,
    "s2_single_hr": s2_single_hr,
    "s3_multi_object": s3_multi_object,
}


def iter_benchmark_scenes(config):
    """
    展開所有測試 case,yield (case_name, Scene, config_override)。
    config_override 為 dict,需套用到 config 後再跑 (目前僅 S4 用,覆寫 ambient_kcps)。
    """
    for name, builder in STATIC_SCENE_BUILDERS.items():
        yield name, builder(config), {}

    # S4:ambient 掃描 (沿用 S2 幾何,只改環境光)
    s2 = s2_single_hr(config)
    for amb in S4_AMBIENT_KCPS:
        yield f"s4_ambient_{int(amb)}kcps", s2, {"ambient_kcps": amb}

    # S5:橫向解析度掃描
    for R in S5_RANGES_M:
        for d in S5_GAPS_CM:
            yield f"s5_R{R}_d{d}cm", s5_lateral_resolution(config, R, d), {}

    # S6:縱向解析度掃描
    for dR in S6_DELTA_R_M:
        yield f"s6_dR{dR}", s6_range_resolution(config, dR), {}


def draw_topdown_schematic(ax, scene: Scene, config):
    """
    在 ax 上畫場景的俯視示意圖 (X-Z 平面,bird's-eye)。
    感測器在原點看 +Z;畫出 FOV cone、背景牆、各物體 (HR 紅 / 非 HR 藍)。
    供與教授討論的場景說明圖用。
    """
    import numpy as np
    from matplotlib.patches import Rectangle, Circle

    half = np.deg2rad(config['fov_x_deg'] / 2.0)
    bz = scene.background.z_m
    zmax = bz + 1.0

    # FOV cone (虛線) + 感測器
    ax.plot([0, zmax * np.tan(half)], [0, zmax], 'k--', lw=0.8, alpha=0.5)
    ax.plot([0, -zmax * np.tan(half)], [0, zmax], 'k--', lw=0.8, alpha=0.5)
    ax.plot(0, 0, 'k^', markersize=11)
    ax.annotate("LiDAR", (0, 0), textcoords="offset points", xytext=(6, -10), fontsize=8)

    # 背景牆
    wh = bz * np.tan(half)
    ax.plot([-wh, wh], [bz, bz], color='gray', lw=4, alpha=0.7)
    ax.annotate(f"wall {bz:.0f}m", (wh, bz), textcoords="offset points", xytext=(-30, 4), fontsize=7, color='gray')

    for o in scene.objects:
        x, _y, z = o.position
        color = 'crimson' if o.is_hr else 'tab:blue'
        if o.obj_type == ObjectType.BOX:
            w, d = o.size[0], o.size[2]
            ax.add_patch(Rectangle((x - w / 2, z - d / 2), w, max(d, 0.08), color=color, alpha=0.85))
        elif o.obj_type == ObjectType.CYLINDER:
            ax.add_patch(Circle((x, z), o.size[0], color=color, alpha=0.85))
        elif o.obj_type == ObjectType.PLANE:
            w = o.size[0]
            ax.plot([x - w / 2, x + w / 2], [z, z], color=color, lw=5, solid_capstyle='butt')
        ax.annotate(f"{o.name}\n{z:.1f}m rho={o.rho_total:.2f}", (x, z),
                    textcoords="offset points", xytext=(4, 6), fontsize=6.5)

    ax.set_xlim(-wh * 1.05, wh * 1.05)
    ax.set_ylim(0, zmax)
    ax.set_xlabel("X lateral (m)")
    ax.set_ylabel("Z range (m)")
    ax.set_title(scene.name, fontsize=9)
    ax.grid(True, ls=':', alpha=0.4)


if __name__ == "__main__":
    # ---- Debug checkpoint: 渲染代表性場景的 GT 深度圖 montage ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, get_debug_dir
    from simulator.geometry import raycast_scene

    cases = [
        ("S1 flat", s1_flat_background(SYSTEM_CONFIG)),
        ("S2 single HR", s2_single_hr(SYSTEM_CONFIG)),
        ("S3 multi-object", s3_multi_object(SYSTEM_CONFIG)),
        ("S5 R=5 d=10cm", s5_lateral_resolution(SYSTEM_CONFIG, 5.0, 10)),
        ("S5 R=5 d=2cm", s5_lateral_resolution(SYSTEM_CONFIG, 5.0, 2)),
        ("S6 dR=1.0m", s6_range_resolution(SYSTEM_CONFIG, 1.0)),
    ]

    print("[scenes.py checkpoint]")
    total = sum(1 for _ in iter_benchmark_scenes(SYSTEM_CONFIG))
    print(f"  total benchmark cases (iter_benchmark_scenes): {total}")
    for label, sc in cases:
        print(f"  - {label}: {len(sc.objects)} object(s)")

    try:
        import numpy as np
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("scenes")
        fig, axes = plt.subplots(2, 3, figsize=(16, 9))
        for ax, (label, sc) in zip(axes.ravel(), cases):
            rc = raycast_scene(sc, SYSTEM_CONFIG)
            depth = rc.nearest_depth_map()
            depth = np.where(np.isfinite(depth), depth, np.nan)
            im = ax.imshow(depth, cmap="viridis")
            ax.set_title(label)
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_scenes_gt_depth.png")
        plt.tight_layout()
        plt.savefig(out, dpi=110, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved scene montage -> {out}")

        # 俯視示意圖 (X-Z 平面) — 給教授討論的場景說明圖
        from config import get_figures_dir
        schem_cases = [
            s2_single_hr(SYSTEM_CONFIG),
            s3_multi_object(SYSTEM_CONFIG),
            s5_lateral_resolution(SYSTEM_CONFIG, 5.0, 10),
            s6_range_resolution(SYSTEM_CONFIG, 1.0),
        ]
        fig2, axes2 = plt.subplots(2, 2, figsize=(13, 11))
        for ax, sc in zip(axes2.ravel(), schem_cases):
            draw_topdown_schematic(ax, sc, SYSTEM_CONFIG)
        fig2.suptitle("Scene top-down schematic (X-Z plane)  |  red = HR (rho>0.7), blue = non-HR",
                      fontsize=11)
        out2 = os.path.join(get_figures_dir(), "scenes_topdown_schematic.png")
        plt.tight_layout()
        plt.savefig(out2, dpi=120, bbox_inches="tight")
        plt.close(fig2)
        print(f"  saved topdown schematic -> {out2}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
