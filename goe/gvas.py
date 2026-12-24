"""Read and write Unreal Engine 5.4+ GVAS saves byte for byte.

Only the values the editor needs are decoded. Anything not understood is kept
as raw bytes, and every decoded container is re-encoded and compared with the
original before it is trusted, so an unedited save always round-trips exactly.
"""
import struct

HAS_ARRAY_INDEX = 0x01
HAS_GUID = 0x02
HAS_EXTENSIONS = 0x04
NATIVE = 0x08
BOOL_TRUE = 0x10

NUMBERS = {
    "IntProperty": "<i", "Int64Property": "<q", "UInt32Property": "<I", "UInt64Property": "<Q",
    "Int16Property": "<h", "UInt16Property": "<H", "Int8Property": "<b",
    "FloatProperty": "<f", "DoubleProperty": "<d",
}
STRINGS = ("StrProperty", "NameProperty", "ObjectProperty", "EnumProperty")


class GvasError(Exception):
    pass


class NulStr(str):
    """An empty string stored as a lone terminator (length 1), not length 0."""


class Reader:
    def __init__(self, data, pos=0):
        self.d = data
        self.p = pos

    def take(self, n):
        if n < 0 or self.p + n > len(self.d):
            raise GvasError("read past end")
        out = self.d[self.p:self.p + n]
        self.p += n
        return out

    def num(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def fstr(self):
        n = self.num("<i")
        if n == 0:
            return ""
        if n < 0:
            raw = self.take(-n * 2)
            if raw[-2:] != b"\0\0":
                raise GvasError("bad string")
            return raw[:-2].decode("utf-16-le")
        if n > 100000:
            raise GvasError("bad string length")
        raw = self.take(n)
        if raw[-1:] != b"\0":
            raise GvasError("bad string")
        return NulStr() if n == 1 else raw[:-1].decode("latin-1")


def fstr(s):
    if isinstance(s, NulStr):
        return struct.pack("<i", 1) + b"\0"
    if s == "":
        return struct.pack("<i", 0)
    if all(ord(c) < 128 for c in s):
        return struct.pack("<i", len(s) + 1) + s.encode("ascii") + b"\0"
    raw = s.encode("utf-16-le")
    return struct.pack("<i", -(len(raw) // 2 + 1)) + raw + b"\0\0"


# ------------------------------------------------------------------ type names
def read_type(r, depth=0):
    name = r.fstr()
    n = r.num("<i")
    if depth > 8 or not 0 <= n <= 8:
        raise GvasError("bad type name")
    return (name, tuple(read_type(r, depth + 1) for _ in range(n)))


def write_type(t):
    return fstr(t[0]) + struct.pack("<i", len(t[1])) + b"".join(write_type(c) for c in t[1])


# ------------------------------------------------------------------ properties
class Prop:
    __slots__ = ("name", "type", "flags", "index", "guid", "ext", "value")

    def __init__(self, name, type_, value, flags=0, index=0, guid=b"", ext=b""):
        self.name, self.type, self.value = name, type_, value
        self.flags, self.index, self.guid, self.ext = flags, index, guid, ext

    @property
    def kind(self):
        return self.type[0]

    def __repr__(self):
        return f"<{self.name}:{self.kind}>"


class Props(list):
    """A tagged property list (the body of an object or struct)."""

    def prop(self, name):
        for p in self:
            if p.name == name:
                return p
        return None

    def get(self, name, default=None):
        p = self.prop(name)
        return default if p is None else p.value


def read_props(r):
    out = Props()
    while True:
        name = r.fstr()
        if name == "None":
            return out
        if not name:
            raise GvasError("empty property name")
        type_ = read_type(r)
        size = r.num("<i")
        flags = r.num("<B")
        index = r.num("<i") if flags & HAS_ARRAY_INDEX else 0
        guid = r.take(16) if flags & HAS_GUID else b""
        ext = b""
        if flags & HAS_EXTENSIONS:
            ext = r.take(1)
            if ext[0] & 0x02:
                ext += r.take(5)
        raw = r.take(size)
        value = bool(flags & BOOL_TRUE) if type_[0] == "BoolProperty" else decode(type_, flags, raw)
        out.append(Prop(name, type_, value, flags, index, guid, ext))


def write_props(props):
    out = []
    for p in props:
        flags = p.flags
        if p.kind == "BoolProperty":
            flags = (flags | BOOL_TRUE) if p.value else (flags & ~BOOL_TRUE)
            raw = b""
        else:
            raw = encode(p.type, p.value)
        out.append(fstr(p.name) + write_type(p.type) + struct.pack("<iB", len(raw), flags))
        if flags & HAS_ARRAY_INDEX:
            out.append(struct.pack("<i", p.index))
        out.append(p.guid + p.ext + raw)
    out.append(fstr("None"))
    return b"".join(out)


class Raw(bytes):
    """A value kept as undecoded bytes."""


class Map(list):
    """[key, value] pairs, plus the raw 'keys to remove' count."""


def _read_element(r, t):
    """One value inside an array, set or map (no tag of its own)."""
    kind = t[0]
    if kind in NUMBERS:
        return r.num(NUMBERS[kind])
    if kind in STRINGS:
        return r.fstr()
    if kind == "ByteProperty":
        return r.fstr() if t[1] else r.num("<B")
    if kind == "BoolProperty":
        return r.num("<B")
    if kind == "StructProperty":
        return read_props(r)
    raise GvasError("unsupported element " + kind)


def _write_element(t, v):
    kind = t[0]
    if kind in NUMBERS:
        return struct.pack(NUMBERS[kind], v)
    if kind in STRINGS:
        return fstr(v)
    if kind == "ByteProperty":
        return fstr(v) if t[1] else struct.pack("<B", v)
    if kind == "BoolProperty":
        return struct.pack("<B", v)
    if kind == "StructProperty":
        return write_props(v)
    raise GvasError("unsupported element " + kind)


def _decode(type_, flags, raw):
    kind = type_[0]
    r = Reader(raw)
    if kind in NUMBERS or kind in STRINGS:
        v = _read_element(r, type_)
    elif kind == "ByteProperty":
        v = _read_element(r, type_)
    elif kind == "StructProperty":
        if flags & NATIVE:
            return Raw(raw)
        v = read_props(r)
    elif kind in ("ArrayProperty", "SetProperty"):
        inner = type_[1][0]
        if inner == ("ByteProperty", ()) and kind == "ArrayProperty":
            n = r.num("<i")
            v = bytearray(r.take(n))
        else:
            if kind == "SetProperty" and r.num("<i") != 0:
                raise GvasError("set with removals")
            n = r.num("<i")
            if not 0 <= n <= len(raw):
                raise GvasError("bad count")
            v = [_read_element(r, inner) for _ in range(n)]
    elif kind == "MapProperty":
        if r.num("<i") != 0:
            raise GvasError("map with removals")
        n = r.num("<i")
        if not 0 <= n <= len(raw):
            raise GvasError("bad count")
        v = Map([_read_element(r, type_[1][0]), _read_element(r, type_[1][1])] for _ in range(n))
    else:
        return Raw(raw)
    if r.p != len(raw):
        raise GvasError("trailing bytes")
    return v


def decode(type_, flags, raw):
    try:
        v = _decode(type_, flags, raw)
        if isinstance(v, Raw) or encode(type_, v) == raw:
            return v
    except (GvasError, struct.error, UnicodeError, IndexError):
        pass
    return Raw(raw)


def encode(type_, v):
    if isinstance(v, Raw):
        return bytes(v)
    kind = type_[0]
    if kind in ("ArrayProperty", "SetProperty"):
        inner = type_[1][0]
        if isinstance(v, bytearray):
            return struct.pack("<i", len(v)) + bytes(v)
        head = struct.pack("<i", 0) if kind == "SetProperty" else b""
        return head + struct.pack("<i", len(v)) + b"".join(_write_element(inner, x) for x in v)
    if kind == "MapProperty":
        return struct.pack("<ii", 0, len(v)) + b"".join(
            _write_element(type_[1][0], k) + _write_element(type_[1][1], x) for k, x in v)
    return _write_element(type_, v)


# ------------------------------------------------------------------ whole file
class SaveFile:
    def __init__(self, data):
        r = Reader(data)
        if r.take(4) != b"GVAS":
            raise GvasError("not a GVAS save")
        save_version = r.num("<i")
        r.num("<i")
        ue5 = r.num("<i") if save_version >= 3 else 0
        if ue5 < 1012:
            raise GvasError("this save comes from an older engine than the editor supports")
        r.take(10)  # engine major, minor, patch, changelist
        r.fstr()  # branch
        r.num("<i")  # custom version format
        r.take(r.num("<i") * 20)
        self.class_name = r.fstr()
        r.take(1)  # serialization control byte
        self.header = data[:r.p]
        self.props = read_props(r)
        self.tail = data[r.p:]
        if self.dump() != data:
            raise GvasError("save format not fully understood")

    def dump(self):
        return self.header + write_props(self.props) + self.tail
