"""MATLAB R2025b ``delaunay(x, y)``: exact port of libmwmathcgeo's
cgeo_CgalDelaunayTri2 on CGAL 6 (Constrained_triangulation_plus_2 over
Triangulation_hierarchy_2 over Constrained_Delaunay_triangulation_2, exact
Shewchuk predicates).

Pipeline: de-duplicate (std::map, input order), boost::rand48 shuffle,
multiscale Hilbert median sort (limit 4, threshold 16, ratio 0.25, CGAL's
cross-platform nth_element), one-by-one hierarchy insertion without hint,
then finite faces in Compact_container order. Face rows keep CGAL's vertex
rotation, which MATLAB returns unchanged.
"""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np

_A48 = 0x5DEECE66D
_M48 = (1 << 48) - 1


class Rand48:
    """boost::rand48 with its default seed."""

    def __init__(self):
        self.x = 0x1330E

    def __call__(self):
        self.x = (_A48 * self.x + 0xB) & _M48
        return self.x >> 17


def _uniform_int(rng, lo, hi):
    """boost::random::detail::generate_uniform_int for rand48 (brange 2^31-1)."""
    rg = hi - lo
    if rg == 0:
        return lo
    bucket = (1 << 31) // (rg + 1)
    while True:
        r = rng() // bucket
        if r <= rg:
            return r + lo


def _random_shuffle(a):
    rng = Rand48()
    for i in range(1, len(a)):
        j = _uniform_int(rng, 0, i)
        a[i], a[j] = a[j], a[i]


def _nth_element(a, left, nth, end, k, up):
    """CGAL::nth_element (Lomuto partition, middle pivot)."""
    if left == end:
        return
    right = end - 1
    if left == right:
        return
    while True:
        piv = left + (right - left) // 2
        a[piv], a[right] = a[right], a[piv]
        pv = a[right][k]
        res = left
        if up:
            for it in range(left, right):
                if pv < a[it][k]:
                    a[res], a[it] = a[it], a[res]
                    res += 1
        else:
            for it in range(left, right):
                if a[it][k] < pv:
                    a[res], a[it] = a[it], a[res]
                    res += 1
        a[right], a[res] = a[res], a[right]
        if res == nth:
            return
        if nth < res:
            right = res - 1
        else:
            left = res + 1


def _split(a, b, e, k, up):
    if b >= e:
        return b
    m = b + (e - b) // 2
    _nth_element(a, b, m, e, k, up)
    return m


def _hilbert(a, x, upx, upy, b, e, limit=4):
    if e - b <= limit:
        return
    y = 1 - x
    m2 = _split(a, b, e, x, upx)
    m1 = _split(a, b, m2, y, upy)
    m3 = _split(a, m2, e, y, not upy)
    _hilbert(a, y, upy, upx, b, m1, limit)
    _hilbert(a, x, upx, upy, m1, m2, limit)
    _hilbert(a, x, upx, upy, m2, m3, limit)
    _hilbert(a, y, not upy, not upx, m3, e, limit)


def _multiscale(a, b, e, threshold=16, ratio=0.25):
    m = b
    if e - b >= threshold:
        m = b + int(float(e - b) * ratio)
        _multiscale(a, b, m, threshold, ratio)
    _hilbert(a, 0, False, False, m, e)


def spatial_sort(pts):
    """CGAL::spatial_sort (median policy) of a list of (x, y, ...) tuples."""
    a = list(pts)
    _random_shuffle(a)
    _multiscale(a, 0, len(a))
    return a


# exact predicates (float filter with Shewchuk-style bounds, rational fallback)

def _fr(v):
    return Fraction(v)


def orientation(p, q, r):
    dl = (q[0] - p[0]) * (r[1] - p[1])
    dr = (q[1] - p[1]) * (r[0] - p[0])
    d = dl - dr
    if abs(d) > 4e-16 * (abs(dl) + abs(dr)) and math.isfinite(d):
        return 1 if d > 0 else -1
    px, py, qx, qy, rx, ry = map(_fr, (p[0], p[1], q[0], q[1], r[0], r[1]))
    d = (qx - px) * (ry - py) - (qy - py) * (rx - px)
    return (d > 0) - (d < 0)


