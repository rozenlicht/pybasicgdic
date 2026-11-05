"""MATLAB MAT-file I/O for the BasicGDIC save files.

The original saves everything with ``save('-v7.3', file, 'bgdic')`` (HDF5
based); ``load`` accepts any version. Python values map to MATLAB as:

* dict                  -> struct (1x1)
* list of dicts         -> struct array (1xN)
* list (other)          -> cell (column for status/colour lists, else row)
* str                   -> char (row)
* None                  -> [] (0x0 double)
* bool / numpy bool     -> logical
* int / float           -> double scalar
* numpy array           -> same class; 1-D arrays become row vectors unless
                           the field is known to be a column in MATLAB
"""

from __future__ import annotations

import time

import h5py
import numpy as np
import scipy.io as sio

# fields that MATLAB stores as column vectors
COLUMN_FIELDS = {"mask", "Imask", "Iunmask", "p", "ip", "x@iguess", "y@iguess", "stat", "c", "val@unused"}

_CLASS = {
    np.dtype("float64"): "double",
    np.dtype("float32"): "single",
    np.dtype("int8"): "int8",
    np.dtype("uint8"): "uint8",
    np.dtype("int16"): "int16",
    np.dtype("uint16"): "uint16",
    np.dtype("int32"): "int32",
    np.dtype("uint32"): "uint32",
    np.dtype("int64"): "int64",
    np.dtype("uint64"): "uint64",
}
_DTYPE = {v: k for k, v in _CLASS.items()}


# ---------------------------------------------------------------- writing
def _header():
    txt = "MATLAB 7.3 MAT-file, Platform: PYTHON, Created on: %s HDF5 schema 1.00 ." % time.strftime("%a %b %d %H:%M:%S %Y")
    b = txt.encode("ascii").ljust(116, b" ")
    b += b"\x00" * 8  # subsystem offset
    b += b"\x00\x02" + b"IM"  # version 0x0200, little endian marker
    return b.ljust(512, b"\x00")


def _attr_class(obj, cls):
    obj.attrs.create("MATLAB_class", np.bytes_(cls))


