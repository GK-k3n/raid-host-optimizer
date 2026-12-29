"""Shrinks the asset bundles of the headless copy: tiny textures, silent sounds, compressed with LZ4. Everything else stays identical."""
import collections
import gc
import os
import struct

from unity import AUDIO, CUBEMAP, MESH, TEXTURE, Bundle, SerializedFile, compress, tiny_size

STREAMED = {TEXTURE, CUBEMAP, MESH, AUDIO}
BLOCK = 131072
_WANTED = {
    TEXTURE: {"m_Width", "m_Height", "m_CompleteImageSize", "m_MipsStripped", "m_TextureFormat", "m_MipCount", "m_IsReadable",
              "m_StreamingMipmaps", "m_ImageCount", "m_StreamData", "image data"},
    MESH: {"m_StreamData"},
    AUDIO: None,
}
_WANTED[CUBEMAP] = _WANTED[TEXTURE]


class Output:
    """The new content as a list of pieces, so that large bundles do not have to fit into memory twice"""

    def __init__(self, source):
        self.source, self.pieces, self.size = source, [], 0

    def zeros(self, count):
        if count:
            self.pieces.append((None, count))
            self.size += count

    def copy(self, start, count):
        if count:
            self.pieces.append((start, count))
            self.size += count

    def add(self, data):
        if data:
            self.pieces.append((data, len(data)))
            self.size += len(data)

    def align(self, size):
        self.zeros(-self.size % size)

    def blocks(self):
        parts, room = [], BLOCK
        for what, count in self.pieces:
            done = 0
            while done < count:
                size = min(room, count - done)
                if what is None:
                    parts.append(bytes(size))
                elif isinstance(what, int):
                    parts.append(self.source[what + done:what + done + size])
                else:
                    parts.append(what[done:done + size])
                done += size
                room -= size
                if not room:
                    yield b"".join(parts)
                    parts, room = [], BLOCK
        if parts:
            yield b"".join(parts)


def _has_stream(node):
    return node.type in ("StreamingInfo", "StreamedResource") or any(_has_stream(child) for child in node.children)