def incircle(a, b, c, d):
    adx, ady = a[0] - d[0], a[1] - d[1]
    bdx, bdy = b[0] - d[0], b[1] - d[1]
    cdx, cdy = c[0] - d[0], c[1] - d[1]
    al = adx * adx + ady * ady
    bl = bdx * bdx + bdy * bdy
    cl = cdx * cdx + cdy * cdy
    det = al * (bdx * cdy - cdx * bdy) + bl * (cdx * ady - adx * cdy) + cl * (adx * bdy - bdx * ady)
    perm = al * (abs(bdx * cdy) + abs(cdx * bdy)) + bl * (abs(cdx * ady) + abs(adx * cdy)) + cl * (abs(adx * bdy) + abs(bdx * ady))
    if abs(det) > 2e-15 * perm and math.isfinite(det):
        return 1 if det > 0 else -1
    ax, ay, bx, by, cx, cy, dx, dy = map(_fr, (a[0], a[1], b[0], b[1], c[0], c[1], d[0], d[1]))
    adx, ady, bdx, bdy, cdx, cdy = ax - dx, ay - dy, bx - dx, by - dy, cx - dx, cy - dy
    det = (adx * adx + ady * ady) * (bdx * cdy - cdx * bdy) + (bdx * bdx + bdy * bdy) * (cdx * ady - adx * cdy) + (cdx * cdx + cdy * cdy) * (adx * bdy - bdx * ady)
    return (det > 0) - (det < 0)


def _cmp(a, b):
    return (a > b) - (a < b)


def _closer(p, q, r):
    """compare_distance_2(p, q, r) == SMALLER."""
    dq = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2
    dr = (r[0] - p[0]) ** 2 + (r[1] - p[1]) ** 2
    if abs(dq - dr) > 1e-15 * (dq + dr):
        return dq < dr
    px, py, qx, qy, rx, ry = map(_fr, (p[0], p[1], q[0], q[1], r[0], r[1]))
    return (qx - px) ** 2 + (qy - py) ** 2 < (rx - px) ** 2 + (ry - py) ** 2


def _collinear_between(p, q, r):
    if p[0] == r[0]:
        c_pq, c_qr = _cmp(p[1], q[1]), _cmp(q[1], r[1])
    else:
        c_pq, c_qr = _cmp(p[0], q[0]), _cmp(q[0], r[0])
    return (c_pq < 0 and c_qr < 0) or (c_pq > 0 and c_qr > 0)


def _ccw(i):
    return (i + 1) % 3


def _cw(i):
    return (i + 2) % 3


FACE, EDGE, VERTEX, OUTSIDE_CONVEX_HULL, OUTSIDE_AFFINE_HULL = range(5)


