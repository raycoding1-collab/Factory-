"""Render profiles (draft/review/final), colour management, motion blur and the
lens-finish compositor (bloom, vignette, lateral chromatic aberration, film grain)."""
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from anim.spec import S  # noqa: E402


def apply_tuning(sc, p):
    """Sampling, denoising and light-path settings (also re-applied by render.py to saved .blends)."""
    sp = S()
    cy = sc.cycles
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = p["adaptive_threshold"]
    cy.adaptive_min_samples = 0
    cy.use_denoising = bool(p["denoise"])
    if p["denoise"]:
        cy.denoiser = "OPENIMAGEDENOISE"
        cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cy.denoising_prefilter = "ACCURATE" if p["denoise_quality"] == "HIGH" else "FAST"
        cy.denoising_quality = p["denoise_quality"]
    lp = sp["render"]["light_paths"]
    cy.max_bounces = lp["max_bounces"]
    cy.diffuse_bounces = lp["diffuse"]
    cy.glossy_bounces = lp["glossy"]
    cy.transmission_bounces = lp["transmission"]
    cy.transparent_max_bounces = lp["transparent"]
    cy.volume_bounces = lp["volume"]
    cy.sample_clamp_indirect = lp["clamp_indirect"]
    cy.blur_glossy = lp["filter_glossy"]
    cy.caustics_reflective = lp["caustics"]
    cy.caustics_refractive = lp["caustics"]
    cy.use_fast_gi = bool(lp.get("fast_gi", False))
    cy.ao_bounces_render = int(lp.get("ao_bounces", 0))
    cy.adaptive_min_samples = int(p.get("adaptive_min_samples", 0))


def apply_profile(sc, profile, threads=None, fps=None, overrides=None):
    sp = S()
    p = dict(sp["render"]["profiles"][profile])
    p.update(overrides or {})
    r = sc.render
    r.engine = "CYCLES"
    r.resolution_x, r.resolution_y = p["resolution"]
    r.resolution_percentage = 100
    r.fps = int(fps or p["fps"])
    r.fps_base = 1.0
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = int(p["samples"])
    apply_tuning(sc, p)
    cy.use_light_tree = True
    cy.seed = 0
    cy.use_animated_seed = True
    try:
        sc.cycles.texture_limit_render = "4096"
    except Exception:
        pass
    r.use_persistent_data = True
    if threads:
        r.threads_mode = "FIXED"
        r.threads = int(threads)
    else:
        r.threads_mode = "AUTO"
    # motion blur: 180 degree shutter
    r.use_motion_blur = bool(p["motion_blur"])
    r.motion_blur_shutter = sp["look"]["shutter"]
    try:
        sc.cycles.motion_blur_position = "CENTER"
    except Exception:
        pass
    # output
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = str(p.get("png_depth", 8))
    r.image_settings.compression = 15
    r.use_file_extension = True
    colour_management(sc)
    setup_compositor(sc, bool(p["compositor"]))
    sc["profile"] = profile
    return p


def colour_management(sc):
    lk = S()["look"]
    sc.display_settings.display_device = "sRGB"
    sc.view_settings.view_transform = lk["view_transform"]
    try:
        sc.view_settings.look = lk["look"]
    except TypeError:
        pass
    mode = S()["lighting"]["mode"]
    sc.view_settings.exposure = S()["lighting"]["exposure_ev"][mode]
    sc.view_settings.gamma = 1.0


def setup_compositor(sc, enable=True):
    lk = S()["look"]
    if not enable:
        sc.compositing_node_group = None
        sc.render.use_compositing = False
        return None
    sc.render.use_compositing = True
    try:
        sc.render.compositor_device = "CPU"          # no GPU / EGL in this container
    except Exception:
        pass
    ng = bpy.data.node_groups.get("LensFinish")
    if ng:
        sc.compositing_node_group = ng
        return ng
    ng = bpy.data.node_groups.new("LensFinish", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N, L = ng.nodes, ng.links
    rl = N.new("CompositorNodeRLayers")
    # soft bloom on emissive lights and screens
    gl = N.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = lk["glare_threshold"]
    gl.inputs["Strength"].default_value = lk["glare_strength"]
    gl.inputs["Size"].default_value = 0.6
    L.new(rl.outputs["Image"], gl.inputs["Image"])
    # lateral chromatic aberration (dispersion grows toward the frame edges)
    ld = N.new("CompositorNodeLensdist")
    ld.inputs["Distortion"].default_value = 0.0
    ld.inputs["Dispersion"].default_value = lk["chromatic_aberration"]
    ld.inputs["Fit"].default_value = True
    L.new(gl.outputs["Image"], ld.inputs["Image"])
    # vignette: 1 - k * r^2 (r from the frame centre, normalised)
    ic = N.new("CompositorNodeImageCoordinates")
    L.new(ld.outputs["Image"], ic.inputs["Image"])
    vm = N.new("ShaderNodeVectorMath")
    vm.operation = "DISTANCE"
    vm.inputs[1].default_value = (0.5, 0.5, 0.0)
    L.new(ic.outputs["Normalized"], vm.inputs[0])
    sq = N.new("ShaderNodeMath")
    sq.operation = "POWER"
    sq.inputs[1].default_value = 2.0
    L.new(vm.outputs["Value"], sq.inputs[0])
    vg = N.new("ShaderNodeMath")
    vg.operation = "MULTIPLY_ADD"
    vg.inputs[1].default_value = -lk["vignette"] * 2.0
    vg.inputs[2].default_value = 1.0
    L.new(sq.outputs[0], vg.inputs[0])
    mul = N.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    L.new(ld.outputs["Image"], mul.inputs["A"])
    cmb = N.new("ShaderNodeCombineXYZ")
    for i in range(3):
        L.new(vg.outputs[0], cmb.inputs[i])
    L.new(cmb.outputs[0], mul.inputs["B"])
    # fine film grain: per-pixel, per-frame white noise, ~1-2 % amplitude
    wn = N.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "4D"
    st = N.new("CompositorNodeSceneTime")
    L.new(ic.outputs["Pixel"], wn.inputs["Vector"])
    L.new(st.outputs["Frame"], wn.inputs["W"])
    sub = N.new("ShaderNodeMath")
    sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = 0.5
    L.new(wn.outputs["Value"], sub.inputs[0])
    amp = N.new("ShaderNodeMath")
    amp.operation = "MULTIPLY_ADD"
    amp.inputs[1].default_value = lk["grain"] * 2.0
    amp.inputs[2].default_value = 1.0
    L.new(sub.outputs[0], amp.inputs[0])
    gcmb = N.new("ShaderNodeCombineXYZ")
    for i in range(3):
        L.new(amp.outputs[0], gcmb.inputs[i])
    grain = N.new("ShaderNodeMix")
    grain.data_type = "RGBA"
    grain.blend_type = "MULTIPLY"
    grain.inputs["Factor"].default_value = 1.0
    L.new(mul.outputs["Result"], grain.inputs["A"])
    L.new(gcmb.outputs[0], grain.inputs["B"])
    go = N.new("NodeGroupOutput")
    L.new(grain.outputs["Result"], go.inputs[0])
    sc.compositing_node_group = ng
    return ng
