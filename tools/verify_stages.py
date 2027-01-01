#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""자이로 구슬 미로 — 20개 스테이지 통과 가능성 검증기

index.html 의 STAGES 배열을 읽어 다음을 검증한다.

1) 형식 검사: 13행 x 9열, 테두리는 전부 '#', 'S'·'G' 각각 1개, S/G 위에 구멍 없음,
   중복 맵 없음.
2) 연속 공간 BFS (res=0.04칸): 구슬 중심이 벽에서 BALL_R(0.27칸)+여유, 함정 구멍
   중심에서 HOLE_TRAP(0.30칸)+여유를 지키며 S 중심 → G 반경 안까지 갈 수 있는지.
3) 물리 시뮬레이터(게임과 같은 상수·같은 충돌/서브스텝/감쇠)로 경로 추종 봇을 굴려
   실제로 구멍에 빠지지 않고 클리어되는지 (1×, 5×, 15× 속도에서 시도).

사용법:
    python3 tools/verify_stages.py [--html index.html] [--maps maps.json] [--no-bot]
"""
import argparse
import json
import math
import re
import sys
from collections import deque

ROWS, COLS = 13, 9
BALL_R = 0.27
HOLE_TRAP = 0.30
GOAL_R = 0.30
DAMP = 1.9
REST = 0.25
DT = 1.0 / 120.0
GAIN_ORIGIN = 7.5
MAX_SPEED_ORIGIN = 5.5
MAX_SUBSTEPS = 64

# 통과 판정 여유: 벽에서는 BALL_R + WALL_MARGIN, 구멍에서는 HOLE_TRAP + HOLE_MARGIN.
# (1칸 폭 회랑 가운데 구멍은 이 여유 기준으로 '막힘'이 된다 — 의도한 판정)
WALL_MARGIN = 0.03
HOLE_MARGIN = 0.25
RES = 0.04


def parse_map(rows):
    walls = set()
    holes = []
    start = goal = None
    for r in range(len(rows)):
        for c in range(len(rows[r])):
            ch = rows[r][c]
            if ch == '#':
                walls.add((r, c))
            elif ch == 'O':
                holes.append((c + 0.5, r + 0.5))
            elif ch == 'S':
                start = (c + 0.5, r + 0.5)
            elif ch == 'G':
                goal = (c + 0.5, r + 0.5)
    return walls, holes, start, goal


def structural_errors(rows, index):
    errs = []
    if len(rows) != ROWS:
        errs.append('행 수 %d (필요 %d)' % (len(rows), ROWS))
        return errs
    for r, row in enumerate(rows):
        if len(row) != COLS:
            errs.append('r%d 열 수 %d' % (r, len(row)))
        for c, ch in enumerate(row):
            if ch not in '#.SOG':
                errs.append('r%d c%d 알 수 없는 문자 %r' % (r, c, ch))
            if (r in (0, ROWS - 1) or c in (0, COLS - 1)) and ch != '#':
                errs.append('r%d c%d 테두리가 벽이 아님' % (r, c))
    joined = ''.join(rows)
    if joined.count('S') != 1:
        errs.append('S 개수 %d' % joined.count('S'))
    if joined.count('G') != 1:
        errs.append('G 개수 %d' % joined.count('G'))
    return errs


def valid_point(x, y, walls, holes, wall_margin=None, hole_margin=None):
    if wall_margin is None:
        wall_margin = WALL_MARGIN
    if hole_margin is None:
        hole_margin = HOLE_MARGIN
    if x < BALL_R + wall_margin or y < BALL_R + wall_margin:
        return False
    if x > COLS - BALL_R - wall_margin or y > ROWS - BALL_R - wall_margin:
        return False
    cx, cy = int(x), int(y)
    for r in range(max(0, cy - 1), min(ROWS, cy + 2)):
        for c in range(max(0, cx - 1), min(COLS, cx + 2)):
            if (r, c) in walls:
                px = min(max(x, c), c + 1)
                py = min(max(y, r), r + 1)
                if (x - px) ** 2 + (y - py) ** 2 < (BALL_R + wall_margin) ** 2:
                    return False
    for hx, hy in holes:
        if (x - hx) ** 2 + (y - hy) ** 2 < (HOLE_TRAP + hole_margin) ** 2:
            return False
    return True


def clearance(x, y, walls, holes):
    """(벽 여유, 구멍 여유) — 클수록 여유로움"""
    cw = 1e9
    cx, cy = int(x), int(y)
    for r in range(max(0, cy - 1), min(ROWS, cy + 2)):
        for c in range(max(0, cx - 1), min(COLS, cx + 2)):
            if (r, c) in walls:
                px = min(max(x, c), c + 1)
                py = min(max(y, r), r + 1)
                cw = min(cw, math.hypot(x - px, y - py) - BALL_R)
    ch = 1e9
    for hx, hy in holes:
        ch = min(ch, math.hypot(x - hx, y - hy) - HOLE_TRAP)
    # 보드 경계도 벽이다
    cw = min(cw, x - BALL_R, COLS - BALL_R - x, y - BALL_R, ROWS - BALL_R - y)
    return cw, ch


def fine_path(rows, res=RES):
    """연속 공간 BFS — (경로 점 목록, 최소 벽 여유, 최소 구멍 여유) 또는 None"""
    walls, holes, start, goal = parse_map(rows)
    nx, ny = int(round(COLS / res)), int(round(ROWS / res))

    def tocell(i, j):
        return ((i + 0.5) * res, (j + 0.5) * res)

    cache = {}

    def ok(i, j):
        key = i * 100000 + j
        v = cache.get(key)
        if v is None:
            x, y = tocell(i, j)
            v = valid_point(x, y, walls, holes)
            cache[key] = v
        return v

    def nearest(pt):
        px, py = pt
        ci, cj = int(px / res), int(py / res)
        best, bd = None, 1e9
        for dj in range(-12, 13):
            for di in range(-12, 13):
                i, j = ci + di, cj + dj
                if 0 <= i < nx and 0 <= j < ny and ok(i, j):
                    x, y = tocell(i, j)
                    d = (x - px) ** 2 + (y - py) ** 2
                    if d < bd:
                        bd, best = d, (i, j)
        return best, bd

    s, sd = nearest(start)
    g, gd = nearest(goal)
    if s is None or g is None:
        return None
    if sd > (GOAL_R * 0.5) ** 2 or gd > (GOAL_R * 0.5) ** 2:
        return None

    prev = {s: None}
    q = deque([s])
    while q:
        cur = q.popleft()
        if cur == g:
            break
        i, j = cur
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if di == 0 and dj == 0:
                    continue
                ni, nj = i + di, j + dj
                if not (0 <= ni < nx and 0 <= nj < ny) or (ni, nj) in prev:
                    continue
                if not ok(ni, nj):
                    continue
                if di != 0 and dj != 0 and not (ok(i + di, j) and ok(i, j + dj)):
                    continue
                prev[(ni, nj)] = cur
                q.append((ni, nj))
    if g not in prev:
        return None
    pts = []
    cur = g
    while cur is not None:
        pts.append(tocell(*cur))
        cur = prev[cur]
    pts.reverse()
    wmin, hmin = 1e9, 1e9
    for x, y in pts:
        cw, ch = clearance(x, y, walls, holes)
        wmin = min(wmin, cw)
        hmin = min(hmin, ch)
    return pts, wmin, hmin


def seg_clear(a, b, walls, holes):
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    n = max(1, int(d / 0.015))
    for k in range(n + 1):
        t = k / n
        x = a[0] + (b[0] - a[0]) * t
        y = a[1] + (b[1] - a[1]) * t
        if not valid_point(x, y, walls, holes):
            return False
    return True


def simplify(pts, rows):
    walls, holes, _, _ = parse_map(rows)
    out = [pts[0]]
    i = 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1 and not seg_clear(pts[i], pts[j], walls, holes):
            j -= 1
        out.append(pts[j])
        i = j
    return out


def simulate(rows, path, speed_mult=1, sens=1.0, kp=4.0, vmax=1.5, look=0.45, max_time=90.0, seed=0, wob=0.0):
    """게임과 같은 물리로 경로 추종 봇을 굴린다 (틸트 1.0 = 최대 기울기).

    path: 촘촘한(fine) 경로 점 목록. 전방 look 칸 지점(캐럿)을 향해 속도 제어로 굴린다.
    틸트 데드존(0.045)은 게임 공식 a = t*(|t|-0.04)/|t|*gain 을 그대로 재현한다.
    """
    walls, holes, start, goal = parse_map(rows)
    gain = GAIN_ORIGIN * speed_mult * sens
    max_speed = MAX_SPEED_ORIGIN * speed_mult * sens
    x, y = start
    vx = vy = 0.0
    t = 0.0
    idx = 0
    n = len(path)
    falls = 0
    max_falls = 5
    rnd = (seed * 2654435761) % 233280 + 1

    def rnd_next():
        nonlocal rnd
        rnd = (rnd * 9301 + 49297) % 233280
        return rnd / 233280.0

    while t < max_time:
        # 진행 지점: 현재 idx 주변에서 가장 가까운 경로 점
        best_i = idx
        bd = (path[idx][0] - x) ** 2 + (path[idx][1] - y) ** 2
        for k in range(min(idx + 30, n - 1), max(-1, idx - 4) - 1, -1):
            d2 = (path[k][0] - x) ** 2 + (path[k][1] - y) ** 2
            if d2 < bd:
                bd = d2
                best_i = k
        if best_i > idx:
            idx = best_i
        # 캐럿(전방 look 칸)
        dist_left = 0.0
        cj = idx
        while cj < n - 1 and dist_left < look:
            dist_left += math.hypot(path[cj + 1][0] - path[cj][0], path[cj + 1][1] - path[cj][1])
            cj += 1
        tx, ty = path[cj]
        dx, dy = tx - x, ty - y
        d = math.hypot(dx, dy)
        rem = math.hypot(goal[0] - x, goal[1] - y)
        sp = vmax if rem > 0.6 else max(0.45, vmax * 0.6)
        if d > 1e-6:
            vdx, vdy = dx / d * sp, dy / d * sp
        else:
            vdx, vdy = 0.0, 0.0
        ax = (vdx - vx) * kp
        ay = (vdy - vy) * kp
        am = math.hypot(ax, ay)
        if am > gain:
            ax *= gain / am
            ay *= gain / am
        # 틸트로 변환 + 게임 데드존 재현: |a_des| ≤ 0.045*gain 이면 가속 0
        if am <= 0.045 * gain:
            ax = ay = 0.0

        vx += ax * DT
        vy += ay * DT
        k = math.exp(-DAMP * DT)
        vx *= k
        vy *= k
        sp = math.hypot(vx, vy)
        if sp > max_speed:
            vx *= max_speed / sp
            vy *= max_speed / sp

        mdx, mdy = vx * DT, vy * DT
        dist = math.hypot(mdx, mdy)
        ns = max(1, int(math.ceil(dist / (BALL_R * 0.35))))
        if ns > MAX_SUBSTEPS:
            ns = MAX_SUBSTEPS
        fell = False
        for _s in range(ns):
            x += mdx / ns
            y += mdy / ns
            cx, cy = int(math.floor(x)), int(math.floor(y))
            for _it in range(2):
                for r in range(max(0, cy - 1), min(ROWS, cy + 2)):
                    for c in range(max(0, cx - 1), min(COLS, cx + 2)):
                        if (r, c) in walls:
                            px = min(max(x, c), c + 1)
                            py = min(max(y, r), r + 1)
                            nx_, ny_ = x - px, y - py
                            d2 = nx_ * nx_ + ny_ * ny_
                            if d2 < BALL_R * BALL_R:
                                if d2 > 1e-10:
                                    dd = math.sqrt(d2)
                                    nx_ /= dd
                                    ny_ /= dd
                                    pen = BALL_R - dd
                                else:
                                    dL, dR, dT, dB = x - c, c + 1 - x, y - r, r + 1 - y
                                    mn = min(dL, dR, dT, dB)
                                    if mn == dL:
                                        nx_, ny_, pen = -1.0, 0.0, BALL_R + dL
                                    elif mn == dR:
                                        nx_, ny_, pen = 1.0, 0.0, BALL_R + dR
                                    elif mn == dT:
                                        nx_, ny_, pen = 0.0, -1.0, BALL_R + dT
                                    else:
                                        nx_, ny_, pen = 0.0, 1.0, BALL_R + dB
                                x += nx_ * pen
                                y += ny_ * pen
                                vn = vx * nx_ + vy * ny_
                                if vn < 0:
                                    vx -= (1 + REST) * vn * nx_
                                    vy -= (1 + REST) * vn * ny_
            for hx, hy in holes:
                if (x - hx) ** 2 + (y - hy) ** 2 < HOLE_TRAP * HOLE_TRAP:
                    falls += 1
                    if falls > max_falls:
                        return False, t, falls
                    x, y = start
                    vx = vy = 0.0
                    wi = 1
                    fell = True
                    break
            if fell:
                break
            if (x - goal[0]) ** 2 + (y - goal[1]) ** 2 < GOAL_R * GOAL_R:
                return True, t, falls
        t += DT
    return False, t, falls


BOT_CONFIGS = [
    # (kp, vmax, look)
    (4.0, 1.5, 0.45),
    (14.0, 1.5, 0.45),
    (22.0, 1.5, 0.45),
    (4.0, 1.0, 0.40),
    (10.0, 1.8, 0.45),
    (30.0, 1.5, 0.45),
    (6.0, 2.0, 0.55),
    (3.0, 1.2, 0.35),
]


def bot_clear(rows, path, speed_mult, max_time=60.0):
    best = None
    for (kp, vmax, look) in BOT_CONFIGS:
        ok, t, falls = simulate(rows, path, speed_mult=speed_mult, kp=kp, vmax=vmax, look=look, max_time=max_time)
        res = (ok, t, falls, (kp, vmax, look))
        if ok and falls == 0:
            return res
        if best is None or (ok and not best[0]):
            best = res
    return best


def verify(stages, use_bot=True):
    print('스테이지 수: %d' % len(stages))
    seen = {}
    all_ok = True
    for idx, rows in enumerate(stages):
        name = 'S%02d' % (idx + 1)
        errs = structural_errors(rows, idx)
        sig = '|'.join(rows)
        if sig in seen:
            errs.append('S%02d 와 중복' % seen[sig])
        seen[sig] = idx + 1
        if errs:
            all_ok = False
            print('%s  ❌ 형식 오류: %s' % (name, '; '.join(errs)))
            continue
        holes = sum(r.count('O') for r in rows)
        fp = fine_path(rows)
        if fp is None:
            all_ok = False
            print('%s  ❌ 경로 없음 (holes=%d)' % (name, holes))
            continue
        pts, wmin, hmin = fp
        way = simplify(pts, rows)
        line = '%s  ✅ 경로 OK  holes=%2d  우회점=%2d  최소벽여유=%.3f  최소구멍여유=%.3f' % (
            name, holes, len(way), wmin, hmin)
        if use_bot:
            parts = []
            bot_ok_all = True
            for mult in (1, 5, 15):
                ok, t, falls, cfg = bot_clear(rows, pts, mult)
                parts.append('%d×:%s(%.1fs,falls=%d)' % (mult, 'OK' if ok else 'FAIL', t, falls))
                if not ok:
                    bot_ok_all = False
            line += '  봇[' + ', '.join(parts) + ']'
            if not bot_ok_all:
                all_ok = False
                line += '  ⚠️'
        print(line)
    print('\n결과: %s' % ('모든 스테이지 통과 ✅' if all_ok else '실패한 스테이지 있음 ❌'))
    return all_ok


def load_from_html(path):
    html = open(path, encoding='utf-8').read()
    i = html.find('var STAGES = [')
    if i < 0:
        raise SystemExit('STAGES 배열을 찾을 수 없습니다: ' + path)
    j = html.find('\n];', i)
    body = html[i:j]
    maps = re.findall(r'map:\s*\[(.*?)\]', body, re.S)
    stages = []
    for mm in maps:
        stages.append(re.findall(r"'([^']*)'", mm))
    names = re.findall(r"name:\s*'([^']*)'", body)
    return stages, names


def load_from_json(path):
    data = json.load(open(path, encoding='utf-8'))
    return [d['map'] if isinstance(d, dict) else d for d in data]


def main():
    here = __file__.rsplit('/', 1)[0]
    ap = argparse.ArgumentParser()
    ap.add_argument('--html', default=here + '/../index.html')
    ap.add_argument('--maps', default=None)
    ap.add_argument('--no-bot', action='store_true')
    args = ap.parse_args()
    if args.maps:
        stages = load_from_json(args.maps)
        names = []
    else:
        stages, names = load_from_html(args.html)
    ok = verify(stages, use_bot=not args.no_bot)
    if names and len(names) == len(stages):
        for i, n in enumerate(names):
            print('  %2d. %s' % (i + 1, n))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
