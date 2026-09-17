# -*- coding: utf-8 -*-
"""
main.py - Forward-model entry point: scene in, SPAD histogram out.

This is the standalone front door to the *simulator* half of this project. It runs the
physical forward model only - no glare-detection algorithms, no benchmark:

    Scene --geometry--> rays --optics--> received photons --SPAD--> histogram[H, W, T]

and writes the result to a .npz you can load anywhere.

-------------------------------------------------------------------------------
QUICK START
-------------------------------------------------------------------------------
    python main.py --list-scenes                     # what can I simulate?
    python main.py --scene s2_single_hr --preview    # run it, save .npz + a PNG
    python main.py --scene s3_multi_object --ambient-kcps 20000 --out out/bright.npz

    # your own scene, no Python needed:
    python main.py --dump-scene-template my_scene.json
    #   ...edit my_scene.json...
    python main.py --scene custom --scene-file my_scene.json --preview

-------------------------------------------------------------------------------
OUTPUT (.npz)
-------------------------------------------------------------------------------
    import numpy as np
    d = np.load("out/s2_single_hr.npz", allow_pickle=False)

    d["histogram"]           # (H, W, T) int32  <- the photon-count histogram
    d["expected"]            # (H, W, T) float  noiseless expectation (--save-clean)
    d["gt_true_distance"]    # (H, W) float     ground-truth range in meters
    d["gt_object_id"]        # (H, W) int       0 = background wall, 1.. = objects
    d["gt_is_glare_affected"]# (H, W) bool      pixels contaminated by HR blooming
    d["bin_edges_m"]         # (T,) float       distance of each time bin, meters
    ...                      # every other GroundTruth field as gt_<field>

    str(d["config_json"])    # the full SYSTEM_CONFIG this run used
    str(d["scene_json"])     # the scene geometry + materials

Bin index -> meters:  d_m = bin_idx * bin_width_ns * 1e-9 * c / 2

-------------------------------------------------------------------------------
PYTHON API
-------------------------------------------------------------------------------
If you would rather drive it from your own code than from the shell:

    from main import simulate
    from simulator.scenes import s2_single_hr
    from config import SYSTEM_CONFIG

    result = simulate(s2_single_hr(SYSTEM_CONFIG))
    hist = result.histogram            # (H, W, T)
    gt   = result.ground_truth         # GroundTruth dataclass

    # or build a scene by hand:
    from simulator.scene import Scene, Background, make_box
    sc = Scene("demo", Background(z_m=15.0, rho_diffuse=0.5))
    sc.add(make_box(1, center=[0, 0, 5], size_xyz=[0.5, 0.5, 0.5],
                    rho_specular=0.04, rho_diffuse=0.35, roughness=0.30, rho_retro=8.0))
    result = simulate(sc, overrides={"ambient_kcps": 10000.0})
"""

import argparse
import dataclasses
import json
import os
import sys

import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, PHYSICAL_CONSTANTS, bin_to_meter
from simulator import scenes as scene_lib
from simulator.histogram import Simulator, SimulationResult
from simulator.scene import (Scene, Background, ObjectType,
                             make_plane, make_box, make_cylinder, make_disk)


# =============================================================================
# Scene catalogue
# =============================================================================
# Material presets live in simulator/scenes.py; re-exported here so a scene JSON can
# say "material": "HR_SIGN" instead of spelling out four reflectance numbers.
MATERIALS = {
    "HR_SIGN": scene_lib.HR_SIGN,     # retroreflective traffic sign  (the main glare source)
    "HR_CONE": scene_lib.HR_CONE,     # retroreflective cone / bollard
    "RETRO":   scene_lib.RETRO,       # highest-grade retro sheeting  (brightest)
    "MEDIUM":  scene_lib.MEDIUM,      # rho 0.40 diffuse object
    "PERSON":  scene_lib.PERSON,      # rho 0.35 clothing
    "POLE":    scene_lib.POLE,        # rho 0.30 metal post
    "WALL":    scene_lib.WALL,        # rho 0.50 pure diffuse wall
}

