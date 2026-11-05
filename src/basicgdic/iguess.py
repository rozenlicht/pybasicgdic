"""Section 4 (initial guess) callbacks of basicgdic.m."""

from __future__ import annotations

import numpy as np

from .imageops import image_blur, improcess_transform
from .mlcompat import inpolygon, interp1_linear_extrap, mlinspace, mround
from .status import appendinfo, appendstatus


def refine_linear(V):
    """interp2(V, 1, 'linear'): insert one point between all samples."""
    V = np.asarray(V, float)
    n, m = V.shape
    xi = np.arange(1, m + 0.5, 0.5) if m > 1 else np.array([1.0])
    yi = np.arange(1, n + 0.5, 0.5) if n > 1 else np.array([1.0])
    from .mlcompat import interp2_linear

    XI, YI = np.meshgrid(xi, yi)
    return interp2_linear(np.arange(1, m + 1.0), np.arange(1, n + 1.0), V, XI, YI, np.nan)


def ccf_peak(f, g, updated):
    """Shared FFT cross-correlation of iguessaddauto/iguessframeauto."""
    n, m = g.shape
    if updated:
        ux = np.arange(1, m + 0.25, 0.5)
        uy = np.arange(1, n + 0.25, 0.5)
    else:
        ux = np.arange(1, m + 1, dtype=float)
        uy = np.arange(1, n + 1, dtype=float)
    ux = ux - ux[ux.size // 2]
    uy = uy - uy[uy.size // 2]
    Ux, Uy = np.meshgrid(ux, uy)
    Ux = np.fft.ifftshift(Ux)
    Uy = np.fft.ifftshift(Uy)
    if updated:
        f = refine_linear(f)
        g = refine_linear(g)
    return f, g, Ux, Uy


def _maxreal(ccf):
    c = ccf.ravel(order="F")
    I = int(np.argmax(c))
    return c[I], I


def _sel(v, lo, hi):
    return (v >= lo) & (v <= hi)


class IguessMixin:
    def _iguess_images(self, key_first="imageproc"):
        files = self.D["files"]
        if any("imageproc" in f for f in files):
            return [f.get("imageproc") for f in files]
        return [f["image"] for f in files]

    def iguessimprocess(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] Image processing started")
        self.busy(True)
        Rblur = float(self.get("iguessblur", "String"))
        gradtype = self.popup_string("iguessimprocesstype")
        N = len(D["files"])
        for k in range(N):
            self.waitbar((k + 1) / N, f"processing images ({k + 1}/{N})")
            Im = D["files"][k]["image"]
            if Rblur > 0.3:
                Im = image_blur(Im, Rblur)
            D["files"][k]["imageproc"] = improcess_transform(Im, gradtype)
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] Image processing done")
        self.busy(False)
        self.waitbar(None, None)
        self.notify("iguess")

    def _iguess_state(self):
        D = self.D
        if "iguess" in D:
            ig = dict(D["iguess"])
            Nig = int(np.size(ig["x"]))
        else:
            ig = {"x": np.zeros((0, 1)), "y": np.zeros((0, 1)), "ux": np.zeros((0, 0)), "uy": np.zeros((0, 0)), "cc": np.zeros((0, 0))}
            Nig = 0
        for k in ("x", "y"):
            ig[k] = np.asarray(ig[k], float).reshape(-1, 1) if np.size(ig[k]) else np.zeros((0, 1))
        for k in ("ux", "uy", "cc"):
            if k in ig:
                v = np.asarray(ig[k], float)
                if v.size == 0:
                    ig[k] = np.zeros((0, 0))
                elif v.ndim != 2:
                    ig[k] = v.reshape(np.size(ig["x"]), -1)
                else:
                    ig[k] = v.copy()
        return ig, Nig

    @staticmethod
    def _assign(A, i, j, v):
        """MATLAB A(i,j) = v with automatic growth (0-based i, j)."""
        r = max(A.shape[0], i + 1)
        c = max(A.shape[1] if A.ndim == 2 else 0, j + 1)
        if r != A.shape[0] or c != A.shape[1]:
            B = np.zeros((r, c))
            B[: A.shape[0], : A.shape[1]] = A
            A = B
        A[i, j] = v
        return A

    def iguessaddauto(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        Img = self._iguess_images()
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] Auto initial guess routine started")
        N = len(D["files"])
        n, m = [int(v) for v in D["files"][0]["size"][:2]]
        x = np.arange(1, m + 1, dtype=float)
        y = np.arange(1, n + 1, dtype=float)
        ig, Nig = self._iguess_state()
        ini = D["gui"]["ini"]
        defs = [ini[k]["value"] for k in ("iguesssubsetsize", "iguesssearchsize", "iguesssubsetrows", "iguesssubsetcols", "iguessupdated")]
        self.busy(True)
        answer = self.dialogs.inputdlg(["Subset Size", "Search Size", "Subset Rows", "Subset Cols", "Updated"], "Automatic initial guess options", 1, defs)
        if not answer:
            self.busy(False)
            return
        from .session import _eval_num

        Lzoi = _eval_num(answer[0])
        Lsearch = _eval_num(answer[1])
        Nrows = _eval_num(answer[2])
        Ncols = _eval_num(answer[3])
        updated = bool(_eval_num(answer[4]))
        for k, key in enumerate(("iguesssubsetsize", "iguesssearchsize", "iguesssubsetrows", "iguesssubsetcols", "iguessupdated")):
            ini[key]["value"] = answer[k]
        if "box" in ig:
            b = ig["box"]
            rect = np.array([[b[0], b[2]], [b[1], b[3]]])
        elif "roi" in D:
            r = D["roi"]
            rect = np.array([[r[0], r[2]], [r[1], r[3]]])
        else:
            rect = np.array([0.1 * m, 0.1 * n, 0.8 * m, 0.8 * n])
        self.dialogs.set_hint("position the rectangle, confirm with a doubleclick")
        try:
            position, _ = self.dialogs.selectarea(rect, "rect")
        finally:
            self.dialogs.clear_hint()
        position = np.asarray(position, float)
        box = np.array([position[:, 0].min(), position[:, 0].max(), position[:, 1].min(), position[:, 1].max()])
        ig["box"] = box
        if Lzoi < 10:
            Lzoi = 10
        if Lsearch < mround(1.1 * Lzoi):
            Lsearch = float(mround(1.1 * Lzoi))
        Nrows = max(Nrows, 1)
        Ncols = max(Ncols, 1)
        Nzoi = int(Ncols * Nrows)
        boxedge = min(ini["iguessboxedge"]["value"], 0.1 * Lzoi)
        if Nzoi == 1:
            xc = np.array([np.mean(box[[0, 1]])])
            yc = np.array([np.mean(box[[2, 3]])])
        elif Nrows == 1:
            xc = mlinspace(box[0] + boxedge, box[1] - boxedge, Ncols)
            yc = np.array([np.mean(box[[2, 3]])])
        elif Ncols == 1:
            xc = np.array([np.mean(box[[0, 1]])])
            yc = mlinspace(box[2] + boxedge, box[3] - boxedge, Nrows)
        else:
            xc = mlinspace(box[0] + boxedge, box[1] - boxedge, Ncols)
            yc = mlinspace(box[2] + boxedge, box[3] - boxedge, Nrows)
        Xc, Yc = np.meshgrid(xc, yc)
        Xc = Xc.ravel(order="F")
        Yc = Yc.ravel(order="F")
        zoiX = np.column_stack([Xc - 0.5 * Lzoi, Xc + 0.5 * Lzoi, Xc + 0.5 * Lzoi, Xc - 0.5 * Lzoi])
        zoiY = np.column_stack([Yc - 0.5 * Lzoi, Yc - 0.5 * Lzoi, Yc + 0.5 * Lzoi, Yc + 0.5 * Lzoi])
        searchX = np.column_stack([Xc - 0.5 * Lsearch, Xc + 0.5 * Lsearch, Xc + 0.5 * Lsearch, Xc - 0.5 * Lsearch])
        searchY = np.column_stack([Yc - 0.5 * Lsearch, Yc - 0.5 * Lsearch, Yc + 0.5 * Lsearch, Yc + 0.5 * Lsearch])
        ig["subset"] = {"X": zoiX.T.copy(), "Y": zoiY.T.copy()}
        if "cc" not in ig:
            ig["cc"] = np.zeros((0, 0))
        for idx in range(1, N + 1):
            self.waitbar(idx / N, f"correlating increment ({idx}/{N})")
            for kz in range(Nzoi):
                row = Nig + kz
                if idx == 1:
                    ig["x"] = self._assign(ig["x"], row, 0, Xc[kz])
                    ig["y"] = self._assign(ig["y"], row, 0, Yc[kz])
                    ig["ux"] = self._assign(ig["ux"], row, 0, 0.0)
                    ig["uy"] = self._assign(ig["uy"], row, 0, 0.0)
                    continue
                Ima = np.nonzero(_sel(x, searchX[kz, 0], searchX[kz, 1]))[0]
                Ina = np.nonzero(_sel(y, searchY[kz, 1], searchY[kz, 2]))[0]
                xg = x[Ima]
                yg = y[Ina]
                g = np.asarray(Img[idx - 1], float)[np.ix_(Ina, Ima)]
                gn, gm = g.shape
                ref = Img[idx - 2] if updated else Img[0]
                f = np.asarray(ref, float)[np.ix_(_sel(y, zoiY[kz, 1], zoiY[kz, 2]), _sel(x, zoiX[kz, 0], zoiX[kz, 1]))]
                ff = (f - np.mean(f)) / np.std(f, ddof=1)
                g = (g - np.mean(g)) / np.std(g, ddof=1)
                f = np.zeros((gn, gm))
                f[np.ix_(_sel(yg, zoiY[kz, 1], zoiY[kz, 2]), _sel(xg, zoiX[kz, 0], zoiX[kz, 1]))] = ff
                f, g, Ux, Uy = ccf_peak(f, g, updated)
                scale = np.sqrt(np.sum(f ** 2) * np.sum(g ** 2))
                ccf = np.real(np.fft.ifft2(np.conj(np.fft.fft2(f)) * np.fft.fft2(g))) / scale
                cc, I = _maxreal(ccf)
                dux = Ux.ravel(order="F")[I]
                duy = Uy.ravel(order="F")[I]
                if updated:
                    zoiX[kz] += dux
                    zoiY[kz] += duy
                    searchX[kz] += dux
                    searchY[kz] += duy
                    ig["ux"] = self._assign(ig["ux"], row, idx - 1, ig["ux"][row, idx - 2] + dux)
                    ig["uy"] = self._assign(ig["uy"], row, idx - 1, ig["uy"][row, idx - 2] + duy)
                else:
                    ig["ux"] = self._assign(ig["ux"], row, idx - 1, dux)
                    ig["uy"] = self._assign(ig["uy"], row, idx - 1, duy)
                ig["cc"] = self._assign(ig["cc"], row, idx - 1, cc)
            D["iguess"] = ig
            self.set("iguessid", "String", str(idx))
            self.set("iguessslider", "Value", idx)
            self.notify("iguess")
        Lreject = ini["iguessreject"]["value"] * Lsearch
        UX = ig["ux"][-Nzoi:, :]
        UY = ig["uy"][-Nzoi:, :]
        if updated:
            failx = np.sum(np.abs(np.diff(UX, axis=1)) > Lreject, axis=1)
            faily = np.sum(np.abs(np.diff(UY, axis=1)) > Lreject, axis=1)
        else:
            failx = np.sum(np.abs(UX) > Lreject, axis=1)
            faily = np.sum(np.abs(UY) > Lreject, axis=1)
        I = np.nonzero((failx > 0) | (faily > 0))[0]
        keep = np.setdiff1d(np.arange(ig["x"].shape[0]), Nig + I)
        for key in ("x", "y", "ux", "uy"):
            ig[key] = ig[key][keep]
        D["iguess"] = ig
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "Niguess", "val": ig["x"].shape[0]}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] Auto initial guess routine done")
        self.busy(False)
        self.waitbar(None, None)
        self.notify("iguess")

    def iguessaddmanual(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        ImgA = [f["image"] for f in D["files"]]
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] Manual initial guess routine started")
        N = len(ImgA)
        n, m = ImgA[0].shape
        ig, Nig = self._iguess_state()
        self.busy(True)
        zoomselect = self.get("iguesszoomselect", "Value")
        refx = refy = None
        defx, defy, defk = [], [], []
        for k in range(1, N + 1):
            self.set("iguessid", "String", str(k))
            self.set("iguessslider", "Value", k)
            self.notify(("iguess_manual", k))
            if zoomselect and k == 1:
                self.dialogs.set_hint("Select zoom area (i.e. a material point)")
                try:
                    self.dialogs.ginput(1)
                finally:
                    self.dialogs.clear_hint()
            self.dialogs.set_hint("Select material point")
            try:
                if k == 1:
                    pt = self.dialogs.ginput(1)
                    refx, refy = float(pt[0, 0]), float(pt[0, 1])
                    defx = [refx]
                    defy = [refy]
                    defk = [1.0]
                else:
                    pt = self.dialogs.ginput(1)
                    but = pt[0, 2] if pt.shape[1] > 2 else 1
                    if but == 3:
                        defx.append(np.nan)
                        defy.append(np.nan)
                        defk.append(np.nan)
                    else:
                        defx.append(float(pt[0, 0]))
                        defy.append(float(pt[0, 1]))
                        defk.append(float(k))
            finally:
                self.dialogs.clear_hint()
        defx = np.array(defx)
        defy = np.array(defy)
        defk = np.array(defk)
        ux = defx[~np.isnan(defx)] - refx
        uy = defy[~np.isnan(defy)] - refy
        kk = defk[~np.isnan(defk)]
        if np.all(ux < N):
            i = np.arange(1, N + 1, dtype=float)
            ux = interp1_linear_extrap(kk, ux, i)
            uy = interp1_linear_extrap(kk, uy, i)
        ig["x"] = self._assign(ig["x"], Nig, 0, refx)
        ig["y"] = self._assign(ig["y"], Nig, 0, refy)
        for key, vals in (("ux", ux), ("uy", uy)):
            A = ig[key]
            for j, v in enumerate(np.ravel(vals)):
                A = self._assign(A, Nig, j, v)
            ig[key] = A
        D["iguess"] = ig
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "Niguess", "val": ig["x"].shape[0]}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] Manual initial guess routine done")
        self.notify("iguess")
        self.busy(False)

    def iguessframezero(self):
        D = self.D
        if "iguess" not in D:
            self.msgdlg(["This action requires an initial guess for all frames,", "create one by pressing <Add auto> or <Add manual>"])
            return
        if np.size(D["iguess"]["x"]) == 0:
            return
        idx = int(float(self.get("iguessid", "String")))
        ig, _ = self._iguess_state()
        for key in ("ux", "uy"):
            A = ig[key]
            for r in range(A.shape[0]):
                A = self._assign(A, r, idx - 1, 0.0)
            ig[key] = A
        D["iguess"] = ig
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[4] Initial guess set to zero for frame {idx}")
        self.notify("iguess")

    def iguessframeauto(self):
        D = self.D
        if not D.get("files"):
            self.msgdlg(["This action requires loaded images,", "load images in section 1"])
            return
        if "iguess" not in D:
            self.msgdlg(["This action requires an initial guess for some frames,", "create one by pressing <Add auto> or <Add manual>"])
            return
        if np.size(D["iguess"]["x"]) == 0:
            return
        ig, _ = self._iguess_state()
        idx = int(float(self.get("iguessid", "String")))
        if idx == 1:
            return
        Img = self._iguess_images()
        self.busy(True)
        n, m = np.shape(Img[0])
        x = np.arange(1, m + 1, dtype=float)
        y = np.arange(1, n + 1, dtype=float)
        ini = D["gui"]["ini"]
        defs = [ini[k]["value"] for k in ("iguesssubsetsize", "iguesssearchsize", "iguessupdated")]
        answer = self.dialogs.inputdlg(["Subset Size", "Search Size", "Updated"], "Automatic initial guess options", 1, defs)
        if not answer:
            self.busy(False)
            return
        from .session import _eval_num

        Lzoi = _eval_num(answer[0])
        Lsearch = _eval_num(answer[1])
        updated = bool(_eval_num(answer[2]))
        ini["iguesssubsetsize"]["value"] = answer[0]
        ini["iguesssearchsize"]["value"] = answer[1]
        ini["iguessupdated"]["value"] = answer[2]
        Xc = ig["x"].ravel()
        Yc = ig["y"].ravel()
        Nzoi = Xc.size
        zoiX = np.column_stack([Xc - 0.5 * Lzoi, Xc + 0.5 * Lzoi, Xc + 0.5 * Lzoi, Xc - 0.5 * Lzoi])
        zoiY = np.column_stack([Yc - 0.5 * Lzoi, Yc - 0.5 * Lzoi, Yc + 0.5 * Lzoi, Yc + 0.5 * Lzoi])
        searchX = np.column_stack([Xc - 0.5 * Lsearch, Xc + 0.5 * Lsearch, Xc + 0.5 * Lsearch, Xc - 0.5 * Lsearch])
        searchY = np.column_stack([Yc - 0.5 * Lsearch, Yc - 0.5 * Lsearch, Yc + 0.5 * Lsearch, Yc + 0.5 * Lsearch])
        if "cc" not in ig:
            ig["cc"] = np.zeros((0, 0))
        for kz in range(Nzoi):
            Ima = np.nonzero(_sel(x, searchX[kz, 0], searchX[kz, 1]))[0]
            Ina = np.nonzero(_sel(y, searchY[kz, 1], searchY[kz, 2]))[0]
            xg = x[Ima]
            yg = y[Ina]
            g = np.asarray(Img[idx - 1], float)[np.ix_(Ina, Ima)]
            gn, gm = g.shape
            f = np.zeros((gn, gm))
            ref = Img[idx - 2] if updated else Img[0]
            f[np.ix_(_sel(yg, zoiY[kz, 1], zoiY[kz, 2]), _sel(xg, zoiX[kz, 0], zoiX[kz, 1]))] = np.asarray(ref, float)[
                np.ix_(_sel(y, zoiY[kz, 1], zoiY[kz, 2]), _sel(x, zoiX[kz, 0], zoiX[kz, 1]))
            ]
            f, g, Ux, Uy = ccf_peak(f, g, updated)
            fbar = f - np.mean(f)
            gbar = g - np.mean(g)
            scale = np.sqrt(np.sum(fbar ** 2) * np.sum(gbar ** 2))
            ccf = np.real(np.fft.ifft2(np.conj(np.fft.fft2(fbar)) * np.fft.fft2(gbar))) / scale
            cc, I = _maxreal(ccf)
            dux = Ux.ravel(order="F")[I]
            duy = Uy.ravel(order="F")[I]
            if updated:
                ig["ux"] = self._assign(ig["ux"], kz, idx - 1, ig["ux"][kz, idx - 2] + dux)
                ig["uy"] = self._assign(ig["uy"], kz, idx - 1, ig["uy"][kz, idx - 2] + duy)
            else:
                ig["ux"] = self._assign(ig["ux"], kz, idx - 1, dux)
                ig["uy"] = self._assign(ig["uy"], kz, idx - 1, duy)
            ig["cc"] = self._assign(ig["cc"], kz, idx - 1, cc)
        D["iguess"] = ig
        Lreject = ini["iguessreject"]["value"] * Lsearch
        UX = ig["ux"][-Nzoi:, :]
        UY = ig["uy"][-Nzoi:, :]
        if updated:
            failx = np.sum(np.abs(np.diff(UX, axis=1)) > Lreject, axis=1)
            faily = np.sum(np.abs(np.diff(UY, axis=1)) > Lreject, axis=1)
        else:
            failx = np.sum(np.abs(UX) > Lreject, axis=1)
            faily = np.sum(np.abs(UY) > Lreject, axis=1)
        I = np.nonzero((failx > 0) | (faily > 0))[0]
        keep = np.setdiff1d(np.arange(ig["x"].shape[0]), I)
        for key in ("x", "y", "ux", "uy"):
            ig[key] = ig[key][keep]
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[4] Auto initial guess performed for frame {idx}")
        self.notify("iguess")
        self.busy(False)

    def iguessframeint(self):
        D = self.D
        if "iguess" not in D:
            self.msgdlg(["This action requires an initial guess for all frames,", "create one by pressing <Add auto> or <Add manual>"])
            return
        if np.size(D["iguess"]["x"]) == 0:
            return
        ig, _ = self._iguess_state()
        idx = int(float(self.get("iguessid", "String")))
        if idx == 1:
            return
        ux = ig["ux"]
        uy = ig["uy"]
        N, Nid = ux.shape
        ti = np.arange(1, Nid + 1, dtype=float)
        t = np.delete(ti, idx - 1)
        ux = np.delete(ux, idx - 1, axis=1)
        uy = np.delete(uy, idx - 1, axis=1)
        uxi = np.vstack([interp1_linear_extrap(t, ux[k], ti) for k in range(N)])
        uyi = np.vstack([interp1_linear_extrap(t, uy[k], ti) for k in range(N)])
        ig["ux"] = uxi
        ig["uy"] = uyi
        D["iguess"] = ig
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[4] Initial guess for frame {idx} interpolated from other frames")
        self.notify("iguess")

    def _iguess_keep(self, keep, stat):
        D = self.D
        ig, _ = self._iguess_state()
        for key in ("x", "y", "ux", "uy"):
            ig[key] = ig[key][keep]
        D["iguess"] = ig
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "Niguess", "val": ig["x"].shape[0]}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], stat)
        if ig["x"].size == 0:
            del D["iguess"]
        self.notify("iguess")

    def iguessdelone(self):
        D = self.D
        if "iguess" not in D:
            self.msgdlg(["This action requires an initial guess,", "create an initial guess in section 4"])
            return
        if np.size(D["iguess"]["x"]) == 0:
            return
        self.busy(True)
        x = np.asarray(D["iguess"]["x"], float).ravel()
        y = np.asarray(D["iguess"]["y"], float).ravel()
        self.dialogs.set_hint("Select material point")
        try:
            pt = self.dialogs.ginput(1)
        finally:
            self.dialogs.clear_hint()
        R = np.sqrt((x - pt[0, 0]) ** 2 + (y - pt[0, 1]) ** 2)
        dele = int(np.argsort(R, kind="stable")[0])
        keep = np.setdiff1d(np.arange(x.size), [dele])
        self._iguess_keep(keep, "[4] One initial guess point deleted")
        self.busy(False)

    def iguessdelbox(self):
        D = self.D
        if "iguess" not in D:
            self.msgdlg(["This action requires an initial guess,", "set the initial guess in section 4"])
            return
        if np.size(D["iguess"]["x"]) == 0:
            return
        self.busy(True)
        x = np.asarray(D["iguess"]["x"], float).ravel()
        y = np.asarray(D["iguess"]["y"], float).ravel()
        n, m = [int(v) for v in D["files"][0]["size"][:2]]
        r = np.array([[0.2 * m, 0.2 * n], [0.4 * m, 0.4 * n]])
        A = np.array([[r[0, 0], r[0, 1]], [r[1, 0], r[0, 1]], [r[1, 0], r[1, 1]], [r[0, 0], r[1, 1]], [r[0, 0], r[0, 1]]])
        self.dialogs.set_hint("position the rectangle, confirm with a doubleclick")
        try:
            A, _ = self.dialogs.selectarea(A, "Polyline")
        finally:
            self.dialogs.clear_hint()
        A = np.asarray(A, float)
        dele = np.nonzero(inpolygon(x, y, A[:, 0], A[:, 1])[0])[0]
        keep = np.setdiff1d(np.arange(x.size), dele)
        self._iguess_keep(keep, f"[4] {dele.size} initial guess points deleted")
        self.busy(False)

    def iguessdelall(self):
        D = self.D
        if "iguess" not in D:
            self.msgdlg(["This action requires an initial guess,", "set the initial guess in section 4"])
            return
        del D["iguess"]
        D["gui"]["info"] = appendinfo(D["gui"]["info"], [{"str": "Niguess", "val": 0}])
        D["gui"]["stat"] = appendstatus(D["gui"]["stat"], "[4] All initial guess point deleted")
        self.notify("iguess")