class _CDT:
    """Triangulation_data_structure_2 + Triangulation_2 + Constrained_Delaunay_triangulation_2
    without constraints. Faces live in a Compact_container (LIFO free list)."""

    def __init__(self, filtering=False):
        self.filtering = filtering
        self.dim = -2
        self.fv = []
        self.fn = []
        self.alive = []
        self.free = []
        self.vpt = []
        self.vface = []
        self.up = []
        self.down = []
        self.info = []
        self.inf = self._insert_dim_up(-1, True)

    # --- Compact_container / TDS primitives
    def _create_face(self, v0=-1, v1=-1, v2=-1, n0=-1, n1=-1, n2=-1):
        if self.free:
            f = self.free.pop()
            self.fv[f] = [v0, v1, v2]
            self.fn[f] = [n0, n1, n2]
            self.alive[f] = True
        else:
            f = len(self.fv)
            self.fv.append([v0, v1, v2])
            self.fn.append([n0, n1, n2])
            self.alive.append(True)
        return f

    def _delete_face(self, f):
        self.alive[f] = False
        self.free.append(f)

    def _create_vertex(self):
        self.vpt.append(None)
        self.vface.append(-1)
        self.up.append(-1)
        self.down.append(-1)
        self.info.append(-1)
        return len(self.vpt) - 1

    def faces(self):
        return [f for f in range(len(self.fv)) if self.alive[f]]

    def nverts(self):
        return len(self.vpt) - 1

    def _fdim(self, f):
        V = self.fv[f]
        if V[2] != -1:
            return 2
        return 1 if V[1] != -1 else 0

    def _index(self, f, v):
        V = self.fv[f]
        if V[0] == v:
            return 0
        if V[1] == v:
            return 1
        return 2

    def _mirror(self, f, i):
        n = self.fn[f][i]
        if self._fdim(f) == 1:
            j = self._index(n, self.fv[f][1 if i == 0 else 0])
            return 1 if j == 0 else 0
        return _ccw(self._index(n, self.fv[f][_ccw(i)]))

    def _adj(self, f0, i0, f1, i1):
        self.fn[f0][i0] = f1
        self.fn[f1][i1] = f0

    def _reorient(self, f):
        V, N = self.fv[f], self.fn[f]
        self.fv[f] = [V[1], V[0], V[2]]
        self.fn[f] = [N[1], N[0], N[2]]

    def _insert_dim_up(self, w, orient):
        v = self._create_vertex()
        self.dim += 1
        dim = self.dim
        if dim == -1:
            f1 = self._create_face(v)
            self.vface[v] = f1
        elif dim == 0:
            f1 = self.faces()[0]
            f2 = self._create_face(v)
            self._adj(f1, 0, f2, 0)
            self.vface[v] = f2
        else:
            faces_list = self.faces()
            to_delete = []
            for f in faces_list:
                V, N = self.fv[f], self.fn[f]
                g = self._create_face(V[0], V[1], V[2], N[0], N[1], N[2])
                self.fv[f][dim] = v
                self.fv[g][dim] = w
                self._adj(f, dim, g, dim)
                if w in self.fv[f]:
                    to_delete.append(g)
            for f in faces_list:
                g = self.fn[f][dim]
                for j in range(dim):
                    self.fn[g][j] = self.fn[self.fn[f][j]][dim]
            if dim == 1:
                if orient:
                    self._reorient(faces_list[0])
                    self._reorient(self.fn[faces_list[1]][1])
                else:
                    self._reorient(self.fn[faces_list[0]][1])
                    self._reorient(faces_list[1])
            else:
                for f in faces_list:
                    self._reorient(self.fn[f][2] if orient else f)
            for f in to_delete:
                j = 0 if self.fv[f][0] == w else 1
                f1 = self.fn[f][dim]
                i1 = self._mirror(f, dim)
                f2 = self.fn[f][j]
                i2 = self._mirror(f, j)
                self._adj(f1, i1, f2, i2)
                self._delete_face(f)
            self.vface[v] = faces_list[0]
        return v

    def _tds_insert_in_face(self, f):
        v = self._create_vertex()
        v0, v1, v2 = self.fv[f]
        n1, n2 = self.fn[f][1], self.fn[f][2]
        f1 = self._create_face(v0, v, v2, f, n1, -1)
        f2 = self._create_face(v0, v1, v, f, -1, n2)
        self._adj(f1, 2, f2, 1)
        if n1 != -1:
            self.fn[n1][self._mirror(f, 1)] = f1
        if n2 != -1:
            self.fn[n2][self._mirror(f, 2)] = f2
        self.fv[f][0] = v
        self.fn[f][1] = f1
        self.fn[f][2] = f2
        if self.vface[v0] == f:
            self.vface[v0] = f2
        self.vface[v] = f
        return v

    def _tds_insert_in_edge(self, f, i):
        if self.dim == 1:
            v = self._create_vertex()
            ff = self.fn[f][0]
            vv = self.fv[f][1]
            g = self._create_face(v, vv, -1, ff, f, -1)
            self.fv[f][1] = v
            self.fn[f][0] = g
            self.fn[ff][1] = g
            self.vface[v] = g
            self.vface[vv] = ff
            return v
        n = self.fn[f][i]
        ni = self._mirror(f, i)
        v = self._tds_insert_in_face(f)
        self._flip(n, ni)
        return v

    def _flip(self, f, i):
        n = self.fn[f][i]
        ni = self._mirror(f, i)
        v_cw = self.fv[f][_cw(i)]
        v_ccw = self.fv[f][_ccw(i)]
        tr = self.fn[f][_ccw(i)]
        tri = self._mirror(f, _ccw(i))
        bl = self.fn[n][_ccw(ni)]
        bli = self._mirror(n, _ccw(ni))
        self.fv[f][_cw(i)] = self.fv[n][ni]
        self.fv[n][_cw(ni)] = self.fv[f][i]
        self._adj(f, i, bl, bli)
        self._adj(f, _ccw(i), n, _ccw(ni))
        self._adj(n, ni, tr, tri)
        if self.vface[v_cw] == f:
            self.vface[v_cw] = n
        if self.vface[v_ccw] == n:
            self.vface[v_ccw] = f

    # --- Triangulation_2
    def is_inf(self, f):
        return self.inf in self.fv[f]

    def pt(self, v):
        return self.vpt[v]

    def _finite_vertex(self):
        return 1

    def _finite_edges(self):
        out = []
        if self.dim == 1:
            for f in self.faces():
                if self.fv[f][0] != self.inf and self.fv[f][1] != self.inf:
                    out.append(f)
        return out

    def locate(self, p, start=-1):
        if self.dim < 0:
            return -1, OUTSIDE_AFFINE_HULL, 4
        if self.dim == 0:
            q = self.pt(self.fv[self.vface[self._finite_vertex()]][0])
            if q[0] == p[0] and q[1] == p[1]:
                return -1, VERTEX, 4
            return -1, OUTSIDE_AFFINE_HULL, 4
        if self.dim == 1:
            return self._march_locate_1d(p)
        if start == -1:
            ff = self.vface[self.inf]
            start = self.fn[ff][self._index(ff, self.inf)]
        elif self.is_inf(start):
            start = self.fn[start][self._index(start, self.inf)]
        if self.filtering:
            start = self._inexact_locate(p, start)
            if self.is_inf(start):
                start = self.fn[start][self._index(start, self.inf)]
        return self._march_locate_2d(start, p)

    def _inexact_locate(self, t, c, n_of_turns=2500):
        def neg(p, q, r):
            return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]) < 0

        prev = -1
        first = True
        while True:
            if not n_of_turns:
                return c
            n_of_turns -= 1
            if self.is_inf(c):
                return c
            V = self.fv[c]
            p0, p1, p2 = self.pt(V[0]), self.pt(V[1]), self.pt(V[2])
            N = self.fn[c]
            if first:
                prev = c
                first = False
                if neg(p0, p1, t):
                    c = N[2]
                    continue
                if neg(p1, p2, t):
                    c = N[0]
                    continue
                if neg(p2, p0, t):
                    c = N[1]
                    continue
            elif N[0] == prev:
                prev = c
                if neg(p0, p1, t):
                    c = N[2]
                    continue
                if neg(p2, p0, t):
                    c = N[1]
                    continue
            elif N[1] == prev:
                prev = c
                if neg(p0, p1, t):
                    c = N[2]
                    continue
                if neg(p1, p2, t):
                    c = N[0]
                    continue
            else:
                prev = c
                if neg(p2, p0, t):
                    c = N[1]
                    continue
                if neg(p1, p2, t):
                    c = N[0]
                    continue
            return c

    def _march_locate_1d(self, t):
        ff = self.vface[self.inf]
        iv = self._index(ff, self.inf)
        f = self.fn[ff][iv]
        pqt = orientation(self.pt(self.fv[f][0]), self.pt(self.fv[f][1]), t)
        if pqt != 0:
            return -1, OUTSIDE_AFFINE_HULL, 4
        for side in range(2):
            if side:
                ff = self.fn[ff][1 - iv]
                iv = self._index(ff, self.inf)
                f = self.fn[ff][iv]
            i = 0 if self.fn[f][0] == ff else (1 if self.fn[f][1] == ff else 2)
            a = self.pt(self.fv[f][1 - i])
            if _collinear_between(t, a, self.pt(self.fv[f][i])):
                return ff, OUTSIDE_CONVEX_HULL, iv
            if t[0] == a[0] and t[1] == a[1]:
                return f, VERTEX, 1 - i
        for f in self._finite_edges():
            u, v = self.pt(self.fv[f][0]), self.pt(self.fv[f][1])
            if t[0] == v[0] and t[1] == v[1]:
                return f, VERTEX, 1
            if _collinear_between(u, t, v):
                return f, EDGE, 2
        raise AssertionError("march_locate_1D failed")

    def _march_locate_2d(self, c, t):
        rng = Rand48()
        prev = -1
        first = True
        while True:
            if self.is_inf(c):
                return c, OUTSIDE_CONVEX_HULL, self._index(c, self.inf)
            left_first = rng() % 2
            V = self.fv[c]
            N = self.fn[c]
            p0, p1, p2 = self.pt(V[0]), self.pt(V[1]), self.pt(V[2])
            if first:
                prev = c
                first = False
                o0 = orientation(p0, p1, t)
                if o0 < 0:
                    c = N[2]
                    continue
                o1 = orientation(p1, p2, t)
                if o1 < 0:
                    c = N[0]
                    continue
                o2 = orientation(p2, p0, t)
                if o2 < 0:
                    c = N[1]
                    continue
            elif left_first:
                if N[0] == prev:
                    prev = c
                    o0 = orientation(p0, p1, t)
                    if o0 < 0:
                        c = N[2]
                        continue
                    o2 = orientation(p2, p0, t)
                    if o2 < 0:
                        c = N[1]
                        continue
                    o1 = 1
                elif N[1] == prev:
                    prev = c
                    o1 = orientation(p1, p2, t)
                    if o1 < 0:
                        c = N[0]
                        continue
                    o0 = orientation(p0, p1, t)
                    if o0 < 0:
                        c = N[2]
                        continue
                    o2 = 1
                else:
                    prev = c
                    o2 = orientation(p2, p0, t)
                    if o2 < 0:
                        c = N[1]
                        continue
                    o1 = orientation(p1, p2, t)
                    if o1 < 0:
                        c = N[0]
                        continue
                    o0 = 1
            else:
                if N[0] == prev:
                    prev = c
                    o2 = orientation(p2, p0, t)
                    if o2 < 0:
                        c = N[1]
                        continue
                    o0 = orientation(p0, p1, t)
                    if o0 < 0:
                        c = N[2]
                        continue
                    o1 = 1
                elif N[1] == prev:
                    prev = c
                    o0 = orientation(p0, p1, t)
                    if o0 < 0:
                        c = N[2]
                        continue
                    o1 = orientation(p1, p2, t)
                    if o1 < 0:
                        c = N[0]
                        continue
                    o2 = 1
                else:
                    prev = c
                    o1 = orientation(p1, p2, t)
                    if o1 < 0:
                        c = N[0]
                        continue
                    o2 = orientation(p2, p0, t)
                    if o2 < 0:
                        c = N[1]
                        continue
                    o0 = 1
            s = (o0 == 0) + (o1 == 0) + (o2 == 0)
            if s == 0:
                return c, FACE, 4
            if s == 1:
                return c, EDGE, (2 if o0 == 0 else (0 if o1 == 0 else 1))
            return c, VERTEX, (2 if o0 != 0 else (0 if o1 != 0 else 1))

    def _fc_inc(self, f, v):
        return self.fn[f][_ccw(self._index(f, v))]

    def _fc_dec(self, f, v):
        return self.fn[f][_cw(self._index(f, v))]

    def _insert_outside_convex_hull_2(self, p, f):
        inf = self.inf
        ccwlist, cwlist = [], []
        fc = f
        while True:
            fc = self._fc_dec(fc, inf)
            li = self._index(fc, inf)
            if orientation(p, self.pt(self.fv[fc][_ccw(li)]), self.pt(self.fv[fc][_cw(li)])) > 0:
                ccwlist.append(fc)
            else:
                break
        fc = f
        while True:
            fc = self._fc_inc(fc, inf)
            li = self._index(fc, inf)
            if orientation(p, self.pt(self.fv[fc][_ccw(li)]), self.pt(self.fv[fc][_cw(li)])) > 0:
                cwlist.append(fc)
            else:
                break
        v = self._tds_insert_in_face(f)
        self.vpt[v] = p
        for fh in ccwlist:
            self._flip(fh, _ccw(self._index(fh, inf)))
        for fh in cwlist:
            self._flip(fh, _cw(self._index(fh, inf)))
        fc = self.vface[v]
        while not self.is_inf(fc):
            fc = self._fc_inc(fc, v)
        self.vface[inf] = fc
        return v

    def _tri_insert(self, p, lt, loc, li):
        n = self.nverts()
        if n == 0:
            v = self._insert_dim_up(-1, True)
        elif n == 1:
            if lt == VERTEX:
                return self._finite_vertex()
            v = self._insert_dim_up(self.inf, True)
        elif lt == FACE:
            v = self._tds_insert_in_face(loc)
        elif lt == EDGE:
            v = self._tds_insert_in_edge(loc, li)
        elif lt == OUTSIDE_CONVEX_HULL:
            if self.dim == 1:
                v = self._tds_insert_in_edge(loc, 2)
            else:
                v = self._insert_outside_convex_hull_2(p, loc)
        elif lt == OUTSIDE_AFFINE_HULL:
            conform = False
            if self.dim == 1:
                f = self._finite_edges()[0]
                conform = orientation(self.pt(self.fv[f][0]), self.pt(self.fv[f][1]), p) > 0
            v = self._insert_dim_up(self.inf, conform)
        else:
            return self.fv[loc][li]
        self.vpt[v] = p
        return v

    # --- Constrained_Delaunay_triangulation_2
    def _side_of_oriented_circle(self, f, pv):
        a, b, c = self.fv[f]
        P = self.vpt
        os_ = incircle(P[a], P[b], P[c], P[pv])
        if os_ != 0:
            return os_
        pts = sorted((a, b, c, pv), key=lambda v: P[v])
        for i in (3, 2, 1):
            q = pts[i]
            if q == pv:
                return -1
            if q == c:
                o = orientation(P[a], P[b], P[pv])
                if o != 0:
                    return o
            if q == b:
                o = orientation(P[a], P[pv], P[c])
                if o != 0:
                    return o
            if q == a:
                o = orientation(P[pv], P[b], P[c])
                if o != 0:
                    return o
        return -1

    def _is_flipable(self, f, i):
        ni = self.fn[f][i]
        if self.is_inf(f) or self.is_inf(ni):
            return False
        return self._side_of_oriented_circle(ni, self.fv[f][i]) > 0

    def _propagating_flip(self, f, i, depth=0):
        if not self._is_flipable(f, i):
            return
        if depth == 100:
            self._non_recursive_propagating_flip(f, i)
            return
        ni = self.fn[f][i]
        self._flip(f, i)
        self._propagating_flip(f, i, depth + 1)
        i = self._index(ni, self.fv[f][i])
        self._propagating_flip(ni, i, depth + 1)

    def _non_recursive_propagating_flip(self, f, i):
        vp = self.fv[f][i]
        edges = [(f, i)]
        while edges:
            f, i = edges[-1]
            ni = self.fn[f][i]
            self._flip(f, i)
            if not self._is_flipable(f, i):
                edges.pop()
            i = self._index(ni, vp)
            if self._is_flipable(ni, i):
                edges.append((ni, i))

    def _flip_around(self, va):
        if self.dim <= 1:
            return
        f = self.vface[va]
        start = f
        while True:
            i = self._index(f, va)
            nxt = self.fn[f][_ccw(i)]
            self._propagating_flip(f, i)
            f = nxt
            if nxt == start:
                break

    def insert_known(self, p, lt, loc, li):
        v = self._tri_insert(p, lt, loc, li)
        self._flip_around(v)
        return v

    def insert(self, p, start=-1):
        loc, lt, li = self.locate(p, start)
        return self.insert_known(p, lt, loc, li)


