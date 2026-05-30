# -*- coding: utf-8 -*-
"""
optics.py — 反射 + 散射模型 (Lambertian 漫反射 + Cook-Torrance 鏡面)

職責 (CLAUDE.md §6.1 step 3,專業度關鍵):
    把 geometry 的「幾何命中」轉成「返回感測器孔徑的期望光子數」。

模型 (折衷方案:簡單漫反射 + 嚴謹微面元鏡面):
    返回反射係數 = diffuse_term + specular_term

    [Diffuse] Lambertian (含能量守恆,鏡面搶走的能量不重複計):
        diffuse_term = (1 - F) * rho_diff * cos θ

    [Specular] Cook-Torrance 微面元 (Beckmann D × Smith G × Fresnel F):
        F = F0 + (1 - F0) * (1 - cos θ)^5            # Schlick 近似,F0 = rho_spec
        D = exp(-tan²θ / m²) / (π · m² · cos⁴θ)       # Beckmann 分布,m=roughness
        G = [ cosθ / (cosθ(1-k) + k) ]²,  k = (m+1)²/8 # Smith-Schlick 幾何遮蔽
        specular_brdf = D · F · G / (4 cos²θ)
        specular_term = specular_brdf * cos θ

    monostatic 同軸假設:入射角 = 觀測角 = θ (= 表面法向與 -ray_dir 夾角)。
    低粗糙度 + 近垂直 (θ→0) 時 Beckmann D 暴增 → 物理上的 glare / pile-up 來源。

    幾何項 (LiDAR 1/R² 衰減 + 水平高斯光束):
        geometric_term = peak_photons * beam_weight(j) * (R_ref / R)² * optics_constant
        (接收孔徑面積、1/π 等常數集總進 optics_constant,於 §6.2 validation 校正)

輸出為「每脈衝、每子光線返回孔徑的期望光子數」(尚未套 PDP/FF/Poisson),
SPAD 物理留給 spad_model.py (模組分離,CLAUDE.md §9.1)。
"""

import numpy as np

from .geometry import RaycastResult
from .scene import Scene

_EPS = 1e-6


def _cook_torrance_reflectance(cos_th, rho_spec, rho_diff, roughness):
    """
    向量化計算「朝感測器返回的有效反射係數」,拆成 (diffuse, specular) 兩分量。
    所有輸入為同形狀 ndarray,cos_th 已 clip 到 [0, 1]。
    回傳: (diffuse_term, specular_term),同形狀。
    """
    # 數值保護:鏡面項分母含 cos⁴θ,掠射角 (cosθ→0) 會爆炸,用 cos_safe 夾住
    cos_safe = np.clip(cos_th, _EPS, 1.0)
    m = np.maximum(roughness, 1e-4)
    m2 = m * m

    # --- Fresnel (Schlick),F0 = rho_spec ---
    F = rho_spec + (1.0 - rho_spec) * (1.0 - cos_safe) ** 5

    # --- Beckmann 分布 D ---
    tan2 = (1.0 - cos_safe ** 2) / (cos_safe ** 2)
    D = np.exp(-tan2 / m2) / (np.pi * m2 * cos_safe ** 4)

    # --- Smith-Schlick 幾何遮蔽 G (monostatic:入射=觀測,故 G = G1²) ---
    k = (m + 1.0) ** 2 / 8.0
    G1 = cos_safe / (cos_safe * (1.0 - k) + k)
    G = G1 * G1

    specular_brdf = (D * F * G) / (4.0 * cos_safe ** 2)

    # diffuse 乘 cosθ (投影),specular 乘 cosθ (rendering equation 的 cosθ_o)
    diffuse_term = (1.0 - F) * rho_diff * cos_th
    specular_term = specular_brdf * cos_th

    # 背面 / 掠射 (cosθ ≈ 0):鏡面歸零避免殘留數值雜訊
    specular_term = np.where(cos_th <= _EPS, 0.0, specular_term)
    return diffuse_term, specular_term