SCENE_HELP = [
    ("s1_flat_background", "background wall only - sanity check, no glare"),
    ("s2_single_hr",       "wall + one HR box at 5 m - the baseline glare scene"),
    ("s3_multi_object",    "wall + HR sign 5 m / person 8 m / HR bollard 12 m"),
    ("s5_lateral",         "two HR stripes side by side (--s5-range/--s5-gap/--s5-roll)"),
    ("s6_range",           "two HR boxes one behind the other (--s6-delta-r)"),
    ("random",             "randomized road-side scene (--seed changes the draw)"),
    ("custom",             "your own scene from JSON (--scene-file)"),
]


def build_scene(args, config) -> Scene:
    """Turn the --scene argument (plus its per-scene options) into a Scene."""
    name = args.scene
    if name == "s1_flat_background":
        return scene_lib.s1_flat_background(config)
    if name == "s2_single_hr":
        return scene_lib.s2_single_hr(config)
    if name == "s3_multi_object":
        return scene_lib.s3_multi_object(config)
    if name == "s5_lateral":
        return scene_lib.s5_lateral_resolution(config, args.s5_range, args.s5_gap,
                                               roll_deg=args.s5_roll)
    if name == "s6_range":
        return scene_lib.s6_range_resolution(config, args.s6_delta_r)
    if name == "random":
        rng = np.random.RandomState(args.seed if args.seed is not None
                                    else config["random_seed"])
        return scene_lib.random_scene(rng, config, name="random")
    if name == "custom":
        if not args.scene_file:
            raise SystemExit("--scene custom requires --scene-file <file.json> "
                             "(get a starting point with --dump-scene-template)")
        return scene_from_json(args.scene_file, config)
    raise SystemExit(f"unknown scene '{name}' (see --list-scenes)")


# =============================================================================
# Custom scenes from JSON
# =============================================================================
SCENE_TEMPLATE = {
    "name": "my_scene",
    "background": {
        "z_m": 15.0,
        "material": "WALL",
    },
    "objects": [
        {
            "type": "box",
            "name": "HR_target",
            "center": [0.0, 0.0, 5.0],
            "size": [0.5, 0.5, 0.5],
            "material": "HR_SIGN",
        },
        {
            "type": "cylinder",
            "name": "person",
            "center": [1.2, 0.0, 8.0],
            "radius": 0.25,
            "height": 1.7,
            "material": "PERSON",
        },
        {
            "type": "plane",
            "name": "custom_material_demo",
            "center": [-1.5, 0.0, 7.0],
            "width_x": 0.6,
            "height_y": 0.6,
            "rho_specular": 0.05,
            "rho_diffuse": 0.45,
            "roughness": 0.40,
            "rho_retro": 0.0,
            "roll_deg": 0.0,
        },
    ],
}

SCENE_TEMPLATE_NOTES = """\
Scene JSON reference
====================
Coordinates: sensor at the origin, +Z into the scene (distance), +X right, +Y up,
units meters. Keep objects inside the field of view (config fov_x_deg/fov_y_deg,
30 deg by default -> half-width at range R is about R * tan(15 deg) = 0.27 * R).

background : {"z_m": <distance of the back wall>, "material": <preset>}
             Give "z_m": null for an open scene with no wall behind the objects.

objects    : a list; each needs "type" plus that type's size fields --
   "plane"    center, width_x, height_y            flat rectangle facing the sensor
   "disk"     center, width_x, height_y            flat ellipse facing the sensor
   "box"      center, size (3 full side lengths)   axis-aligned box
   "cylinder" center, radius, height               upright cylinder

Materials: either "material": "<preset>" or spell out the four reflectance numbers.
   preset     rho_spec  rho_diff  roughness  rho_retro   what it is
   HR_SIGN      0.04      0.35      0.30       8.0       retroreflective sign  <- glare source
   HR_CONE      0.04      0.35      0.30       4.5       retroreflective cone
   RETRO        0.04      0.25      0.30      22.0       brightest sheeting grade
   MEDIUM       0.05      0.35      0.40       0.0       ordinary object, rho 0.40
   PERSON       0.05      0.30      0.50       0.0       clothing, rho 0.35
   POLE         0.10      0.20      0.30       0.0       metal post, rho 0.30
   WALL         0.00      0.50      0.50       0.0       diffuse wall, rho 0.50

rho_retro is a retroreflective GAIN, not an albedo in [0, 1]: it is what makes a
target bright enough to bloom. Set it to 0 for ordinary surfaces.
"roll_deg" (plane/disk only) rotates the object in the image plane.
"""