class _Hierarchy:
    MAXLEVEL = 5
    MINSIZE = 20

    def __init__(self, filtering=False):
        self.h = [_CDT(filtering) for _ in range(self.MAXLEVEL)]
        self.random = Rand48()
        p = 1.0 / 30
        self._log_1mp = math.log(1 - (1 - p))

    def random_level(self):
        x = 1.0 - self.random() * (1.0 / 2147483648.0)
        die = int(math.floor(math.log(x) / self._log_1mp)) + 1
        return min(die, self.MAXLEVEL) - 1

    def locate_in_all(self, p, loc=-1):
        h = self.h
        level = self.MAXLEVEL
        while True:
            level -= 1
            if not (h[level].nverts() < self.MINSIZE or h[level].dim < 2):
                break
            if not level:
                break
        if level > 0 and h[level].dim < 2:
            level -= 1
        pos = [-1] * self.MAXLEVEL
        position = -1
        while level > 0:
            T = h[level]
            position, _, _ = T.locate(p, position)
            pos[level] = position
            V = T.fv[position]
            if V[0] == T.inf:
                nearest = V[1]
            elif V[1] == T.inf:
                nearest = V[0]
            elif _closer(p, T.pt(V[0]), T.pt(V[1])):
                nearest = V[0]
            else:
                nearest = V[1]
            if T.dim == 2 and V[2] != T.inf:
                if _closer(p, T.pt(V[2]), T.pt(nearest)):
                    nearest = V[2]
            nearest = T.down[nearest]
            level -= 1
            position = h[level].vface[nearest]
        f, lt, li = h[0].locate(p, position if loc == -1 else loc)
        pos[0] = f
        return pos, lt, li

    def insert(self, p):
        pos, lt, li = self.locate_in_all(p)
        loc = pos[0]
        vertex_level = self.random_level()
        v = self.h[0].insert_known(p, lt, loc, li)
        first = prev = v
        if vertex_level > 0:
            pos, _, _ = self.locate_in_all(p, loc)
            for level in range(1, vertex_level + 1):
                v = self.h[level].insert(p, pos[level])
                self.h[level].down[v] = prev
                self.h[level - 1].up[prev] = v
                prev = v
        return first


def delaunay(x, y, filtering=False):
    """MATLAB delaunay(x, y): (ntri, 3) int64, 1-based, MATLAB row order and rotation."""
    x = np.asarray(x, dtype=float).ravel(order="F")
    y = np.asarray(y, dtype=float).ravel(order="F")
    seen = {}
    pts = []
    for k in range(x.size):
        key = (float(x[k]), float(y[k]))
        if key not in seen:
            seen[key] = k
            pts.append(key)
    order = spatial_sort(pts)
    H = _Hierarchy(filtering)
    T = H.h[0]
    for p in order:
        v = H.insert(p)
        T.info[v] = seen[p]
    if T.dim < 2:
        return np.zeros((0, 3), dtype=np.int64)
    rows = [[T.info[v] for v in T.fv[f]] for f in T.faces() if not T.is_inf(f)]
    return np.array(rows, dtype=np.int64).reshape(-1, 3) + 1
