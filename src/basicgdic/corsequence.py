"""Port of lib_bgdic/corsequence.m (increment and coarse-grain loops)."""

from __future__ import annotations

import os

import numpy as np

from .basis import phibuild
from .correlate import correlate
from .guess import piguess, pprev
from .imageops import coarsegrain, improcessblur, improcessgradient, maskimage
from .mlcompat import SplineInterp2, colvec, interp2_linear, mround
from .status import appendinfo, appendstatus

CGSTR = ["prepA", "prepB", "prepC", "final"]
IGUESS_SPAN_NOTE = (
    "The guess does not span this basis, so that polynomial is only a smooth start. "
    "The correlation still runs."
)


def _num(s):
    try:
        return float(str(s).strip())
    except ValueError:
        return float("nan")


def read_cg_options(ctx):
    CG = []
    for k, name in enumerate(CGSTR):
        cg = {}
        cg["use"] = ctx.get(name + "on", "Value") if k < 3 else 1
        cg["blur"] = _num(ctx.get(name + "blur", "String"))
        cg["cglevel"] = _num(ctx.get(name + "level", "String"))
        cg["improcess"] = ctx.get(name + "improcess", "Value")
        cg["basis"] = int(ctx.get(name + "basis", "Value"))
        cg["convcrit"] = _num(ctx.get(name + "convcrit", "String"))
        cg["maxit"] = _num(ctx.get(name + "maxit", "String"))
        cg["gradient"] = int(ctx.get(name + "gradient", "Value"))
        cg["tikhpar1"] = _num(ctx.get(name + "tikhpar1", "String"))
        cg["tikhpar2"] = _num(ctx.get(name + "tikhpar2", "String"))
        cg["tikhsteps"] = _num(ctx.get(name + "tikhsteps", "String"))
        CG.append(cg)
    return CG


def _has(d, key):
    return isinstance(d, dict) and key in d and d[key] is not None and np.size(d[key]) > 0