class _Writer:
    def __init__(self, f):
        self.f = f
        self.refs = f.require_group("#refs#")
        self.n = 0
        if "a" not in self.refs:
            d = self.refs.create_dataset("a", data=np.array([0, 0], dtype=np.uint64))
            _attr_class(d, "canonical empty")
            d.attrs.create("MATLAB_empty", np.uint8(1))

    def _refname(self):
        # MATLAB uses a, b, ..., z, A, ..., then two letters; any unique name works
        self.n += 1
        return f"r{self.n}"

    def write(self, parent, name, value, key=None, ctx=""):
        if isinstance(value, dict):
            g = parent.create_group(name)
            _attr_class(g, "struct")
            fields = list(value.keys())
            if fields:
                dt = h5py.vlen_dtype(np.dtype("S1"))
                arr = np.empty(len(fields), dtype=object)
                for i, k in enumerate(fields):
                    arr[i] = np.frombuffer(k.encode(), dtype="S1")
                g.attrs.create("MATLAB_fields", arr, dtype=dt)
            for k, v in value.items():
                self.write(g, k, v, key=k, ctx=key or ctx)
            return g
        if isinstance(value, (list, tuple)) and value and all(isinstance(v, dict) for v in value):
            return self._struct_array(parent, name, list(value), key)
        if isinstance(value, (list, tuple)) and value and all(
            isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) for v in value
        ):
            value = np.asarray(value, dtype=float)
        elif isinstance(value, (list, tuple)):
            return self._cell(parent, name, list(value), column=(key in COLUMN_FIELDS))
        if value is None:
            return self._empty(parent, name, "double", (0, 0))
        if isinstance(value, str):
            return self._char(parent, name, value)
        if isinstance(value, (bool, np.bool_)):
            d = parent.create_dataset(name, data=np.array([[np.uint8(value)]]))
            _attr_class(d, "logical")
            d.attrs.create("MATLAB_int_decode", np.int32(1))
            return d
        if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, np.ndarray):
            v = np.asarray(value)
            if isinstance(value, (int, float)):
                v = v.astype(float)
            return self._numeric(parent, name, v.reshape(1, 1))
        a = np.asarray(value)
        if a.dtype.kind in "US":
            if a.size == 1:
                return self._char(parent, name, str(a.ravel()[0]))
            return self._cell(parent, name, [str(s) for s in a.ravel()], column=False)
        if a.dtype == object:
            return self._cell(parent, name, list(a.ravel(order="F")), column=a.ndim == 2 and a.shape[1] == 1)
        if a.ndim == 0:
            a = a.reshape(1, 1)
        elif a.ndim == 1:
            col = key in COLUMN_FIELDS or f"{key}@{ctx}" in COLUMN_FIELDS
            a = a.reshape(-1, 1) if col else a.reshape(1, -1)
        if a.dtype == bool:
            if a.size == 0:
                return self._empty(parent, name, "logical", a.shape)
            d = parent.create_dataset(name, data=a.astype(np.uint8).T, compression=None)
            _attr_class(d, "logical")
            d.attrs.create("MATLAB_int_decode", np.int32(1))
            return d
        if np.iscomplexobj(a):
            dt = np.dtype([("real", a.real.dtype), ("imag", a.real.dtype)])
            c = np.empty(a.shape, dtype=dt)
            c["real"] = a.real
            c["imag"] = a.imag
            d = parent.create_dataset(name, data=c.T)
            _attr_class(d, _CLASS[a.real.dtype])
            return d
        return self._numeric(parent, name, a)

    def _numeric(self, parent, name, a):
        if a.dtype.kind == "i" and a.dtype.itemsize >= 4:
            a = a.astype(float)  # Python index arrays; MATLAB keeps indices in double
        if a.dtype not in _CLASS:
            a = a.astype(float)
        if a.size == 0:
            return self._empty(parent, name, _CLASS[a.dtype], a.shape)
        kw = {"compression": "gzip", "compression_opts": 3} if a.size > 1024 else {}
        d = parent.create_dataset(name, data=np.ascontiguousarray(a.T), **kw)
        _attr_class(d, _CLASS[a.dtype])
        return d

    def _empty(self, parent, name, cls, shape):
        shape = tuple(shape) if len(shape) >= 2 else (0, 0)
        d = parent.create_dataset(name, data=np.array(shape[::-1] if False else shape, dtype=np.uint64))
        _attr_class(d, cls)
        d.attrs.create("MATLAB_empty", np.uint8(1))
        return d

    def _char(self, parent, name, s):
        if len(s) == 0:
            d = parent.create_dataset(name, data=np.array([0, 0], dtype=np.uint64))
            _attr_class(d, "char")
            d.attrs.create("MATLAB_empty", np.uint8(1))
            d.attrs.create("MATLAB_int_decode", np.int32(2))
            return d
        codes = np.array([ord(c) for c in s], dtype=np.uint16).reshape(-1, 1)  # (1,N) transposed
        d = parent.create_dataset(name, data=codes)
        _attr_class(d, "char")
        d.attrs.create("MATLAB_int_decode", np.int32(2))
        return d

    def _store_ref(self, value, key):
        nm = self._refname()
        obj = self.write(self.refs, nm, value, key=key)
        return obj.ref

    def _cell(self, parent, name, items, column):
        if not items:
            return self._empty(parent, name, "cell", (0, 0))
        refs = np.empty(len(items), dtype=h5py.ref_dtype)
        for i, v in enumerate(items):
            refs[i] = self._store_ref(v, None)
        shape = (len(items), 1) if column else (1, len(items))
        d = parent.create_dataset(name, data=refs.reshape(shape[::-1]), dtype=h5py.ref_dtype)
        _attr_class(d, "cell")
        return d

    def _struct_array(self, parent, name, items, key):
        g = parent.create_group(name)
        _attr_class(g, "struct")
        fields = []
        for it in items:
            for k in it:
                if k not in fields:
                    fields.append(k)
        dt = h5py.vlen_dtype(np.dtype("S1"))
        arr = np.empty(len(fields), dtype=object)
        for i, k in enumerate(fields):
            arr[i] = np.frombuffer(k.encode(), dtype="S1")
        g.attrs.create("MATLAB_fields", arr, dtype=dt)
        for k in fields:
            refs = np.empty((len(items), 1), dtype=h5py.ref_dtype)
            for i, it in enumerate(items):
                refs[i, 0] = self._store_ref(it.get(k), k)
            g.create_dataset(k, data=refs, dtype=h5py.ref_dtype)
        return g


def savemat73(filename, variables: dict):
    """save('-v7.3', filename, names...) equivalent."""
    with h5py.File(filename, "w", userblock_size=512, libver="earliest") as f:
        w = _Writer(f)
        for k, v in variables.items():
            w.write(f, k, v, key=k)
    with open(filename, "r+b") as fh:
        fh.write(_header())