def _silent_from(sound, fields):
    """Position from which an uncompressed sound may be zeros, or None. Its header, length and size stay the same."""
    if len(sound) < 96 or sound[:4] != b"FSB5":
        return None
    version, count, header, names, size, mode = struct.unpack_from("<IIIIII", sound, 4)
    info = struct.unpack_from("<Q", sound, 60)[0]
    channels, samples, start = ((info >> 5) & 3) + 1, info >> 34, 60 + header + names
    if version != 1 or count != 1 or start + size != len(sound) or channels != fields["m_Channels"].value or (info >> 7) & 0x7FFFFFF:
        return None
    kind = fields["m_CompressionFormat"].value
    pcm = mode == 2 and kind == 0 and 0 <= size - samples * channels * 2 < 64
    adpcm = mode == 7 and kind == 2 and size == ((samples + 63) // 64 * 36 * channels + 31) // 32 * 32
    return start if pcm or adpcm else None


def _stream_fields(cls):
    return ("m_Resource.m_Offset", "m_Resource.m_Size", "m_Resource.m_Source") if cls == AUDIO else (
        "m_StreamData.offset", "m_StreamData.size", "m_StreamData.path")


def _references(bundle):
    """yields (node, file, object, fields, offset, size, stream node) for every object with outsourced data"""
    nodes = {node.name: node for node in bundle.nodes}
    for node in bundle.nodes:
        if not node.flags & 4:
            continue
        file = SerializedFile(bundle.data[node.start:node.start + node.size])
        for obj in file.objects:
            if obj.cls not in STREAMED:
                continue
            fields = file.fields(obj, _WANTED[obj.cls])
            offset, size, path = (fields[f] for f in _stream_fields(obj.cls))
            if not size.value or not path.value:
                continue
            path = path.value.decode()
            stream = nodes.get(path.rsplit("/", 1)[-1])
            if stream is None or path != f"archive:/{node.name}/{stream.name}":
                raise ValueError("reference to another bundle")
            yield node, file, obj, fields, offset, size, stream


def _plan(bundle):
    ranges = {node.name: {} for node in bundle.nodes}
    edits = collections.defaultdict(dict)  # node name -> {position: new bytes}
    # Classes that this tool does not know but that also have outsourced data (videos): leave those streams alone
    unknown = any(file.types[i].cls not in STREAMED and _has_stream(file.tree(i))
                  for node in bundle.nodes if node.flags & 4
                  for file in [SerializedFile(bundle.data[node.start:node.start + node.size])]
                  for i in range(len(file.types)) if file.types[i].tree)
    if not unknown:
        for node, _, obj, fields, offset, size, stream in _references(bundle):
            role = ("whole", size.value)
            if obj.cls in (TEXTURE, CUBEMAP):
                tiny = tiny_size(fields, size.value)
                if tiny:
                    role = ("start", tiny * fields["m_ImageCount"].value)
                    for name, value in (("m_Width", 4), ("m_Height", 4), ("m_CompleteImageSize", tiny), ("m_MipsStripped", 0), ("m_MipCount", 1)):
                        edits[node.name][fields[name].start] = struct.pack("<i", value)
                    edits[node.name][fields["m_StreamingMipmaps"].start] = b"\0"
            elif obj.cls == AUDIO:
                first = stream.start + offset.value
                silent = _silent_from(bytes(bundle.data[first:first + size.value]), fields)
                if silent is not None:
                    role = ("silent", silent)
            known = ranges[stream.name].setdefault((offset.value, size.value), (role, []))
            if known[0] != role:
                raise ValueError("data is shared in an unexpected way")
            known[1].append((node.name, offset, size))
    streams = {}
    for node in bundle.nodes:
        if node.flags & 4:
            continue
        out = streams[node.name] = Output(bundle.data)
        used = sorted(ranges[node.name].items())
        if not used:
            out.copy(node.start, node.size)
            continue
        end = 0
        for (start, size), ((role, keep), users) in used:
            if start < end or start + size > node.size:
                raise ValueError("overlapping data")
            end = start + size
            out.align(32 if node.name.endswith(".resource") else 16)
            place = out.size
            out.copy(node.start + start, size if role == "whole" else keep)
            if role == "silent":
                out.zeros(size - keep)
            for name, offset, length in users:
                edits[name][offset.start] = place.to_bytes(offset.size, "little")
                edits[name][length.start] = (out.size - place).to_bytes(length.size, "little")
    result, nodes = Output(bundle.data), []
    for node in bundle.nodes:
        result.align(16)
        start = result.size
        if node.flags & 4:
            at = 0
            for place, data in sorted(edits[node.name].items()):
                result.copy(node.start + at, place - at)
                result.add(data)
                at = place + len(data)
            result.copy(node.start + at, node.size - at)
        else:
            result.pieces += streams[node.name].pieces
            result.size += streams[node.name].size
        nodes.append((start, result.size - start, node.flags, node.name))
    return result, nodes


def _write(bundle, output, nodes, path):
    blocks, body = [], path + ".body"
    with open(body, "wb") as out:
        for block in output.blocks():
            packed = compress(block)
            small = len(packed) < len(block)
            out.write(packed if small else block)
            blocks.append((len(block), len(packed) if small else len(block), 3 if small else 0))
    info = bundle.hash + struct.pack(">I", len(blocks)) + b"".join(struct.pack(">IIH", *b) for b in blocks) + struct.pack(">I", len(nodes))
    info += b"".join(struct.pack(">QQI", start, size, flags) + name.encode() + b"\0" for start, size, flags, name in nodes)
    packed = compress(info)
    head = len(bundle.head) + 20
    first = (head + 15) & ~15
    second = (first + len(packed) + 15) & ~15
    total = second + sum(b[1] for b in blocks)
    with open(path, "wb") as out:
        out.write(bundle.head + struct.pack(">QIII", total, len(packed), len(info), 0x243) + bytes(first - head))
        out.write(packed + bytes(second - first - len(packed)))
        with open(body, "rb") as source:
            while data := source.read(1 << 22):
                out.write(data)
    os.remove(body)


def _verify(source, path):
    """Reads the written bundle again and compares it with the original."""
    old, new = Bundle(source), Bundle(path)

    def check(ok, what):
        if not ok:
            raise ValueError("check failed: " + what)

    check([(n.flags, n.name) for n in old.nodes] == [(n.flags, n.name) for n in new.nodes], "file list")
    allowed, used = collections.defaultdict(list), set()
    try:
        pairs = list(zip(_references(old), _references(new), strict=True))
    except ValueError:
        pairs = None
    if pairs is None:
        check(old.data == new.data, "unknown bundle must stay identical")
        return
    for a, b in pairs:
        node, fields_a, offset_a, size_a, stream_a = a[0], a[3], a[4], a[5], a[6]
        fields_b, offset_b, size_b, stream_b = b[3], b[4], b[5], b[6]
        check(a[2] == b[2] and stream_a.name == stream_b.name, "object")
        used.add(stream_a.name)
        allowed[node.name] += [offset_a, size_a]
        data_a = old.data[stream_a.start + offset_a.value:stream_a.start + offset_a.value + size_a.value]
        check(offset_b.value + size_b.value <= stream_b.size, "range")
        data_b = new.data[stream_b.start + offset_b.value:stream_b.start + offset_b.value + size_b.value]
        if a[2].cls in (TEXTURE, CUBEMAP) and fields_a["m_CompleteImageSize"].value != fields_b["m_CompleteImageSize"].value:
            names = ("m_Width", "m_Height", "m_MipCount", "m_MipsStripped", "m_StreamingMipmaps", "m_CompleteImageSize")
            check([fields_b[n].value for n in names[:5]] == [4, 4, 1, 0, 0], "texture size")
            check(fields_b["m_CompleteImageSize"].value * fields_b["m_ImageCount"].value == size_b.value, "texture data")
            check(data_a[:size_b.value] == data_b, "texture data")
            allowed[node.name] += [fields_a[n] for n in names]
        elif a[2].cls == AUDIO and data_a != data_b:
            silent = _silent_from(bytes(data_a), fields_a)
            check(silent is not None and len(data_a) == len(data_b) and data_a[:silent] == data_b[:silent], "sound header")
            check(not any(bytes(data_b[silent:])), "sound data")
        else:
            check(data_a == data_b, "outsourced data")
    for a, b in zip(old.nodes, new.nodes):
        data_a, data_b = old.data[a.start:a.start + a.size], new.data[b.start:b.start + b.size]
        if not a.flags & 4:
            check(a.name in used or data_a == data_b, "unused data")
            continue
        check(a.size == b.size, "file size")
        at = 0
        for field in sorted(set(allowed[a.name])):
            check(data_a[at:field.start] == data_b[at:field.start], "other fields")
            at = field.start + field.size
        check(data_a[at:] == data_b[at:], "other fields")


def shrink(job):
    """Writes the small version of one bundle. Returns (name, new size, problem)"""
    source, target, name = job
    path = os.path.join(target, name)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bundle = Bundle(os.path.join(source, name))
        _write(bundle, *_plan(bundle), path)
        _verify(os.path.join(source, name), path)
        return name, os.path.getsize(path), None
    except Exception as error:  # the caller then copies the original file
        problem = f"{type(error).__name__}: {error}"
    bundle = None
    gc.collect()  # closes the mapped files, Windows cannot delete them otherwise
    for leftover in (path, path + ".body"):
        if os.path.exists(leftover):
            os.remove(leftover)
    return name, 0, problem