def corsequence(ctx):
    D = ctx.D
    headless = "outputfile" in D
    if not D.get("files"):
        ctx.msgdlg(["This action requires loaded images,", "load images in section 1"])
        return
    img = [f["image"] for f in D["files"]]
    if "roi" not in D or D["roi"] is None:
        if headless:
            ctx.headless("ERROR: no ROI defined, check the input file")
            return
        ctx.msgdlg(["This action requires a defined ROI,", "set the ROI in section 3"])
        return
    roi = np.asarray(D["roi"], float).ravel()
    if not D.get("basis"):
        if headless:
            ctx.headless("ERROR: no basis defined, check the input file")
            return
        ctx.msgdlg(["This action requires a defined basis,", "set the basis in section 5"])
        return
    basis = D["basis"]

    CG = read_cg_options(ctx)
    dimensions = int(ctx.get("dicdimensions", "Value")) + 1
    relaxation = int(ctx.get("dicrelaxation", "Value")) - 1
    relbasis = int(ctx.get("dicrelbasis", "Value"))
    lagrange = _num(ctx.get("diclagrange", "String"))
    convparam = int(ctx.get("dicconvparam", "Value"))
    bestit = int(ctx.get("dicbestit", "Value"))
    maxdiv = _num(ctx.get("dicmaxdiv", "String"))
    inciguess = int(ctx.get("dicinciguess", "Value"))
    autosave = int(ctx.get("dicautosave", "Value")) - 1
    memsave = int(ctx.get("dicmemsave", "Value")) - 1
    precision = int(ctx.get("dicprecision", "Value"))
    liveview = int(ctx.get("corliveview", "Value")) - 1
    ini = D["gui"]["ini"]
    basedir = ini["basedir"]["value"]

    done = 0
    for k in range(4):
        if CG[k]["use"] and CG[k]["basis"] <= len(basis) and basis[CG[k]["basis"] - 1].get("type"):
            done += 1
        elif not CG[k]["use"]:
            done += 1
    if done != 4:
        if headless:
            ctx.headless("ERROR: not all basis sets defined, check the input file")
            return
        ctx.msgdlg(["This action requires a defined basis for each cg step,", "set the basis in section 5"])
        return

    basislst = [b.get("name") for b in basis]
    gui = D["gui"]
    gui["stat"] = appendstatus(gui["stat"], "rule")
    gui["stat"] = appendstatus(gui["stat"], "[7] Correlation sequence started")
    gui["stat"] = appendstatus(gui["stat"], "rule")
    if headless:
        ctx.headless("rule")
        ctx.headless("[7] Correlation sequence started")
        ctx.headless("rule")

    cor = D.get("cor") or [{"inc": 1}]
    ctx.set("corstatus", "String", [""])

    autosavefile = None
    if autosave:
        if ini["autosavefile"]["value"]:
            autosavefile = ini["autosavefile"]["value"]
            if not (autosavefile[0] == "/" or autosavefile[1:2] == ":"):
                autosavefile = os.path.join(basedir, autosavefile)
            if headless:
                ctx.headless(f"autosaving each increment to {autosavefile}")
        elif headless:
            autosavefile = D["outputfile"]
            ctx.headless(f"autosaving each increment to {autosavefile}")
        else:
            res = ctx.uiputfile(os.path.join(basedir, "autosave.mat"), "autosave file name")
            if not res:
                return
            autosavefile = os.path.join(res[1], res[0])
            ini["basedir"]["value"] = res[1]
        ctx.autosave_init(autosavefile)

    free = ctx.freemem()
    minsps = 2 ** min(c["cglevel"] for c in CG)
    npx = (roi[1] - roi[0]) * (roi[3] - roi[2])
    ndof = 0
    for k in range(4):
        if CG[k]["use"]:
            ndof = max(ndof, int(basis[CG[k]["basis"] - 1]["Nphi"]))
    byte = 4 if precision == 1 else 8
    precisionstr = "single" if precision == 1 else "double"
    if memsave == 0:
        est = (1 / minsps) * npx * ndof * 3 * byte
    elif memsave == 1:
        est = (1 / minsps) * npx * ndof * byte
    else:
        est = (1 / minsps) * npx * byte
    est = est * 2
    gui["stat"] = appendstatus(gui["stat"], f"Current free memory {_g(mround(free * 1e-6))} Mb")
    gui["stat"] = appendstatus(gui["stat"], f"Estimated required memory {_g(mround(est * 1e-6))} Mb")
    if headless:
        ctx.headless(f"Current free memory {_g(mround(free * 1e-6))} Mb")
        ctx.headless(f"Estimated required memory {_g(mround(est * 1e-6))} Mb")
    gui["info"] = appendinfo(
        gui.get("info"),
        [{"str": "mem free (Mb)", "val": mround(free * 1e-6)}, {"str": "mem est (Mb)", "val": mround(est * 1e-6)}],
    )
    if est > free:
        qstr = [
            "possible memory overflow detected",
            "",
            f"free memory: {_g(mround(free * 1e-6))} Mb",
            f"estimated required memory: {_g(mround(est * 1e-6))} Mb",
            "",
            "Continue anyway?",
        ]
        if headless:
            ctx.headless("WARNING: " + qstr[0])
            ctx.headless("WARNING: " + qstr[1])
            ctx.headless("WARNING: " + qstr[2])
            return
        choice = ctx.questdlg(qstr, "possible memory overflow", "Yes", "No", "No")
        if choice != "Yes":
            gui["stat"] = appendstatus(gui["stat"], "Aborted")
            return

    phi12 = [None] * 4
    phi34 = [None] * 4
    Ndims = [None] * 4
    convergecheck = []
    dic = {"converged": 0}
    Ninc = len(img) - 1
    Ncg = 4
    if len(cor) < Ninc:
        while len(cor) < Ninc - 1:
            cor.append({})
        cor.append({"inc": Ninc})
    elif len(cor) > Ninc:
        cor = cor[:Ninc]
    if Ninc == 0:
        return

    status = ctx.get("corstatus", "String")
    if not isinstance(status, list):
        status = [status]

    def corstatus_push(s):
        status.insert(0, s)
        ctx.set("corstatus", "String", status)

    for inc in range(1, Ninc + 1):
        ctx.waitbar(inc / (Ninc + 1), f"correlating increment ({inc}/{Ninc})")
        ctx.set("corslider", "Value", inc)
        ctx.set("corid", "String", str(inc))
        C = cor[inc - 1]
        C["inc"] = inc
        if C.get("done") is None or np.size(C.get("done")) == 0:
            C["done"] = 0
        if C["done"] == 4:
            corstatus_push(f"increment ({inc}) skipped")
            s = f"  Skipping increment {inc} (already done)"
            gui["stat"] = appendstatus(gui["stat"], s)
            if headless:
                ctx.headless(s)
            continue
        C["done"] = 0

        f = np.asarray(img[0], dtype=float)
        g = np.asarray(img[inc], dtype=float)
        n, m = f.shape
        x = np.arange(1, m + 1, dtype=float)
        y = np.arange(1, n + 1, dtype=float)

        if lagrange > 0 and inc > 1 and cor[inc - 2].get("done") == Ncg:
            corstatus_push("=====================")
            corstatus_push("lagrange, computing g-tilde")
            corstatus_push("=====================")
            s = "Lagrange, computing the back deformed image g-tilde"
            gui["stat"] = appendstatus(gui["stat"], s)
            if headless:
                ctx.headless(s)
            P = cor[inc - 2]
            if not _has(P, "U1"):
                raise RuntimeError("unexpected error, no data to create lagrange image g-tilde")
            U1 = np.asarray(P["U1"], float)
            U2 = np.asarray(P["U2"], float)
            Us = []
            for key in ("U3", "U4", "U5", "U6"):
                Us.append(np.asarray(P[key], float) if _has(P, key) else np.zeros(U1.shape))
            X, Y = np.meshgrid(x, y)
            Im = np.nonzero((x >= roi[0]) & (x <= roi[1]))[0]
            In = np.nonzero((y >= roi[2]) & (y <= roi[3]))[0]
            Iroi = (X >= roi[0]) & (X <= roi[1]) & (Y >= roi[2]) & (Y <= roi[3])
            xroi = x[Im]
            yroi = y[In]
            Xroi, Yroi = np.meshgrid(xroi, yroi)
            if CG[Ncg - 1]["cglevel"] > 0:
                xr1 = np.asarray(P["xroi"], float).ravel()
                yr1 = np.asarray(P["yroi"], float).ravel()
                U1 = interp2_linear(xr1, yr1, U1, Xroi, Yroi)
                U2 = interp2_linear(xr1, yr1, U2, Xroi, Yroi)
                Us = [interp2_linear(xr1, yr1, U, Xroi, Yroi) for U in Us]
            gprev = np.asarray(img[inc - 1], float)
            gt = SplineInterp2(x, y, gprev)(X[np.ix_(In, Im)] + U1, Y[np.ix_(In, Im)] + U2, np.nan)
            U3, U4, U5, U6 = Us
            gt = gt + U3 + U4 * gt + U5 * gt ** 2 + U6 * gt ** 3
            # gt(isnan(gt)) = f(isnan(gt)) uses linear indices of the roi-sized gt into f
            nanm = colvec(np.isnan(gt))
            gtc = colvec(gt).copy()
            fc = colvec(f)
            gtc[nanm] = fc[np.nonzero(nanm)[0]]
            fc = fc.copy()
            Ir = np.nonzero(colvec(Iroi))[0]
            fc[Ir] = (1 - lagrange) * fc[Ir] + lagrange * gtc
            f = fc.reshape((n, m), order="F")
        elif lagrange > 0 and inc > 1:
            corstatus_push("Skipping inc, prev. inc. is not done (lagrange)")
            s = "Skipping increment, previous increment is not done (lagrange)"
            gui["stat"] = appendstatus(gui["stat"], s)
            if headless:
                ctx.headless(s)
            continue

        if precision == 1:
            f = f.astype(np.float32)
            g = g.astype(np.float32)

        if dimensions == 2:
            meanf = np.mean(colvec(f))
            f = f - meanf
            g = g - meanf
            drange = np.max(f) - np.min(f)
            f = f / drange
            g = g / drange
        else:
            drange = 1
            meanf = 0

        maskimg = maskimage(D.get("mask", np.zeros(0)), n, m)

        for icg in range(1, Ncg + 1):
            s = f"increment: {inc}/{Ninc}, coarse grain step: {icg}/{Ncg}"
            gui["stat"] = appendstatus(gui["stat"], "smallrule")
            gui["stat"] = appendstatus(gui["stat"], s)
            gui["stat"] = appendstatus(gui["stat"], "smallrule")
            if headless:
                ctx.headless("smallrule")
                ctx.headless(s)
                ctx.headless("smallrule")
            o = CG[icg - 1]
            cg = dict(
                icg=icg,
                Ncg=Ncg,
                inc=inc,
                Ninc=Ninc,
                f=f,
                g=g,
                x=x,
                y=y,
                maskimg=maskimg,
                use=o["use"],
                blur=o["blur"],
                level=int(o["cglevel"]),
                sps=2 ** o["cglevel"],
                improcess=o["improcess"],
                basisname=basislst[o["basis"] - 1],
                basisval=o["basis"],
                convcrit=o["convcrit"],
                maxit=o["maxit"],
                gradient=o["gradient"],
                tikhsteps=o["tikhsteps"],
                tikhpar1=o["tikhpar1"],
                tikhpar2=o["tikhpar2"],
                convparam=convparam,
                memsave=memsave,
                precision=precision,
                maxdiv=maxdiv,
                bestit=bestit,
                dimensions=dimensions,
                roi=roi,
                liveview=liveview,
                headlessmode=headless,
            )
            if relbasis == 1:
                cg["relbasisname"] = cg["basisname"]
                cg["relbasisval"] = cg["basisval"]
            else:
                cg["relbasisname"] = basislst[relbasis - 2]
                cg["relbasisval"] = relbasis - 1
            if not cg["use"]:
                s = f"Skipping coarse grain step {icg} (disabled in options)"
                gui["stat"] = appendstatus(gui["stat"], s)
                if headless:
                    ctx.headless(s)
                continue

            corstatus_push("=====================")
            corstatus_push(f"inc {inc}/{Ninc}, cg {icg}/{Ncg}")
            corstatus_push("=====================")
            corstatus_push("pre-correlation (image processing)")

            cg["f"], cg["g"] = improcessblur(cg["f"], cg["g"], cg["blur"])
            cg["f"], cg["g"] = improcessgradient(cg["f"], cg["g"], cg["improcess"])
            cg["f"], cg["x"], cg["y"] = coarsegrain(cg["f"], cg["level"])
            cg["g"], _, _ = coarsegrain(cg["g"], cg["level"])
            cg["maskimg"], _, _ = coarsegrain(cg["maskimg"], cg["level"], 0.25)
            cg["n"], cg["m"] = cg["f"].shape
            X, Y = np.meshgrid(cg["x"], cg["y"])

            status[0] = "pre-correlation (computing basis)"
            ctx.set("corstatus", "String", status)

            if phi12[icg - 1] is None:
                phi12[icg - 1] = phibuild(cg["x"], cg["y"], roi, basis[cg["basisval"] - 1], precisionstr)
                phi34[icg - 1] = None
                if dimensions == 3:
                    Ndims[icg - 1] = 3
                    phi34[icg - 1] = phi12[icg - 1]
                else:
                    Ndims[icg - 1] = relaxation + 2
                    if Ndims[icg - 1] >= 3:
                        if cg["relbasisval"] == cg["basisval"]:
                            phi34[icg - 1] = phi12[icg - 1]
                        else:
                            phi34[icg - 1] = phibuild(cg["x"], cg["y"], roi, basis[cg["relbasisval"] - 1], precisionstr)
                Xc = colvec(X)
                Yc = colvec(Y)
                Iroi = np.nonzero((Xc >= roi[0]) & (Xc <= roi[1]) & (Yc >= roi[2]) & (Yc <= roi[3]))[0]
                Npx = Iroi.size
                nd = phi12[icg - 1].shape[1]
                Ntot = np.sum(phi12[icg - 1][Iroi, :] != 0, axis=0)
                info = [
                    {"str": f"phi12 cg{icg} Npx", "val": Npx},
                    {"str": f"phi12 cg{icg} Ndof", "val": nd},
                    {"str": f"phi12 cg{icg} Npx/Ndof", "val": Npx / nd},
                    {"str": f"phi12 cg{icg} support", "val": float(np.mean(Ntot))},
                ]
                if Ndims[icg - 1] >= 3:
                    nd = phi34[icg - 1].shape[1]
                    Ntot = np.sum(phi34[icg - 1][Iroi, :] != 0, axis=0)
                    info += [
                        {"str": f"phi34 cg{icg} Npx", "val": Npx},
                        {"str": f"phi34 cg{icg} Ndof", "val": nd},
                        {"str": f"phi34 cg{icg} Npx/Ndof", "val": Npx / nd},
                        {"str": f"phi34 cg{icg} support", "val": float(np.mean(Ntot))},
                    ]
                gui["info"] = appendinfo(gui.get("info"), info)

            cg["Ndims"] = Ndims[icg - 1]
            n12 = phi12[icg - 1].shape[1]
            Nphi = [n12, n12]
            if cg["Ndims"] >= 3:
                n34 = phi34[icg - 1].shape[1]
                Nphi += [n34] * (cg["Ndims"] - 2)
            cg["Nphi"] = Nphi

            status[0] = "pre-correlation (initial guess)"
            ctx.set("corstatus", "String", status)
            pstr = ["", ""]
            cds = ini["cordofsupport"]["value"]
            P12 = phi12[icg - 1]
            P34 = phi34[icg - 1]
            zeros = np.zeros(sum(Nphi))
            if C["done"] == 0:
                if inciguess == 1:
                    cg["p"] = zeros
                elif inciguess == 2:
                    cg["p"], pstr = piguess(D, cg, P12, P34)
                elif inciguess == 3:
                    cg["p"] = zeros if inc == 1 else pprev(cor[inc - 2], cg, P12, P34, cds)
                elif inciguess == 4:
                    if inc == 1:
                        cg["p"], pstr = piguess(D, cg, P12, P34)
                    else:
                        pi, pstr = piguess(D, cg, P12, P34)
                        pp = pprev(cor[inc - 2], cg, P12, P34, cds)
                        cg["p"] = 0.5 * (pi + pp)
                elif inciguess == 5:
                    if any(_has(c, "U1") for c in cor) and _has(C, "U1"):
                        cg["p"] = pprev(C, cg, P12, P34, cds)
                    elif inc == 1:
                        cg["p"] = zeros
                    else:
                        cg["p"] = pprev(cor[inc - 2], cg, P12, P34, cds)
            else:
                cg["p"] = pprev(dic, cg, P12, P34, cds)

            status.pop(0)
            ctx.set("corstatus", "String", status)
            if pstr[0]:
                s = f"iguess: too few initial guess points, interpolating (Ux,Uy) with a {pstr[0]} order polynomial"
                gui["stat"] = appendstatus(gui["stat"], s)
                corstatus_push(s)
                if headless:
                    ctx.headless(s)
            if pstr[1]:
                s = f"iguess: too few initial guess points, interpolating (Uz) with a {pstr[1]} order polynomial"
                gui["stat"] = appendstatus(gui["stat"], s)
                corstatus_push(s)
                if headless:
                    ctx.headless(s)
            if pstr[0] or pstr[1]:
                gui["stat"] = appendstatus(gui["stat"], IGUESS_SPAN_NOTE)
                corstatus_push(IGUESS_SPAN_NOTE)
                if headless:
                    ctx.headless(IGUESS_SPAN_NOTE)

            if ctx.stopped():
                corstatus_push("coarse grain step stopped")
                gui["stat"] = appendstatus(gui["stat"], "! Coarse grain step stopped !")
                break

            ctx.correlate_started(cg)
            corini = {k: ini[k]["value"] for k in ("cornquiver", "cordofsupport", "corsparseness", "corgradcrit", "cordivtol")}
            dic = correlate(cg, P12, P34, corini, ctx.hooks, status)

            if ctx.stopped():
                corstatus_push("coarse grain step stopped")
                gui["stat"] = appendstatus(gui["stat"], "! Coarse grain step stopped !")
                break

            gui["stat"] = list(dic["statstr"]) + list(gui["stat"])
            C["done"] = icg
            cgs = C.setdefault("cg", [])
            while len(cgs) < icg:
                cgs.append({})
            cgs[icg - 1] = {"p": dic["p"], "ip": np.asarray(cg["p"], float), "itable": dic["itable"].astype(np.float32)}
            if icg == Ncg:
                C.update(
                    x=cg["x"],
                    y=cg["y"],
                    In=dic["In"],
                    Im=dic["Im"],
                    xroi=dic["xroi"],
                    yroi=dic["yroi"],
                    Imask=dic["Imask"],
                    Iunmask=dic["Iunmask"],
                    meanf=meanf,
                    drange=drange,
                    converged=dic["converged"],
                    froi=dic["froi"],
                    r=dic["r"],
                    U1=dic["U1"],
                    U2=dic["U2"],
                )
                for k in range(3, cg["Ndims"] + 1):
                    C[f"U{k}"] = dic[f"U{k}"]

        if ctx.stopped():
            corstatus_push("increment stopped")
            gui["stat"] = appendstatus(gui["stat"], "! Increment stopped !")
            break

        if autosave:
            ctx.autosave_inc(autosavefile, inc, cor)
            corstatus_push(f"increment ({inc}) saved")
            if headless:
                ctx.headless(status[0])

        if dic.get("converged") != 1:
            convergecheck.append(inc)

    ctx.waitbar(None, None)
    D["cor"] = cor

    convchkstr = ",".join(str(v) for v in convergecheck)
    msgstr = ["Correlation done"]
    if convergecheck:
        if len(convergecheck) == 1:
            msgstr.append(f"WARNING: increment {convchkstr} did not converge properly and should be checked")
        else:
            msgstr.append(f"WARNING: increments [{convchkstr}] did not converge properly and should be checked")
    else:
        msgstr.append("all increments converged properly")
    if not headless and not ctx.stopped():
        ctx.msgdlg(msgstr)
    corstatus_push("\ncorrelation done\n")
    gui["stat"] = appendstatus(gui["stat"], "[7] Correlation done")
    if convergecheck:
        if len(convergecheck) == 1:
            s = f"[7] WARNING: increment {convchkstr} did not converge properly and should be checked"
        else:
            s = f"[7] WARNING: increments [{convchkstr}] did not converge properly and should be checked"
        gui["stat"] = appendstatus(gui["stat"], s)
    gui["stat"] = appendstatus(gui["stat"], "rule")
    gui["stat"] = appendstatus(gui["stat"], "")
    gui["stat"] = appendstatus(gui["stat"], "")
    if headless:
        ctx.headless("rule")
        ctx.headless("[7] Correlation done")
        ctx.headless("rule")


def _g(v):
    v = float(v)
    return str(int(v)) if v == int(v) else f"{v:g}"
