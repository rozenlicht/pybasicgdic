"""Replay a scenario (JSON list of GUI actions) on a Session.

The same files drive matlab_reference/scripts/run_scenario.m, so both
implementations see exactly the same inputs.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

import numpy as np

from .sections import MatlabError
from .session import Session

REPO = Path(__file__).resolve().parents[2]


def _resolve(d):
    if d.startswith("@"):
        return str(REPO / d[1:])
    return d


def do_action(s: Session, a: dict):
    op = a["op"]
    q = s.dialogs
    if op == "fileadd":
        q.push("uigetfile", (list(a["files"]), _resolve(a["dir"]) + os.sep))
        s.press("fileadd")
    elif op == "set":
        tag = a["tag"]
        if "string" in a:
            s.set(tag, "String", a["string"])
        if "value" in a:
            s.set(tag, "Value", a["value"])
        if "choice" in a:
            s.set(tag, "Value", s.get(tag, "String").index(a["choice"]) + 1)
        if a.get("callback"):
            s.press(tag)
    elif op == "press":
        if "answers" in a:
            q.push("inputdlgjn", list(a["answers"]))
        s.press(a["tag"])
    elif op == "roi":
        r = np.asarray(a["rect"], float).reshape(2, 2)
        q.push("selectarea", r)
        s.press("roiset")
    elif op == "mask":
        strs = s.get("masktool", "String")
        s.set("masktool", "Value", strs.index(a["tool"]) + 1)
        if a["tool"].startswith("spot"):
            q.push("ginputjn", np.asarray(a["point"], float).ravel())
        elif "curve" in a:
            q.push("selectarea", (np.asarray(a["points"], float), np.asarray(a["curve"], float)))
        else:
            q.push("selectarea", (np.asarray(a["points"], float),))
        s.press("mask" + a["mode"])
    elif op == "iguessaddauto":
        q.push("inputdlgjn", list(a["answers"]))
        q.push("selectarea", np.asarray(a["rect"], float).reshape(2, 2))
        s.press("iguessaddauto")
    elif op == "iguessframe":
        s.set("iguessid", "String", str(a["frame"]))
        fn, tag = {
            "zero": ("iguessframezero", "iguessdelone"),
            "auto": ("iguessframeauto", "iguessdelbox"),
            "interpolate": ("iguessframeint", "iguessdelall"),
        }[a["kind"]]
        if "answers" in a:
            q.push("inputdlgjn", list(a["answers"]))
        for k, c in enumerate(s.ui[tag]):
            if c["Callback"] == fn:
                s.press(tag, k)
    elif op == "basis":
        lst = s.get("basislist", "String")
        while len(lst) < a["id"]:
            s.press("basisnew")
            lst = s.get("basislist", "String")
        s.set("basislist", "Value", a["id"])
        s.press("basislist")
        s.set("basistype", "Value", s.get("basistype", "String").index(a["type"]) + 1)
        s.press("basistype")
        s.set("basisname", "String", a["name"])
        s.set("basisboundary", "String", a["boundary"])
        s.set("basisrows", "String", a["rows"])
        s.set("basiscols", "String", a["cols"])
        s.set("basisorder", "String", a["order"])
        s.press("basisdefine")
    elif op == "rescompute":
        strs = s.get("resstraindef", "String")
        s.set("resstraindef", "Value", strs.index(a["straindef"]) + 1)
        s.rescompute()
    elif op == "cor2iguess":
        q.push("inputdlgjn", list(a["answers"]))
        s.press("cor2iguess")
    elif op == "callback":
        for k, c in enumerate(s.ui[a["tag"]]):
            if c["Callback"] == a["fn"]:
                s.press(a["tag"], k)
    elif op == "fn":
        getattr(s, a["fn"])()
    elif op == "queue":
        v = a["value"]
        if a["kind"] in ("ginputjn", "selectarea") and not isinstance(v, str):
            v = np.asarray(v, float)
        q.push(a["kind"], v)
    else:
        raise ValueError(f"unknown op {op}")


def run_scenario(path, verbose=True):
    sc = json.loads(Path(path).read_text())
    work = tempfile.mkdtemp(prefix="bgdic_")
    old = os.getcwd()
    os.chdir(work)
    try:
        s = Session(cwd=work)
        if "freemem" in sc:
            s.freemem_fn = lambda v=float(sc["freemem"]): v
        timing = []
        for k, a in enumerate(sc["actions"], start=1):
            t0 = time.perf_counter()
            if a.get("error"):
                try:
                    do_action(s, a)
                    s.dialogs.log.append(("error", ""))
                except Exception as err:  # noqa: BLE001 - mirrors MATLAB's try/catch
                    s.dialogs.log.append(("error", str(err)))
            else:
                try:
                    do_action(s, a)
                except MatlabError as err:
                    s.dialogs.log.append(("error", str(err)))
            timing.append(time.perf_counter() - t0)
            if verbose:
                print(f"[python] {k:2d} {a['op']:<16s} {timing[-1]:8.2f} s", flush=True)
        return s, timing
    finally:
        os.chdir(old)
