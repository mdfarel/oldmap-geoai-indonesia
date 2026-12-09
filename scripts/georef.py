"""Choice of the image-to-ground transformation of an old map from its control points.

Fits are made in Web Mercator, which is conformal, so a Helmert fit (shift, rotation, one scale) keeps the sheet's own
shape: no stretch, no shear. An affine fit (two scales and a shear) is accepted only where it is paper shrinkage and not
drawing error: at least MIN_AFFINE points, leave-one-out error at most GAIN of the Helmert one, and the two scales
within MAX_ANISO of each other. Projective and higher polynomial fits are not used: with the handful of points an old
map allows they extrapolate badly outside the control points (leave-one-out errors of kilometres on these sheets)."""
import numpy as np
R = 6378137.0; MIN_AFFINE = 6; GAIN = 0.8; MAX_ANISO = 1.08

def merc(lon, lat): return np.c_[np.radians(lon) * R, R * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))]

def helmert(p, q):
    """x' = a x + b y + c, y' = b x - a y + d (image y runs down, ground y up) -> 2x3 matrix."""
    n = len(p); A = np.zeros((2 * n, 4)); A[0::2] = np.c_[p, np.ones(n), np.zeros(n)]; A[1::2] = np.c_[-p[:, 1], p[:, 0], np.zeros(n), np.ones(n)]
    a, b, c, d = np.linalg.lstsq(A, q.ravel(), rcond=None)[0]
    return np.array([[a, b, c], [b, -a, d]])

def affine(p, q): return np.linalg.lstsq(np.c_[p, np.ones(len(p))], q, rcond=None)[0].T

def _err(M, p, q): return np.hypot(*((np.c_[p, np.ones(len(p))] @ M.T) - q).T)

def _loo(f, p, q, k):
    if len(p) <= k: return None
    e = [_err(f(np.delete(p, i, 0), np.delete(q, i, 0)), p[i:i + 1], q[i:i + 1])[0] for i in range(len(p))]
    return float(np.sqrt(np.mean(np.square(e))))

def choose(gcps, force=None):
    """gcps: rows of px, py, lon, lat. Returns the 2x3 matrix pixel -> EPSG:3857 and a report in ground metres."""
    g = np.asarray(gcps, float); p = g[:, :2]; q = merc(g[:, 2], g[:, 3]); k = 1 / np.cosh(np.radians(g[:, 3].mean()))
    H = helmert(p, q); A = affine(p, q); s = np.linalg.svd(A[:, :2], compute_uv=False); aniso = float(s[0] / s[1])
    lh = _loo(helmert, p, q, 2); la = _loo(affine, p, q, 3)
    ok = len(p) >= MIN_AFFINE and la is not None and la <= GAIN * lh and aniso <= MAX_ANISO
    kind = force or ("affine" if ok else "helmert"); M = A if kind == "affine" else H; e = _err(M, p, q) * k
    loo = la if kind == "affine" else lh
    return M, {"fit": kind, "rmse_m": round(float(np.sqrt((e ** 2).mean())), 1), "max_m": round(float(e.max()), 1),
               "loo_m": None if loo is None else round(loo * k, 1), "aniso": round(aniso, 3),
               "mpp": round(float(np.sqrt(abs(np.linalg.det(M[:, :2]))) * k), 2), "res_m": [round(float(v), 1) for v in e]}