def _material_fields(spec):
    """Resolve an object's reflectance: a named preset, overridden by any explicit field."""
    preset = spec.get("material")
    if preset is not None:
        if preset not in MATERIALS:
            raise SystemExit(f"unknown material '{preset}'; pick one of {sorted(MATERIALS)}")
        fields = dict(MATERIALS[preset])
    else:
        fields = dict(rho_specular=0.05, rho_diffuse=0.35, roughness=0.40, rho_retro=0.0)
    for key in ("rho_specular", "rho_diffuse", "roughness", "rho_retro"):
        if key in spec:
            fields[key] = float(spec[key])
    fields.setdefault("rho_retro", 0.0)
    return fields


def scene_from_json(path, config) -> Scene:
    """Build a Scene from a JSON file (schema: --dump-scene-template)."""
    with open(path, "r", encoding="utf-8") as f:
        spec = json.load(f)

    bg_spec = spec.get("background", {})
    bg_z = bg_spec.get("z_m", config["background_z_m"])
    if bg_z is None:
        # No wall: park it beyond max range so nothing in frame ever hits it.
        bg_z = config["T"] * 10.0
    bg_fields = _material_fields(bg_spec if bg_spec.get("material") else
                                 {**bg_spec, "material": "WALL"})
    bg_fields.pop("rho_retro", None)        # a wall is never retroreflective
    scene = Scene(name=spec.get("name", os.path.splitext(os.path.basename(path))[0]),
                  background=Background(z_m=float(bg_z), **bg_fields))

    for i, obj in enumerate(spec.get("objects", []), start=1):
        otype = str(obj.get("type", "")).lower()
        center = obj["center"]
        name = obj.get("name", f"obj{i}")
        mat = _material_fields(obj)
        if otype == "plane":
            scene.add(make_plane(i, center, float(obj["width_x"]), float(obj["height_y"]),
                                 name=name, roll_deg=float(obj.get("roll_deg", 0.0)), **mat))
        elif otype == "disk":
            scene.add(make_disk(i, center, float(obj["width_x"]), float(obj["height_y"]),
                                name=name, roll_deg=float(obj.get("roll_deg", 0.0)), **mat))
        elif otype == "box":
            scene.add(make_box(i, center, obj["size"], name=name, **mat))
        elif otype == "cylinder":
            scene.add(make_cylinder(i, center, float(obj["radius"]), float(obj["height"]),
                                    name=name, **mat))
        else:
            raise SystemExit(f"object {i}: unknown type '{otype}' "
                             "(plane / disk / box / cylinder)")
    return scene


def scene_to_dict(scene: Scene) -> dict:
    """Serialize a Scene for the .npz metadata (so a result is self-describing)."""
    return {
        "name": scene.name,
        "background": {
            "z_m": scene.background.z_m,
            "rho_specular": scene.background.rho_specular,
            "rho_diffuse": scene.background.rho_diffuse,
            "roughness": scene.background.roughness,
        },
        "objects": [{
            "object_id": o.object_id,
            "name": o.name,
            "type": o.obj_type.value,
            "center": o.position.tolist(),
            "size": o.size.tolist(),
            "rho_specular": o.rho_specular,
            "rho_diffuse": o.rho_diffuse,
            "roughness": o.roughness,
            "rho_retro": o.rho_retro,
            "roll_deg": o.roll_deg,
            "is_hr": bool(o.is_hr),
        } for o in scene.objects],
    }


# =============================================================================
# Running the forward model
# =============================================================================
def simulate(scene: Scene, overrides=None, seed=None, with_ground_truth=True,
             return_clean=False, debug=False, config=SYSTEM_CONFIG,
             optics_config=OPTICS_CONFIG) -> SimulationResult:
    """
    Run the forward model on one scene. This is the Python API; main() is the CLI over it.

    Args:
        scene             : Scene (see simulator/scenes.py or scene_from_json)
        overrides         : dict patched onto SYSTEM_CONFIG for this run, e.g.
                            {"ambient_kcps": 20000.0, "laser_pulses": 5000}
        seed              : RNG seed; None -> config['random_seed'] (runs are reproducible)
        with_ground_truth : also compute the GroundTruth dataclass
        return_clean      : also return the noiseless expected histogram
        debug             : print each module's checkpoint stats

    Returns:
        SimulationResult with .histogram (H, W, T), .ground_truth, .expected, .scene
    """
    run_config = {**config, **(overrides or {})}
    rng = np.random.RandomState(seed if seed is not None else run_config["random_seed"])
    sim = Simulator(run_config, optics_config)
    return sim.run(scene, rng=rng, with_ground_truth=with_ground_truth,
                   return_clean=return_clean, debug=debug)