def compute_received_photons(rc: RaycastResult, scene: Scene, config,
                             optics_config, debug: bool = False,
                             return_components: bool = False):
    """
    計算每個 (pixel, 子光線) 返回感測器的期望光子數 (per pulse, pre-SPAD)。

    參數:
        rc            : RaycastResult (來自 geometry.raycast_scene)
        scene         : Scene (提供反射率 / 粗糙度查表)
        config        : SYSTEM_CONFIG
        optics_config : OPTICS_CONFIG
        debug         : True 時印英文中間統計 (checkpoint)
        return_components : True 時額外回傳 (diffuse, specular) 分量 (debug/分析用)
    回傳:
        received : (H, W, R) np.ndarray;miss 的光線為 0
        (若 return_components) 另回傳 diffuse_recv, specular_recv
    """
    # --- 材質查表 (依 material_id 向量化取值) ---
    rho_spec_lut, rho_diff_lut, rough_lut = scene.reflectivity_lookup()
    spec = rho_spec_lut[rc.material_id]      # (H, W, R)
    diff = rho_diff_lut[rc.material_id]
    rough = rough_lut[rc.material_id]

    # --- 角度依存反射 (Lambertian + Cook-Torrance) ---
    cos_th = np.clip(rc.cos_incidence(), 0.0, 1.0)
    diffuse_term, specular_term = _cook_torrance_reflectance(cos_th, spec, diff, rough)

    # --- 幾何項:雷射能量 × 水平高斯光束 × 1/R² 衰減 ---
    R_dist = rc.t_hit
    R_ref = optics_config['reference_distance_m']
    with np.errstate(divide='ignore', invalid='ignore'):
        falloff = (R_ref / R_dist) ** 2
    beam = rc.beam_weight[None, :, None]     # (1, W, 1) 沿水平方向廣播
    geometric_term = config['peak_photons'] * beam * falloff * optics_config['optics_constant']

    diffuse_recv = diffuse_term * geometric_term
    specular_recv = specular_term * geometric_term
    received = diffuse_recv + specular_recv

    # miss 歸零 + 清理 inf/nan
    valid = rc.valid
    received = np.where(valid, received, 0.0)
    received = np.nan_to_num(received, nan=0.0, posinf=0.0, neginf=0.0)
    diffuse_recv = np.nan_to_num(np.where(valid, diffuse_recv, 0.0), nan=0.0, posinf=0.0, neginf=0.0)
    specular_recv = np.nan_to_num(np.where(valid, specular_recv, 0.0), nan=0.0, posinf=0.0, neginf=0.0)

    if debug:
        _print_optics_debug(received, diffuse_recv, specular_recv, cos_th, rc, scene)

    if return_components:
        return received, diffuse_recv, specular_recv
    return received


def _print_optics_debug(received, diffuse_recv, specular_recv, cos_th, rc: RaycastResult, scene: Scene):
    """印 per-material 與 角度依存 的返回光子統計 (英文 checkpoint)。"""
    print("[optics.py checkpoint] compute_received_photons (Lambertian + Cook-Torrance)")
    print(f"  received photons (per pulse, per sub-ray): "
          f"min={received.min():.2f} max={received.max():.2f} mean={received.mean():.2f}")

    name_lut = {scene.background.object_id: f"background(z={scene.background.z_m:.1f}m)"}
    for o in scene.objects:
        name_lut[o.object_id] = f"{o.name}(rho={o.rho_total:.2f},m={o.roughness:.2f})"

    print("  per-material mean received / diffuse / specular:")
    for mid in np.unique(rc.material_id):
        mask = rc.material_id == mid
        label = name_lut.get(int(mid), f"id={mid}")
        print(f"    id={mid:2d} {label:32s} tot={received[mask].mean():9.2f} "
              f"diff={diffuse_recv[mask].mean():9.2f} spec={specular_recv[mask].mean():9.2f}")

    # 角度依存:近垂直 (glare) vs 傾斜 (靠漫反射)
    perp = (cos_th > 0.99) & rc.valid
    tilt = (cos_th < 0.90) & (cos_th > 0.0) & rc.valid
    if perp.any():
        print(f"  perpendicular (cos_th>0.99): diff={diffuse_recv[perp].mean():.2f} "
              f"spec={specular_recv[perp].mean():.2f}  <-- glare source")
    if tilt.any():
        print(f"  tilted (cos_th<0.90)       : diff={diffuse_recv[tilt].mean():.2f} "
              f"spec={specular_recv[tilt].mean():.2f}  <-- specular drops fast")


