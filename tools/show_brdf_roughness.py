# -*- coding: utf-8 -*-
"""
show_brdf_roughness.py - BRDF roughness study (advisor TODO #3): how the Cook-Torrance specular
lobe (and the resulting SPAD return) changes with surface roughness m, annotated with the real
material each m corresponds to (m=0.04 mirror ... m=0.8 chalk).

This is a simulator-validation / "professionalism" figure: it shows the optics model reacts to
material parameters the way physics demands - a low-m mirror gives a tall narrow specular needle
(strong glare) that collapses to a broad diffuse response as the surface roughens.

  Top    : Cook-Torrance specular reflectance vs incidence angle, one curve per m.
  Bottom : (L) specular share of the return at normal incidence vs m (mirror -> diffuse handoff);
           (R) the ACTUAL SPAD central-pixel peak count vs m (forward model on a flat plate),
               i.e. the count difference the histogram actually records.

Run: python -m tools.show_brdf_roughness
"""
import os
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_figures_dir
from simulator.optics import _cook_torrance_reflectance
from simulator.scene import Scene, Background, make_plane
from simulator.histogram import Simulator

# (roughness m, material label) - m is the Beckmann RMS slope; smaller = smoother = more mirror-like
MATERIALS = [
    (0.04, "mirror /\npolished metal"),
    (0.10, "glossy paint"),
    (0.30, "brushed metal\n/ satin"),
    (0.50, "rough concrete"),
    (0.80, "chalk /\nmatte plaster"),
]
_F0 = 0.04          # dielectric Fresnel (non-retro plate, so roughness is the only variable)
_RHO_DIFF = 0.50


def _spad_peak_count(m):
    """Forward-model a flat plate of roughness m at 5m (non-retro); return central-pixel peak count."""
    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    sc = Scene(name=f"m{m}", background=Background(z_m=cfg['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    sc.add(make_plane(1, center=[0.0, 0.0, 5.0], width_x=3.0, height_y=3.0,
                      rho_specular=_F0, rho_diffuse=_RHO_DIFF, roughness=m, name="plate"))
    res = sim.run(sc, with_ground_truth=False)
    y, x = cfg['H'] // 2, cfg['W'] // 2
    return int(res.histogram[y, x].max())


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    theta_deg = np.linspace(0.0, 60.0, 200)
    cos_th = np.cos(np.deg2rad(theta_deg))
    colors = plt.cm.viridis(np.linspace(0.0, 0.85, len(MATERIALS)))

    fig = plt.figure(figsize=(15, 9))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.1, 1.0])
    ax_top = fig.add_subplot(gs[0, :])
    ax_bl = fig.add_subplot(gs[1, 0])
    ax_br = fig.add_subplot(gs[1, 1])

    spec_frac, peak_counts = [], []
    for (m, label), c in zip(MATERIALS, colors):
        diff_t, spec_t = _cook_torrance_reflectance(
            cos_th, np.full_like(cos_th, _F0), np.full_like(cos_th, _RHO_DIFF), np.full_like(cos_th, m))
        ax_top.semilogy(theta_deg, spec_t + 1e-12, color=c, lw=2.3,
                        label=f"m={m}  ({label.replace(chr(10), ' ')})")
        # annotate the material at the curve's peak (theta=0)
        ax_top.annotate(label, xy=(0.3, spec_t[0]), xytext=(3.0, spec_t[0]),
                        fontsize=8, color=c, va="center", fontweight="bold")
        spec_frac.append(spec_t[0] / (spec_t[0] + diff_t[0]))
        peak_counts.append(_spad_peak_count(m))

    ax_top.set(title="Cook-Torrance specular lobe vs incidence angle  (smaller m = sharper mirror needle)",
               xlabel="incidence angle theta (deg)", ylabel="specular reflectance term (log)")
    ax_top.grid(True, which="both", ls="--", alpha=0.4)
    ax_top.legend(fontsize=8, loc="upper right", title="roughness m  (material)")

    ms = [m for m, _ in MATERIALS]
    labels = [lab.replace("\n", " ") for _, lab in MATERIALS]
    x = np.arange(len(ms))

    ax_bl.plot(x, np.array(spec_frac) * 100, "o-", color="#d62728", lw=2.2, ms=8)
    ax_bl.set(title="Specular share of the return at normal incidence\n(mirror -> diffuse handoff)",
              ylabel="specular / (specular+diffuse)  [%]", ylim=(-5, 105))
    ax_bl.set_xticks(x); ax_bl.set_xticklabels([f"{m}\n{l}" for m, l in zip(ms, labels)], fontsize=8)
    ax_bl.axhline(50, color="gray", ls=":", lw=1); ax_bl.grid(True, ls="--", alpha=0.4)
    for xi, v in zip(x, spec_frac):
        ax_bl.annotate(f"{v*100:.0f}%", (xi, v * 100), textcoords="offset points", xytext=(0, 8),
                       ha="center", fontsize=8)

    diffuse_floor = min(peak_counts)              # roughest surface ~ diffuse-only return
    ax_br.plot(x, peak_counts, "s-", color="#1f77b4", lw=2.2, ms=8)
    ax_br.axhline(diffuse_floor, color="gray", ls="--", lw=1.2,
                  label=f"diffuse-only baseline (~{diffuse_floor})")
    ax_br.set(title="ACTUAL SPAD central-pixel peak count vs m\n(flat plate @5m, forward model)",
              ylabel="histogram peak count")
    ax_br.set_xticks(x); ax_br.set_xticklabels([f"{m}\n{l}" for m, l in zip(ms, labels)], fontsize=8)
    ax_br.grid(True, ls="--", alpha=0.4)
    for xi, v in zip(x, peak_counts):
        ax_br.annotate(f"{v}", (xi, v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8)
    # the smooth surfaces add a specular spike ON TOP of the diffuse floor = the glare contribution;
    # m=0.04 dips slightly below m=0.1 because its needle-strong return saturates early bins (pile-up).
    ax_br.annotate("specular spike\nadds glare on top\nof the diffuse floor",
                   xy=(0.5, (peak_counts[1] + diffuse_floor) / 2), fontsize=8, color="#1f77b4",
                   ha="center", style="italic")
    ax_br.annotate("dip = pile-up\n(strongest return\nsaturates early bins)",
                   xy=(0, peak_counts[0]), xytext=(0.05, peak_counts[0] - 1300), fontsize=7.5,
                   color="crimson", arrowprops=dict(arrowstyle="->", color="crimson", lw=1))
    ax_br.legend(fontsize=8, loc="upper right")

    fig.suptitle("BRDF roughness study: a low-m mirror glares (tall specular needle, far stronger return); "
                 "a high-m rough surface scatters diffusely (no glare)", fontsize=13)
    fig.tight_layout()
    out = os.path.join(get_figures_dir(), "optics_brdf_roughness.png")
    fig.savefig(out, dpi=130, bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out}")
    print("  m / material / specular% / SPAD peak:")
    for (m, lab), sf, pc in zip(MATERIALS, spec_frac, peak_counts):
        print(f"    m={m:<5} {lab.replace(chr(10),' '):22s} spec={sf*100:5.1f}%  peak={pc}")


if __name__ == "__main__":
    main()