def collect_overrides(args) -> dict:
    """Gather the config overrides from the shortcut flags and from --set key=value."""
    overrides = {}
    if args.ambient_kcps is not None:
        overrides["ambient_kcps"] = float(args.ambient_kcps)
    if args.pulses is not None:
        overrides["laser_pulses"] = int(args.pulses)
    if args.bins is not None:
        overrides["T"] = int(args.bins)
    if args.resolution is not None:
        overrides["H"] = overrides["W"] = int(args.resolution)
    if args.seed is not None:
        overrides["random_seed"] = int(args.seed)

    for item in args.set or []:
        if "=" not in item:
            raise SystemExit(f"--set expects key=value, got '{item}'")
        key, raw = item.split("=", 1)
        key = key.strip()
        if key not in SYSTEM_CONFIG:
            raise SystemExit(f"--set: '{key}' is not a SYSTEM_CONFIG key "
                             f"(see config.py; keys: {', '.join(sorted(SYSTEM_CONFIG))})")
        ref = SYSTEM_CONFIG[key]
        try:
            overrides[key] = type(ref)(raw) if not isinstance(ref, bool) else raw.lower() in ("1", "true", "yes")
        except ValueError:
            raise SystemExit(f"--set {key}: cannot read '{raw}' as {type(ref).__name__}")

    # max_range_m is not free: it is T * bin_width * c / 2. Keep it consistent when the
    # timing is overridden, or config.py's own sanity assertion would be a lie in the
    # metadata we write out. An explicit --set max_range_m still wins.
    if ("T" in overrides or "bin_width_ns" in overrides) and "max_range_m" not in overrides:
        merged = {**SYSTEM_CONFIG, **overrides}
        overrides["max_range_m"] = float(bin_to_meter(merged["T"], merged))
    return overrides