# ---------------------------------------------------------------- reading
def _read(f, obj):
    cls = obj.attrs.get("MATLAB_class")
    cls = cls.decode() if isinstance(cls, bytes) else (str(cls) if cls is not None else None)
    if isinstance(obj, h5py.Group):
        if obj.attrs.get("MATLAB_sparse") is not None:
            import scipy.sparse as sp

            nrows = int(obj.attrs["MATLAB_sparse"])
            jc = obj["jc"][()]
            ncols = jc.size - 1
            data = obj["data"][()] if "data" in obj else np.zeros(0)
            ir = obj["ir"][()] if "ir" in obj else np.zeros(0, int)
            return sp.csc_matrix((data, ir, jc), shape=(nrows, ncols))
        fields = obj.attrs.get("MATLAB_fields")
        names = ["".join(c.decode() for c in fld) for fld in fields] if fields is not None else list(obj.keys())
        names = [n for n in names if n in obj] + [n for n in obj.keys() if n not in names]
        # struct array: every field is a reference dataset
        isarr = names and all(isinstance(obj[n], h5py.Dataset) and obj[n].dtype == h5py.ref_dtype and obj[n].attrs.get("MATLAB_class") is None for n in names)
        if isarr:
            N = obj[names[0]].size
            out = [{} for _ in range(N)]
            for n in names:
                refs = obj[n][()].T.ravel(order="F")
                for i, r in enumerate(refs):
                    out[i][n] = _read(f, f[r])
            return out[0] if N == 1 else out
        return {n: _read(f, obj[n]) for n in names}
    # dataset
    if obj.attrs.get("MATLAB_empty"):
        if cls == "char":
            return ""
        if cls == "cell":
            return []
        if cls == "struct":
            return {}
        dims = tuple(int(v) for v in obj[()])
        return np.zeros(dims, dtype=_DTYPE.get(cls, np.float64)) if cls in _DTYPE else np.zeros(dims)
    data = obj[()]
    if cls == "char":
        a = np.asarray(data).T
        return "".join(chr(c) for c in a.ravel(order="F"))
    if cls == "cell":
        refs = np.asarray(data).T
        items = [_read(f, f[r]) for r in refs.ravel(order="F")]
        return items
    if cls == "logical":
        return np.asarray(data).T.astype(bool)
    a = np.asarray(data)
    if a.dtype.names and "real" in a.dtype.names:
        a = a["real"] + 1j * a["imag"]
    return a.T


def _squeeze(v):
    if isinstance(v, np.ndarray) and v.ndim == 2 and (v.shape[0] == 1 or v.shape[1] == 1):
        if v.size == 1:
            x = v.ravel()[0]
            return x.item() if hasattr(x, "item") else x
        return v.ravel()
    if isinstance(v, dict):
        return {k: _squeeze(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_squeeze(x) for x in v]
    return v


def _from_scipy(o):
    if isinstance(o, sio.matlab.mat_struct):
        return {k: _from_scipy(getattr(o, k)) for k in o._fieldnames}
    if isinstance(o, np.ndarray) and o.dtype == object:
        items = [_from_scipy(v) for v in o.ravel(order="F")]
        return items
    if isinstance(o, np.ndarray) and o.dtype.kind == "U":
        return str(o) if o.ndim == 0 else "".join(o.ravel())
    if isinstance(o, str):
        return o
    return o


def loadmat(filename):
    """Load any MAT version into Python values (vectors squeezed to 1-D)."""
    with open(filename, "rb") as fh:
        head = fh.read(128)
    if b"MATLAB 7.3" in head or h5py.is_hdf5(filename):
        with h5py.File(filename, "r") as f:
            return {k: _squeeze(_read(f, f[k])) for k in f.keys() if k != "#refs#"}
    M = sio.loadmat(filename, squeeze_me=True, struct_as_record=False, chars_as_strings=True)
    return {k: _from_scipy(v) for k, v in M.items() if not k.startswith("__")}


STRUCT_ARRAYS = {"files", "basis", "cor", "res", "cg", "info"}


def as_struct_list(v):
    if v is None:
        return []
    if isinstance(v, dict):
        return [v]
    return list(v)


def normalize_D(D):
    """Make struct arrays lists again after loading (1x1 arrays load as dict)."""
    for k in ("files", "basis", "cor", "res"):
        if k in D:
            D[k] = as_struct_list(D[k])
    for c in D.get("cor", []):
        if isinstance(c, dict) and "cg" in c:
            c["cg"] = as_struct_list(c["cg"])
    if "gui" in D and "info" in D["gui"]:
        D["gui"]["info"] = as_struct_list(D["gui"]["info"])
    if "gui" in D and "stat" in D["gui"] and isinstance(D["gui"]["stat"], str):
        D["gui"]["stat"] = [D["gui"]["stat"]]
    return D
