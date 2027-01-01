#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《자이로 구슬 미로》 PWA 아이콘 생성기.

진한 월넛 원목 판 위에 황동 라비린스 벽과 함정 구멍, 가운데 빛나는 쇠구슬을
2048px 캔버스에 numpy 로 그린 뒤 LANCZOS 로 줄여 저장한다.

  icons/icon-192.png            (192x192, any, 둥근 모서리)
  icons/icon-512.png            (512x512, any, 둥근 모서리)
  icons/icon-maskable-512.png   (512x512, maskable, 전체 채움 + 안전권 72%)
  icons/apple-touch-icon.png    (180x180, iOS 용 전체 채움)
"""
import os
import math
import numpy as np
from PIL import Image, ImageFilter

S = 2048
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "icons")


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def sample_grad(t, stops):
    """t: float array (0..1) -> rgb float array (t.shape + (3,)) in 0..1"""
    pos = np.array([s[0] for s in stops], dtype=np.float32)
    col = np.array([hex_rgb(s[1]) for s in stops], dtype=np.float32) / 255.0
    tt = np.clip(t, 0.0, 1.0)
    out = np.empty(tt.shape + (3,), dtype=np.float32)
    for c in range(3):
        out[..., c] = np.interp(tt, pos, col[:, c])
    return out


def over(dst, src):
    """straight-alpha 'over' of src on dst (both float RGBA 0..1)."""
    da = dst[..., 3:4]
    sa = src[..., 3:4]
    oa = sa + da * (1.0 - sa)
    safe = np.where(oa > 1e-6, oa, 1.0)
    out_rgb = (src[..., :3] * sa + dst[..., :3] * da * (1.0 - sa)) / safe
    out = np.empty_like(dst)
    out[..., :3] = np.clip(out_rgb, 0.0, 1.0)
    out[..., 3:4] = np.clip(oa, 0.0, 1.0)
    return out


def solid(rgb, alpha):
    """rgb: (3,) or (H,W,3) float; alpha: (H,W) float -> RGBA float array"""
    h, w = alpha.shape
    arr = np.empty((h, w, 4), dtype=np.float32)
    arr[..., :3] = np.clip(rgb, 0.0, 1.0)
    arr[..., 3] = np.clip(alpha, 0.0, 1.0)
    return arr


def blur_a(mask, radius):
    img = Image.fromarray((np.clip(mask, 0.0, 1.0) * 255.0).astype(np.uint8), "L")
    img = img.filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(img, dtype=np.float32) / 255.0


def shift(mask, dx, dy):
    """shift a 2D array by integer pixels (dx right, dy down), zero fill."""
    out = np.zeros_like(mask)
    h, w = mask.shape
    xs0, xs1 = max(0, dx), min(w, w + dx)
    ys0, ys1 = max(0, dy), min(h, h + dy)
    out[ys0:ys1, xs0:xs1] = mask[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx]
    return out


def arc_ring_mask(px, py, r_mid, width, gap_start_deg, gap_end_deg):
    """ring of radius r_mid with a round-capped gap between gap_start and gap_end (clockwise deg)."""
    r = np.sqrt(px * px + py * py)
    ang = (np.degrees(np.arctan2(py, px)) + 360.0) % 360.0
    g0, g1 = gap_start_deg % 360.0, gap_end_deg % 360.0
    if g0 <= g1:
        in_gap = (ang >= g0) & (ang <= g1)
    else:
        in_gap = (ang >= g0) | (ang <= g1)
    ring = (np.abs(r - r_mid) <= width / 2.0) & (~in_gap)
    for g in (g0, g1):
        a = math.radians(g)
        ring |= ((px - r_mid * math.cos(a)) ** 2 + (py - r_mid * math.sin(a)) ** 2) <= (width / 2.0) ** 2
    return ring


def radial_segment_mask(px, py, theta_deg, ra, rb, width):
    a = math.radians(theta_deg)
    ux, uy = math.cos(a), math.sin(a)
    t = px * ux + py * uy
    tc = np.clip(t, ra, rb)
    qx = px - tc * ux
    qy = py - tc * uy
    return (qx * qx + qy * qy) <= (width / 2.0) ** 2


def build(scale=1.0, corner_radius=0.215):
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    xx = (xx + 0.5) / S
    yy = (yy + 0.5) / S
    px = xx - 0.5
    py = yy - 0.5
    r = np.sqrt(px * px + py * py)

    # ---------- 1. background: deep walnut with warm top glow ----------
    d = np.sqrt(((xx - 0.5) * 0.95) ** 2 + ((yy - 0.40) * 1.05) ** 2) / 0.70
    bg_rgb = sample_grad(d, [
        (0.00, "#3d2714"),
        (0.30, "#241509"),
        (0.62, "#140c06"),
        (1.00, "#070403"),
    ])
    grain = 1.0 + 0.05 * np.sin((xx * 1.1 + yy * 0.35) * 46.0 + np.sin(yy * 7.0) * 1.6)
    bg_rgb = np.clip(bg_rgb * grain[..., None], 0.0, 1.0)
    canvas = solid(bg_rgb, np.ones_like(r))
    del bg_rgb, grain

    # ---------- 2. emblem geometry (fractions of canvas, times scale) ----------
    R_OUT = 0.400 * scale
    R_IN = 0.338 * scale
    R_WALL_A = 0.252 * scale
    R_WALL_B = 0.166 * scale
    W_WALL = 0.030 * scale
    W_RING = R_OUT - R_IN

    # warm ambient glow behind the board
    glow_a = np.exp(-((r / (0.50 * scale)) ** 2) * 1.9) * 0.24
    canvas = over(canvas, solid(np.array([1.0, 0.72, 0.32], np.float32), glow_a))
    del glow_a

    # drop shadow under the board
    sh = blur_a((r <= R_OUT).astype(np.float32), S * 0.020)
    canvas = over(canvas, solid(np.zeros((S, S, 3), np.float32), shift(sh, 0, int(S * 0.018)) * 0.65))
    del sh

    # ---------- 3. wood floor ----------
    floor_mask = (r <= R_IN).astype(np.float32)
    fcx, fcy = 0.470 * scale, 0.425 * scale          # light centre slightly upper-left
    fd = np.sqrt((px - (fcx - 0.5)) ** 2 + (py - (fcy - 0.5)) ** 2) / (0.98 * R_IN) * 0.5
    floor_rgb = sample_grad(fd, [
        (0.00, "#96602e"),
        (0.28, "#805024"),
        (0.55, "#683d1b"),
        (0.80, "#472711"),
        (1.00, "#2a1609"),
    ])
    # concentric wood grain rings (subtle)
    wood = 1.0 + 0.055 * np.sin(r / scale * 92.0 + np.sin(np.arctan2(py, px) * 5.0) * 1.4)
    wood *= 1.0 + 0.025 * np.sin(r / scale * 23.0 + 1.2)
    floor_rgb = np.clip(floor_rgb * wood[..., None], 0.0, 1.0)
    # inner shadow cast by the brass rim
    occ = np.clip((r - (R_IN - 0.040 * scale)) / (0.040 * scale), 0.0, 1.0)
    floor_rgb = floor_rgb * (1.0 - 0.62 * (occ ** 1.7))[..., None]
    canvas = over(canvas, solid(floor_rgb, floor_mask))
    del floor_rgb, fd, wood, occ, floor_mask

    # ---------- 4. trap holes ----------
    hole_defs = [
        (22.0, 0.301 * scale, 0.031 * scale),    # outer channel, lower-right
        (198.0, 0.210 * scale, 0.027 * scale),   # inner channel, upper-left
    ]
    for ang_deg, h_rad, h_r in hole_defs:
        a = math.radians(ang_deg)
        hx, hy = h_rad * math.cos(a), h_rad * math.sin(a)
        hpx, hpy = px - hx, py - hy
        hr = np.sqrt(hpx * hpx + hpy * hpy)
        # soft shadow around the hole
        hs = blur_a((hr <= h_r + 0.006 * scale).astype(np.float32), S * 0.004)
        canvas = over(canvas, solid(np.zeros((S, S, 3), np.float32), shift(hs, int(S * 0.002), int(S * 0.004)) * 0.55))
        # brass eyelet
        ring = ((hr <= h_r) & (hr >= h_r - 0.0075 * scale)).astype(np.float32)
        t_lin = 0.5 + (hpx + hpy) / (2.0 * math.sqrt(2.0) * h_r)
        ring_rgb = sample_grad(t_lin, [(0.0, "#ffe9b8"), (0.35, "#c9963f"), (0.62, "#8a5f22"), (0.85, "#d8ab5c"), (1.0, "#6b4718")])
        canvas = over(canvas, solid(ring_rgb, ring))
        # dark pit: deepest upper-left
        pit = (hr < h_r - 0.0075 * scale).astype(np.float32)
        t_pit = np.sqrt(((hpx + 0.30 * h_r) ** 2 + (hpy + 0.30 * h_r) ** 2)) / (h_r * 1.55)
        pit_rgb = sample_grad(t_pit, [(0.0, "#000000"), (0.45, "#070302"), (0.82, "#1b0e06"), (1.0, "#3a2210")])
        canvas = over(canvas, solid(pit_rgb, pit))

    # ---------- 5. brass maze walls ----------
    wall = arc_ring_mask(px, py, R_WALL_A, W_WALL, 292.0, 334.0)      # gap upper-right
    wall |= arc_ring_mask(px, py, R_WALL_B, W_WALL, 118.0, 160.0)     # gap lower-left
    wall |= radial_segment_mask(px, py, 44.0, R_WALL_B, R_WALL_A, W_WALL)    # connector lower-right
    wall |= radial_segment_mask(px, py, 232.0, R_WALL_A, R_IN - 0.004 * scale, W_WALL)  # outer connector upper-left
    wall_mask = wall.astype(np.float32)
    del wall

    # wall shadow onto the floor
    wsh = blur_a(wall_mask, S * 0.009)
    canvas = over(canvas, solid(np.zeros((S, S, 3), np.float32), shift(wsh, int(S * 0.005), int(S * 0.009)) * 0.62))
    del wsh

    # brass wall body (metallic diagonal gradient)
    t_w = 0.5 + (px + py) / (2.0 * math.sqrt(2.0) * R_WALL_A)
    wall_rgb = sample_grad(t_w, [
        (0.00, "#fff1cd"),
        (0.20, "#e9c078"),
        (0.42, "#b98536"),
        (0.55, "#f5d99c"),
        (0.72, "#b98536"),
        (0.90, "#8a5f24"),
        (1.00, "#d3a656"),
    ])
    canvas = over(canvas, solid(wall_rgb, wall_mask))
    del wall_rgb, t_w

    # crisp light edge along upper-left side of walls
    edge_hi = np.clip(wall_mask - shift(wall_mask, int(S * 0.0045), int(S * 0.0045)), 0.0, 1.0) * wall_mask
    canvas = over(canvas, solid(np.array([1.0, 0.96, 0.82], np.float32), blur_a(edge_hi, S * 0.0012) * 0.55))
    edge_lo = np.clip(wall_mask - shift(wall_mask, -int(S * 0.0045), -int(S * 0.0045)), 0.0, 1.0) * wall_mask
    canvas = over(canvas, solid(np.array([0.16, 0.09, 0.03], np.float32), blur_a(edge_lo, S * 0.0012) * 0.45))
    del edge_hi, edge_lo, wall_mask

    # ---------- 6. outer brass rim ----------
    rim_mask = ((r >= R_IN) & (r <= R_OUT)).astype(np.float32)
    lin = 0.5 + (px + py) / (2.0 * math.sqrt(2.0) * R_OUT)
    rim_rgb = sample_grad(lin, [
        (0.00, "#fff5d6"),
        (0.15, "#ecc582"),
        (0.32, "#b07d32"),
        (0.50, "#f3d494"),
        (0.65, "#c08c3b"),
        (0.83, "#7a541d"),
        (1.00, "#dcb266"),
    ])
    # bevel darker on both rims
    edge_out = np.clip(1.0 - (R_OUT - r) / (0.011 * scale), 0.0, 1.0)
    edge_in = np.clip(1.0 - (r - R_IN) / (0.011 * scale), 0.0, 1.0)
    bevel = np.maximum(edge_out * 0.62, edge_in * 0.55)
    rim_rgb = rim_rgb * (1.0 - bevel[..., None] * 0.58)
    canvas = over(canvas, solid(rim_rgb, rim_mask))
    del rim_rgb, edge_out, edge_in, bevel, lin

    # thin specular arcs on the rim (upper-left bright, right secondary sheen)
    ang_deg = (np.degrees(np.arctan2(py, px)) + 360.0) % 360.0
    spec_dir = np.exp(-((ang_deg - 226.0) / 30.0) ** 2) + 0.55 * np.exp(-((ang_deg - 308.0) / 20.0) ** 2)
    band = np.exp(-(((r - (R_IN + W_RING * 0.30)) / (W_RING * 0.15)) ** 2))
    canvas = over(canvas, solid(np.array([1.0, 0.98, 0.9], np.float32), rim_mask * band * spec_dir * 0.72))
    del ang_deg, spec_dir, band, rim_mask

    # ---------- 7. the steel ball ----------
    bx = 0.5 + 0.010 * scale
    by = 0.5 - 0.012 * scale
    Rb = 0.094 * scale
    dx = xx - bx
    dy = yy - by
    rr = np.sqrt(dx * dx + dy * dy)

    # warm golden aura
    aura = np.exp(-((rr / (Rb * 2.05)) ** 2) * 1.7) * 0.34
    canvas = over(canvas, solid(np.array([1.0, 0.76, 0.36], np.float32), aura))
    del aura

    # contact shadow (down-right)
    csh = blur_a((rr <= Rb * 1.02).astype(np.float32), S * 0.012)
    canvas = over(canvas, solid(np.zeros((S, S, 3), np.float32), shift(csh, int(S * 0.012 * scale), int(S * 0.020 * scale)) * 0.62))
    del csh

    # sphere shading
    mask_b = (rr <= Rb)
    nx = np.where(mask_b, dx / Rb, 0.0)
    ny = np.where(mask_b, dy / Rb, 0.0)
    nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
    Lx, Ly, Lz = -0.49, -0.57, 0.66
    Ln = math.sqrt(Lx * Lx + Ly * Ly + Lz * Lz)
    Lx, Ly, Lz = Lx / Ln, Ly / Ln, Lz / Ln
    Hx, Hy, Hz = Lx, Ly, Lz + 1.0
    Hn = math.sqrt(Hx * Hx + Hy * Hy + Hz * Hz)
    Hx, Hy, Hz = Hx / Hn, Hy / Hn, Hz / Hn

    diff = np.clip(nx * Lx + ny * Ly + nz * Lz, 0.0, 1.0)
    spec = np.clip(nx * Hx + ny * Hy + nz * Hz, 0.0, 1.0) ** 60
    spec_soft = np.clip(nx * Hx + ny * Hy + nz * Hz, 0.0, 1.0) ** 9
    # steel base: cool bright top → dark slate bottom
    base = sample_grad(1.0 - diff, [
        (0.00, "#f4f8fc"),
        (0.18, "#dfe8f2"),
        (0.42, "#aab7c6"),
        (0.66, "#6f7c8a"),
        (0.86, "#3d4753"),
        (1.00, "#1c2229"),
    ])
    # environment bounce from the wood floor (warm) on the lower-right rim
    bounce = np.clip(1.0 - nz, 0.0, 1.0) ** 2.2 * np.clip(nx * 0.55 + ny * 0.72, 0.0, 1.0)
    ball_rgb = base * (0.30 + 0.85 * diff)[..., None]
    ball_rgb = ball_rgb + np.array([0.95, 0.62, 0.24], np.float32) * bounce[..., None] * 0.80
    ball_rgb = ball_rgb + np.array([1.0, 1.0, 1.0], np.float32) * (spec * 1.0 + spec_soft * 0.28)[..., None]
    ball_a = np.clip((Rb - rr) / 0.0011, 0.0, 1.0)
    canvas = over(canvas, solid(np.clip(ball_rgb, 0.0, 1.0), ball_a))
    del nx, ny, nz, diff, spec, spec_soft, base, bounce, ball_rgb, mask_b, dx, dy, rr, ball_a

    # ---------- 8. rounded-corner mask (for 'any' icons) ----------
    if corner_radius:
        cr = corner_radius
        qx = np.abs(px) - (0.5 - cr)
        qy = np.abs(py) - (0.5 - cr)
        dist = np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2) + np.minimum(np.maximum(qx, qy), 0.0) - cr
        canvas[..., 3] *= np.clip(-dist / (1.6 / S), 0.0, 1.0)

    img = Image.fromarray((np.clip(canvas, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGBA")
    return img


def save(img, name, size):
    out = img.resize((size, size), Image.LANCZOS)
    path = os.path.join(OUT, name)
    out.save(path, "PNG", optimize=True)
    print("saved", path, out.size, os.path.getsize(path), "bytes")


def main():
    os.makedirs(OUT, exist_ok=True)
    any_icon = build(scale=1.0, corner_radius=0.215)
    save(any_icon, "icon-512.png", 512)
    save(any_icon, "icon-192.png", 192)
    del any_icon

    maskable = build(scale=0.875, corner_radius=None)   # emblem diameter 0.80*0.875 = 0.70 (72% safe circle)
    save(maskable, "icon-maskable-512.png", 512)
    del maskable

    touch = build(scale=0.96, corner_radius=None)       # opaque full square, iOS rounds it itself
    save(touch, "apple-touch-icon.png", 180)
    del touch


if __name__ == "__main__":
    main()