# =============================================================================
# Output
# =============================================================================
def save_npz(path, result: SimulationResult, run_config, save_clean=False):
    """Write histogram + ground truth + the full run metadata to one .npz."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)

    payload = {"histogram": result.histogram.astype(np.int32)}
    if save_clean and result.expected is not None:
        payload["expected"] = result.expected.astype(np.float32)

    if result.ground_truth is not None:
        for field in dataclasses.fields(result.ground_truth):
            value = getattr(result.ground_truth, field.name)
            if isinstance(value, np.ndarray):
                payload[f"gt_{field.name}"] = value

    # Distance axis, so a consumer never has to re-derive the bin -> meter conversion.
    payload["bin_edges_m"] = bin_to_meter(np.arange(run_config["T"]), run_config)
    payload["config_json"] = json.dumps(run_config, ensure_ascii=False, default=str)
    payload["scene_json"] = json.dumps(scene_to_dict(result.scene), ensure_ascii=False)

    np.savez_compressed(path, **payload)
    return path


def save_preview(path, result: SimulationResult, run_config):
    """Save a 4-panel sanity figure: intensity, naive depth, GT depth, brightest waveform."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    hist = result.histogram
    intensity = hist.sum(axis=-1)
    naive_depth = bin_to_meter(hist.argmax(axis=-1), run_config)

    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    im = axes[0, 0].imshow(np.log1p(intensity), cmap="inferno")
    axes[0, 0].set_title("sensor intensity  (log, sum over time bins)")
    fig.colorbar(im, ax=axes[0, 0], fraction=0.046, pad=0.04)

    im = axes[0, 1].imshow(naive_depth, cmap="viridis",
                           vmin=0, vmax=run_config["max_range_m"])
    axes[0, 1].set_title("strongest-echo depth (m)  -  glare shows up here")
    fig.colorbar(im, ax=axes[0, 1], fraction=0.046, pad=0.04)

    if result.ground_truth is not None:
        im = axes[1, 0].imshow(result.ground_truth.true_distance, cmap="viridis",
                               vmin=0, vmax=run_config["max_range_m"])
        axes[1, 0].set_title("ground-truth depth (m)")
        fig.colorbar(im, ax=axes[1, 0], fraction=0.046, pad=0.04)
    else:
        axes[1, 0].set_axis_off()

    # Waveform of the brightest pixel: the histogram itself, which is the actual product.
    iy, ix = np.unravel_index(np.argmax(intensity), intensity.shape)
    axes[1, 1].plot(bin_edges := bin_to_meter(np.arange(run_config["T"]), run_config),
                    hist[iy, ix], color="crimson", lw=1.5)
    axes[1, 1].set_title(f"histogram of the brightest pixel (row {iy}, col {ix})")
    axes[1, 1].set_xlabel("distance (m)")
    axes[1, 1].set_ylabel("photon counts")
    axes[1, 1].grid(alpha=0.3)
    axes[1, 1].set_xlim(bin_edges[0], bin_edges[-1])

    fig.suptitle(f"{result.scene.name}   |   "
                 f"{run_config['H']}x{run_config['W']}x{run_config['T']}   |   "
                 f"ambient {run_config['ambient_kcps']:.0f} kcps, "
                 f"{run_config['laser_pulses']} pulses")
    fig.tight_layout()
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def print_summary(result: SimulationResult, run_config, npz_path, preview_path):
    """One screen of numbers that tells you the run was physically sane."""
    hist = result.histogram
    gt = result.ground_truth
    peak = hist.max(axis=-1)
    c = PHYSICAL_CONSTANTS["c"]

    print()
    print("=" * 68)
    print(f"  scene         : {result.scene.name}  "
          f"({len(result.scene.objects)} object(s), wall at "
          f"{result.scene.background.z_m:.1f} m)")
    print(f"  histogram     : {hist.shape}  dtype={hist.dtype}")
    print(f"  bin width     : {run_config['bin_width_ns']} ns  "
          f"= {run_config['bin_width_ns'] * 1e-9 * c / 2 * 100:.1f} cm per bin")
    print(f"  max range     : {run_config['max_range_m']:.1f} m")
    print(f"  laser pulses  : {run_config['laser_pulses']}   "
          f"ambient: {run_config['ambient_kcps']:.0f} kcps")
    print("-" * 68)
    print(f"  peak counts   : max={peak.max()}  mean={peak.mean():.1f}  "
          f"(saturation ceiling = {run_config['laser_pulses']})")
    print(f"  total photons : {hist.sum():,}")
    if gt is not None:
        naive = bin_to_meter(hist.argmax(axis=-1), run_config)
        err = np.abs(naive - gt.true_distance)
        print(f"  glare pixels  : {gt.is_glare_affected.sum()} "
              f"({100.0 * gt.is_glare_affected.mean():.1f} % of the frame)")
        print(f"  mixed pixels  : {gt.is_mixed_pixel.sum()}")
        print(f"  strongest-echo vs GT : RMSE {np.sqrt((err ** 2).mean()):.3f} m, "
              f"{(err > 0.5).sum()} ghost pixels (>50 cm off)")
        print("    ^ this error is the point: it is what the glare-detection")
        print("      algorithms in algorithms/ are built to remove.")
    print("-" * 68)
    print(f"  saved         : {npz_path}")
    if preview_path:
        print(f"  preview       : {preview_path}")
    print("=" * 68)
    print()


