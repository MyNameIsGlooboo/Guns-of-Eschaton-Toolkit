"""Read assets from the installed game: IoStore containers, the legacy pak and textures.

Both containers are unencrypted and Oodle compressed. Decompression uses pyooz
(GPLv3). Only what the toolkit needs is supported.
"""
import io
import os
import re
import struct

from PIL import Image

TOC_MAGIC = b"-==--==--==--==-"
PAK_MAGIC = 0x5A6F12E1
NONE = 0xFFFFFFFF


def _oodle(data, size):
    try:
        import ooz
    except ImportError:
        raise GameFileError("The pyooz decompressor is missing.")
    return ooz.decompress(data, size)


class GameFileError(Exception):
    pass


def _fstring(buf, pos):
    (length,) = struct.unpack_from("<i", buf, pos)
    pos += 4
    if length < 0:
        end = pos - length * 2
        return buf[pos:end - 2].decode("utf-16-le"), end
    return buf[pos:pos + max(length - 1, 0)].decode("utf-8", "replace"), pos + length


class IoStore:
    """A .utoc/.ucas pair with a directory index. `files` maps path to chunk."""

    def __init__(self, utoc_path):
        self.data_path = os.path.splitext(utoc_path)[0] + ".ucas"
        with open(utoc_path, "rb") as f:
            toc = f.read()
        if toc[:16] != TOC_MAGIC:
            raise GameFileError("Not an IoStore container: " + utoc_path)
        (header, entries, blocks, block_entry, methods, method_len, self.block_size, dir_size,
         partitions) = struct.unpack_from("<9I", toc, 20)
        flags = toc[80]
        (seeds,) = struct.unpack_from("<I", toc, 84)
        (no_hash,) = struct.unpack_from("<I", toc, 96)
        if flags & 2 or partitions != 1 or block_entry != 12:
            raise GameFileError("This game version uses a container the toolkit cannot read.")
        pos = header + entries * 12
        self._ranges = toc[pos:pos + entries * 10]
        pos += entries * 10 + seeds * 4 + no_hash * 4
        self._blocks = toc[pos:pos + blocks * 12]
        pos += blocks * 12 + methods * method_len
        if flags & 4:  # signed
            (hash_size,) = struct.unpack_from("<i", toc, pos)
            pos += 4 + hash_size * 2 + 20 * blocks
        self.files = self._index(toc[pos:pos + dir_size])

    def _index(self, buf):
        mount, pos = _fstring(buf, 0)

        def table(pos, width):
            (n,) = struct.unpack_from("<i", buf, pos)
            pos += 4
            return [struct.unpack_from(f"<{width}I", buf, pos + i * width * 4) for i in range(n)], pos + n * width * 4

        dirs, pos = table(pos, 4)
        files, pos = table(pos, 3)
        (n,) = struct.unpack_from("<i", buf, pos)
        pos += 4
        strings = []
        for _ in range(n):
            text, pos = _fstring(buf, pos)
            strings.append(text)
        out = {}
        stack = [(0, mount.replace("../../../", ""))]
        while stack:
            d, parent = stack.pop()
            name, child, sibling, first = dirs[d]
            path = parent if name == NONE else parent + strings[name] + "/"
            while first != NONE:
                fname, first_next, chunk = files[first]
                out[path + strings[fname]] = chunk
                first = first_next
            if sibling != NONE:
                stack.append((sibling, parent))
            if child != NONE:
                stack.append((child, path))
        return out

    def read(self, path):
        chunk = self.files[path]
        entry = self._ranges[chunk * 10:chunk * 10 + 10]
        offset, length = int.from_bytes(entry[:5], "big"), int.from_bytes(entry[5:], "big")
        out = bytearray()
        with open(self.data_path, "rb") as f:
            for b in range(offset // self.block_size, (offset + length - 1) // self.block_size + 1):
                e = self._blocks[b * 12:b * 12 + 12]
                f.seek(int.from_bytes(e[:5], "little"))
                data = f.read(int.from_bytes(e[5:8], "little"))
                out += _oodle(data, int.from_bytes(e[8:11], "little")) if e[11] else data
        start = offset % self.block_size
        return bytes(out[start:start + length])


class Pak:
    """The version 11 .pak next to the containers. It holds the font files."""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            f.seek(-512, 2)
            tail = f.read()
            i = tail.rfind(struct.pack("<I", PAK_MAGIC))
            if i < 1 or tail[i - 1]:
                raise GameFileError("Unreadable pak file: " + path)
            _, index_offset, index_size = struct.unpack_from("<iqq", tail, i + 4)
            f.seek(index_offset)
            index = f.read(index_size)
            mount, pos = _fstring(index, 0)
            pos += 4 + 8
            (has_hash,) = struct.unpack_from("<I", index, pos)
            pos += 4 + (36 if has_hash else 0)
            (has_full,) = struct.unpack_from("<I", index, pos)
            if not has_full:
                raise GameFileError("The pak file has no directory index.")
            dir_offset, dir_size = struct.unpack_from("<qq", index, pos + 4)
            pos += 4 + 16 + 20
            (encoded,) = struct.unpack_from("<i", index, pos)
            self._entries = index[pos + 4:pos + 4 + encoded]
            f.seek(dir_offset)
            dirs = f.read(dir_size)
        mount = mount.replace("../../../", "")
        self.files = {}
        (n,) = struct.unpack_from("<i", dirs, 0)
        pos = 4
        for _ in range(n):
            folder, pos = _fstring(dirs, pos)
            (count,) = struct.unpack_from("<i", dirs, pos)
            pos += 4
            for _ in range(count):
                name, pos = _fstring(dirs, pos)
                (self.files[(mount + folder.lstrip("/") + name).replace("//", "/")],) = \
                    struct.unpack_from("<i", dirs, pos)
                pos += 4

    def read(self, path):
        """Only Oodle compressed, unencrypted entries (what the fonts are)."""
        at = self.files[path]
        (bits,) = struct.unpack_from("<I", self._entries, at)
        at += 4
        block_size = (bits & 0x3F) << 11
        if bits & 0x3F == 0x3F:
            (block_size,) = struct.unpack_from("<I", self._entries, at)
            at += 4

        def number(small):
            nonlocal at
            fmt = "<I" if small else "<Q"
            (value,) = struct.unpack_from(fmt, self._entries, at)
            at += struct.calcsize(fmt)
            return value

        offset, size = number(bits & (1 << 31)), number(bits & (1 << 30))
        method, count = (bits >> 23) & 0x3F, (bits >> 6) & 0xFFFF
        if not method or bits & (1 << 22):
            raise GameFileError("Unsupported pak entry: " + path)
        compressed = number(bits & (1 << 29))
        sizes = [compressed] if count == 1 else list(struct.unpack_from(f"<{count}I", self._entries, at))
        out = bytearray()
        with open(self.path, "rb") as f:
            f.seek(offset + 53 + 4 + 16 * count)  # past the entry header in front of the data
            for block in sizes:
                out += _oodle(f.read(block), min(block_size, size - len(out)))
        return bytes(out)


def package_names(buf):
    """Name table of a cooked IoStore package, and where the data after it starts."""
    i = buf.find(b"\x00\x00\x64\xc1\x00\x00\x00\x00")  # hash algorithm of the name batch
    if i < 8:
        return [], 0
    (n,) = struct.unpack_from("<I", buf, i - 8)
    pos = i + 8 + 8 * n
    headers = struct.unpack_from(f">{n}H", buf, pos)
    pos += 2 * n
    names = []
    for h in headers:
        if h & 0x8000:
            length = h & 0x7FFF
            pos += pos & 1
            names.append(buf[pos:pos + 2 * length].decode("utf-16-le"))
            pos += 2 * length
        else:
            names.append(buf[pos:pos + h].decode("latin-1"))
            pos += h
    return names, pos


def texture(source, path):
    """Top mip of a cooked Texture2D as an RGBA image, or None."""
    buf = source.read(path)
    match = None
    for match in re.finditer(rb"PF_[A-Za-z0-9_]+\x00", buf):
        pass
    if not match:
        return None
    fmt = match.group(0)[:-1].decode()
    w, h = struct.unpack_from("<ii", buf, match.start() - 16)
    bpp = {"PF_DXT1": 0.5, "PF_DXT5": 1, "PF_BC7": 1, "PF_B8G8R8A8": 4, "PF_G8": 1}.get(fmt)
    if bpp is None or not (0 < w <= 8192 and 0 < h <= 8192):
        return None
    raw = fmt in ("PF_B8G8R8A8", "PF_G8")
    bw, bh = (w, h) if raw else ((w + 3) // 4 * 4, (h + 3) // 4 * 4)
    size = int(bw * bh * bpp)
    tail = buf.find(struct.pack("<iii", w, h, 1), match.end())
    if tail != -1 and tail - match.end() >= size:
        data = buf[tail - size:tail]
    else:
        bulk = path[:-len(".uasset")] + ".ubulk"
        data = source.read(bulk)[:size] if bulk in source.files else b""
    if len(data) < size:
        return None
    if fmt == "PF_B8G8R8A8":
        return Image.frombytes("RGBA", (w, h), data, "raw", "BGRA")
    if fmt == "PF_G8":
        return Image.frombytes("L", (w, h), data).convert("RGBA")
    header = bytearray(124)
    struct.pack_into("<IIIIIII", header, 0, 124, 0x81007, h, w, size, 0, 1)
    struct.pack_into("<II4s", header, 72, 32, 0x4, b"DX10")
    struct.pack_into("<I", header, 104, 0x1000)
    dxgi = {"PF_DXT1": 71, "PF_DXT5": 77, "PF_BC7": 98}[fmt]
    dds = b"DDS " + bytes(header) + struct.pack("<IIIII", dxgi, 3, 0, 1, 0) + data
    return Image.open(io.BytesIO(dds)).convert("RGBA")
