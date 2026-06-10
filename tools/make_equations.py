# -*- coding: utf-8 -*-
"""Render report equations to transparent PNGs (matplotlib mathtext).

The advisor wants formulas (not code) on the slides.  Each equation is saved as
a crisp transparent PNG so it can be dropped into the deck at any size.

    python -m tools.make_equations
Out: results/report/eq/*.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results", "report", "eq")
os.makedirs(OUT, exist_ok=True)

# name -> LaTeX (mathtext subset: no \underbrace/\dfrac; use \frac, \left(\right))
EQS = {
    # optics: diffuse Lambertian + specular Cook-Torrance, 1/R^2 geometry
    "optics":
        r"$P_{rx}=\left(\rho_d\,\cos\theta+\rho_s\,"
        r"\frac{D\,G\,F}{4\,(n\cdot l)(n\cdot v)}\right)\,\frac{P_{tx}}{R^{2}}$",
    # SPAD inhomogeneous-Poisson trigger probability with pile-up term
    "spad":
        r"$P(\mathrm{trig\ at\ }k)=\lambda_k\,"
        r"\exp\!\left(-\sum_{j<k}\lambda_j\,\Delta t\right),\quad"
        r"\lambda_k=I_k\,\eta_{PDP}\,\mathrm{FF}\,\Delta t$",
    # centre-of-mass echo + bin-to-metre
    "com":
        r"$\hat{b}=\frac{\sum_b b\,h[b]}{\sum_b h[b]},\qquad"
        r"d=\hat{b}\cdot\frac{\Delta t\,c}{2}$",
    # distance-adaptive saturation via bit-shift (no division)
    "isat":
        r"$I_{sat}(R)=N_{pulses}\ \gg\ s(R)\qquad(s=2,4,6\ \mathrm{by\ zone})$",
    # glare decision -> recover 2nd peak
    "glare":
        r"$\mathrm{glare}=(c_1>I_{sat})\,\wedge\,(c_2>\tau)\,\wedge\,c_C"
        r"\ \Rightarrow\ d=\mathrm{peak}_2$",
    # why-twin: naive degradation is invertible
    "naive":
        r"$m=d_{gt}+\mathcal{N}(0,\sigma)\ \Rightarrow\ "
        r"\mathrm{DL\ inverts\ trivially}\ (\approx100\%)$",
    # why-twin: real forward model is non-invertible / structured
    "real":
        r"$h=\mathcal{F}_{SPAD}\!\left(\mathcal{B}_{optics}(\mathrm{scene})\right)"
        r"\ \Rightarrow\ \mathrm{non\!-\!invertible,\ structured}$",
}


def render(name, latex, fontsize=26):
    fig = plt.figure(figsize=(0.1, 0.1))
    fig.text(0, 0, latex, fontsize=fontsize, color="#1F3864")
    p = os.path.join(OUT, f"eq_{name}.png")
    fig.savefig(p, dpi=200, bbox_inches="tight", pad_inches=0.06,
                transparent=True)
    plt.close(fig)
    print("  wrote", os.path.relpath(p, ROOT))


def main():
    for name, latex in EQS.items():
        render(name, latex)


if __name__ == "__main__":
    main()