# =============================================================================
# CLI
# =============================================================================
def build_parser():
    p = argparse.ArgumentParser(
        prog="python main.py",
        description="SPAD LiDAR forward model: scene in, photon-count histogram out.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n"
               "  python main.py --list-scenes\n"
               "  python main.py --scene s2_single_hr --preview\n"
               "  python main.py --scene s3_multi_object --ambient-kcps 20000 --seed 7\n"
               "  python main.py --dump-scene-template my_scene.json\n"
               "  python main.py --scene custom --scene-file my_scene.json --preview\n")

    p.add_argument("--scene", default="s2_single_hr",
                   help="which scene to simulate (default: s2_single_hr; --list-scenes)")
    p.add_argument("--scene-file", metavar="FILE",
                   help="JSON scene description, used with --scene custom")
    p.add_argument("--out", metavar="FILE",
                   help="output .npz (default: out/<scene>.npz)")
    p.add_argument("--preview", nargs="?", const=True, default=False, metavar="FILE",
                   help="also save a PNG sanity figure (default: next to the .npz)")

    g = p.add_argument_group("physics overrides (anything else: --set key=value)")
    g.add_argument("--ambient-kcps", type=float, help="background light level (default 3000)")
    g.add_argument("--pulses", type=int, help="laser pulses accumulated per frame (default 10000)")
    g.add_argument("--bins", type=int, help="time bins T per histogram (default 80)")
    g.add_argument("--resolution", type=int, metavar="N", help="frame size, sets both H and W")
    g.add_argument("--seed", type=int, help="RNG seed (default 42; same seed -> same frame)")
    g.add_argument("--set", action="append", metavar="KEY=VALUE",
                   help="override any SYSTEM_CONFIG key, repeatable")

    g = p.add_argument_group("scene options")
    g.add_argument("--s5-range", type=float, default=5.0, help="s5_lateral: stripe range (m)")
    g.add_argument("--s5-gap", type=float, default=10.0, help="s5_lateral: stripe gap (cm)")
    g.add_argument("--s5-roll", type=float, default=0.0, help="s5_lateral: pattern roll (deg)")
    g.add_argument("--s6-delta-r", type=float, default=1.0, help="s6_range: depth gap (m)")

    g = p.add_argument_group("other")
    g.add_argument("--list-scenes", action="store_true", help="list the built-in scenes and exit")
    g.add_argument("--dump-scene-template", metavar="FILE",
                   help="write an annotated example scene JSON and exit")
    g.add_argument("--no-gt", action="store_true", help="skip ground truth (slightly faster)")
    g.add_argument("--save-clean", action="store_true",
                   help="also store the noiseless expected histogram")
    g.add_argument("--debug", action="store_true", help="print every module's checkpoint stats")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.list_scenes:
        print("\nbuilt-in scenes (--scene <name>):\n")
        for name, desc in SCENE_HELP:
            print(f"  {name:<20} {desc}")
        print("\nmaterials usable in a custom scene JSON:\n")
        for name, mat in MATERIALS.items():
            print(f"  {name:<10} rho_spec={mat['rho_specular']:.2f} "
                  f"rho_diff={mat['rho_diffuse']:.2f} "
                  f"roughness={mat['roughness']:.2f} "
                  f"rho_retro={mat.get('rho_retro', 0.0):.1f}")
        print()
        return 0

    if args.dump_scene_template:
        path = args.dump_scene_template
        with open(path, "w", encoding="utf-8") as f:
            json.dump(SCENE_TEMPLATE, f, indent=2, ensure_ascii=False)
        notes = os.path.splitext(path)[0] + "_README.txt"
        with open(notes, "w", encoding="utf-8") as f:
            f.write(SCENE_TEMPLATE_NOTES)
        print(f"wrote {path}")
        print(f"wrote {notes}   (field reference)")
        print(f"\nedit it, then:  python main.py --scene custom --scene-file {path} --preview")
        return 0

    overrides = collect_overrides(args)
    run_config = {**SYSTEM_CONFIG, **overrides}
    scene = build_scene(args, run_config)

    print(f"[forward model] {scene.name}: "
          f"{run_config['H']}x{run_config['W']} pixels x {run_config['T']} bins, "
          f"{run_config['rays_per_pixel']} rays/pixel, "
          f"{run_config['laser_pulses']} pulses ... ", end="", flush=True)

    result = simulate(scene, overrides=overrides, seed=args.seed,
                      with_ground_truth=not args.no_gt,
                      return_clean=args.save_clean, debug=args.debug)
    print("done")

    npz_path = args.out or os.path.join("out", f"{scene.name}.npz")
    save_npz(npz_path, result, run_config, save_clean=args.save_clean)

    preview_path = None
    if args.preview:
        preview_path = (args.preview if isinstance(args.preview, str)
                        else os.path.splitext(npz_path)[0] + ".png")
        try:
            save_preview(preview_path, result, run_config)
        except Exception as exc:              # matplotlib missing / headless trouble
            print(f"[warn] preview not saved: {exc}")
            preview_path = None

    print_summary(result, run_config, npz_path, preview_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
