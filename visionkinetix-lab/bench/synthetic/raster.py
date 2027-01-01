"""Small deterministic software rasteriser (numba). No GPU, no GL driver, same pixels everywhere.

Keeping the ID buffer gives exact visible-fraction ground truth for every player.
"""
import numba as nb
import numpy as np

FLOOR_X, FLOOR_Y, FLOOR_PPM = 18.0, 14.0, 50.0
WALL_Y, WALL_H = 12.5, 9.0


@nb.njit(cache=True, fastmath=True, parallel=True)
def background(out, zb, K, Rcw, C, floor, wall, side, sh):
    """Ray-cast gym floor and walls; `sh` rows are (x, y, radius, strength) contact shadows."""
    H, W = zb.shape
    f, cx, cy = K
    for j in nb.prange(H):
        for i in range(W):
            a, b = (i + .5 - cx) / f, (j + .5 - cy) / f
            dx = Rcw[0, 0] * a + Rcw[1, 0] * b + Rcw[2, 0]
            dy = Rcw[0, 1] * a + Rcw[1, 1] * b + Rcw[2, 1]
            dz = Rcw[0, 2] * a + Rcw[1, 2] * b + Rcw[2, 2]
            best, kind = 1e9, 0
            if dz < -1e-6:
                best, kind = -C[2] / dz, 1
            if dy > 1e-6:
                t = (WALL_Y - C[1]) / dy
                if 0 < t < best: best, kind = t, 2
            if abs(dx) > 1e-6:
                t = ((17.5 if dx > 0 else -17.5) - C[0]) / dx
                if 0 < t < best: best, kind = t, 3
            x, y, z = C[0] + dx * best, C[1] + dy * best, C[2] + dz * best
            r = g = bl = 30.
            if kind == 1:
                u, v = int((x + FLOOR_X) * FLOOR_PPM), int((FLOOR_Y - y) * FLOOR_PPM)
                if 0 <= u < floor.shape[1] and 0 <= v < floor.shape[0]:
                    bl, g, r = floor[v, u, 0], floor[v, u, 1], floor[v, u, 2]
                k = 1.
                for s in range(sh.shape[0]):
                    d2 = ((x - sh[s, 0]) ** 2 + (y - sh[s, 1]) ** 2) / (sh[s, 2] ** 2)
                    if d2 < 6: k *= 1 - sh[s, 3] * np.exp(-d2)
                bl, g, r = bl * k, g * k, r * k
            elif kind >= 2:
                tex = wall if kind == 2 else side
                p = (x + FLOOR_X) if kind == 2 else (y + FLOOR_Y)
                u, v = int(p * 40) % tex.shape[1], int((WALL_H - z) * 40)
                v = min(max(v, 0), tex.shape[0] - 1)
                bl, g, r = tex[v, u, 0], tex[v, u, 1], tex[v, u, 2]
            out[j, i, 0], out[j, i, 1], out[j, i, 2] = bl, g, r
            zb[j, i] = best


@nb.njit(cache=True, fastmath=True, parallel=True)
def triangles(out, zb, ib, sx, sy, sz, tri, shade, uv, col, tex_id, pid, tex):
    """Z-buffered triangles. tex_id<0 uses flat `col`; otherwise samples tex[tex_id] at uv."""
    H, W = zb.shape
    S = 16
    for s in nb.prange(S):
        y0s, y1s = H * s // S, H * (s + 1) // S
        for t in range(tri.shape[0]):
            a, b, c = tri[t, 0], tri[t, 1], tri[t, 2]
            if sz[a] < .3 or sz[b] < .3 or sz[c] < .3: continue
            x0, x1, x2, yA, yB, yC = sx[a], sx[b], sx[c], sy[a], sy[b], sy[c]
            jmin, jmax = max(y0s, int(np.floor(min(yA, yB, yC)))), min(y1s - 1, int(np.ceil(max(yA, yB, yC))))
            if jmin > jmax: continue
            imin, imax = max(0, int(np.floor(min(x0, x1, x2)))), min(W - 1, int(np.ceil(max(x0, x1, x2))))
            if imin > imax: continue
            area = (x1 - x0) * (yC - yA) - (x2 - x0) * (yB - yA)
            if abs(area) < 1e-9: continue
            inv = 1 / area
            for j in range(jmin, jmax + 1):
                py = j + .5
                for i in range(imin, imax + 1):
                    px = i + .5
                    w1 = ((px - x0) * (yC - yA) - (x2 - x0) * (py - yA)) * inv
                    w2 = ((x1 - x0) * (py - yA) - (px - x0) * (yB - yA)) * inv
                    w0 = 1 - w1 - w2
                    if w0 < -1e-4 or w1 < -1e-4 or w2 < -1e-4: continue
                    z = w0 * sz[a] + w1 * sz[b] + w2 * sz[c]
                    if z >= zb[j, i]: continue
                    zb[j, i] = z
                    ib[j, i] = pid[t]
                    l = w0 * shade[a] + w1 * shade[b] + w2 * shade[c]
                    k = tex_id[t]
                    if k >= 0:
                        u = w0 * uv[a, 0] + w1 * uv[b, 0] + w2 * uv[c, 0]
                        v = w0 * uv[a, 1] + w1 * uv[b, 1] + w2 * uv[c, 1]
                        ui = min(max(int(u * tex.shape[2]), 0), tex.shape[2] - 1)
                        vi = min(max(int((1 - v) * tex.shape[1]), 0), tex.shape[1] - 1)
                        for q in range(3): out[j, i, q] = tex[k, vi, ui, q] * l
                    else:
                        for q in range(3): out[j, i, q] = col[t, q] * l


class Camera:
    def __init__(self, pos, look, f, w, h):
        self.C = np.asarray(pos, float)
        fw = np.asarray(look, float) - self.C; fw /= np.linalg.norm(fw)
        rt = np.cross(fw, [0, 0, 1.]); rt /= np.linalg.norm(rt)
        self.R = np.stack([rt, np.cross(fw, rt), fw])
        self.K = np.array([f, w / 2, h / 2], float)

    def project(self, p):
        q = (np.asarray(p, float) - self.C) @ self.R.T
        z = np.maximum(q[..., 2], 1e-6)
        return self.K[0] * q[..., 0] / z + self.K[1], self.K[0] * q[..., 1] / z + self.K[2], q[..., 2]