def _plot_angle_sweep(optics_config, out_path):
    """
    驗證圖:固定材質,掃描入射角 θ ∈ [0°, 89°],畫不同 roughness m 的鏡面/漫反射反射係數。
    用來確認 Beckmann 行為:m 越小,鏡面波瓣越窄越高 (近垂直才強)。
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    theta_deg = np.linspace(0.0, 89.0, 200)
    cos_th = np.cos(np.deg2rad(theta_deg))
    rho_spec, rho_diff = 0.6, 0.35
    roughness_list = [0.05, 0.1, 0.2, 0.4]

    fig, (ax_s, ax_d) = plt.subplots(1, 2, figsize=(13, 5))
    for m in roughness_list:
        diff_t, spec_t = _cook_torrance_reflectance(
            cos_th, np.full_like(cos_th, rho_spec),
            np.full_like(cos_th, rho_diff), np.full_like(cos_th, m))
        ax_s.semilogy(theta_deg, spec_t + 1e-12, label=f"m={m}")
        ax_d.plot(theta_deg, diff_t, label=f"m={m}")
    ax_s.set(title="specular reflectance vs incidence angle (Beckmann)",
             xlabel="incidence angle (deg)", ylabel="specular term (log)")
    ax_s.grid(True, which="both", ls="--", alpha=0.5); ax_s.legend()
    ax_d.set(title="diffuse reflectance vs incidence angle (Lambertian, energy-conserving)",
             xlabel="incidence angle (deg)", ylabel="diffuse term")
    ax_d.grid(True, ls="--", alpha=0.5); ax_d.legend()
    plt.tight_layout()
    plt.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    # ---- Debug checkpoint: Cook-Torrance reflected light for a test scene ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
    from simulator.scene import Scene, Background, make_box, make_cylinder
    from simulator.geometry import raycast_scene

    scene = Scene(name="debug_optics",
                  background=Background(z_m=SYSTEM_CONFIG['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    scene.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[0.5, 0.5, 0.5],
                       rho_specular=0.6, rho_diffuse=0.35, roughness=0.08, name="HR_cube"))
    scene.add(make_cylinder(2, center=[1.5, 0.0, 8.0], radius=0.2, height=1.8,
                            rho_specular=0.05, rho_diffuse=0.35, roughness=0.4, name="person_pole"))

    rc = raycast_scene(scene, SYSTEM_CONFIG)
    received, diffuse_recv, specular_recv = compute_received_photons(
        rc, scene, SYSTEM_CONFIG, OPTICS_CONFIG, debug=True, return_components=True)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("optics")
        fig, axes = plt.subplots(1, 3, figsize=(16, 5))
        for ax, data, title in zip(
                axes,
                [diffuse_recv.sum(-1), specular_recv.sum(-1), received.sum(-1)],
                ["diffuse (Lambertian)", "specular (Cook-Torrance)", "total received"]):
            im = ax.imshow(np.log1p(data), cmap="inferno")
            ax.set_title(f"optics: {title} (log scale)")
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_optics_intensity.png")
        plt.tight_layout()
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved intensity maps -> {out}")

        # 角度掃描驗證 (Beckmann lobe vs roughness)
        out2 = os.path.join(debug_dir, "debug_optics_angle_sweep.png")
        _plot_angle_sweep(OPTICS_CONFIG, out2)
        print(f"  saved angle sweep   -> {out2}")
    except Exception as e:
        print(f"  [warn] figures not saved: {e}")
