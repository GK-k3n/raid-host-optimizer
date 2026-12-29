"""Shrinks the scene files (sharedassetsN, resources) of the headless copy: tiny textures, one silent sound, meshes without triangles."""
import collections
import gc
import os
import re
import struct

import numpy as np

from unity import (AUDIO, CUBEMAP, CUBEMAP_ARRAY, MESH, TEXTURE, TEXTURE_ARRAY, VIDEO, SerializedFile, open_mapped, tiny_size)

STREAMED = {TEXTURE, CUBEMAP, MESH, AUDIO, TEXTURE_ARRAY, CUBEMAP_ARRAY, VIDEO}
SCENE_FILE = re.compile(r"(level\d+|sharedassets\d+\.assets|resources\.assets)")
# Only these may point to a mesh that gets emptied: MeshFilter, PreloadData, OcclusionCullingData. A MeshCollider (64) must never.
PICTURE_ONLY = {33, 150, 363}

_trees = {}


def set_trees(trees):
    _trees.update(trees)


def scene_files(data):
    return sorted((name for name in os.listdir(data) if SCENE_FILE.fullmatch(name)), key=lambda n: -os.path.getsize(os.path.join(data, n)))


def companions(name):
    return name + ".resS", name.replace(".assets", "") + ".resource"


def list_meshes(job):
    data, name = job
    file = SerializedFile(open_mapped(os.path.join(data, name)))
    return name, [obj.id for obj in file.objects if obj.cls == MESH]


def find_mesh_users(job):
    """Every place in a file that could be a reference to a mesh. False alarms are possible and only keep a mesh complete.
    Returns (meshes used by picture components, meshes used by anything else)"""
    data, name, meshes = job
    raw = open_mapped(os.path.join(data, name))
    file = SerializedFile(raw)
    objects = sorted((obj.start, obj.start + obj.size, obj.cls) for obj in file.objects if obj.cls != MESH)
    picture, other = set(), set()
    if not objects:
        return picture, other
    starts, ends, classes = (np.array(column) for column in zip(*objects))
    names = [name] + [os.path.basename(path) for path in file.externals]
    words = np.frombuffer(raw, dtype="<i4", count=len(raw) // 4)
    step = 1 << 24
    for base in range(0, len(words), step):  # a reference is: file number (4 bytes), object id (8 bytes)
        part = words[base:base + step + 2]
        if len(part) < 3:
            break
        hits = np.nonzero((part[2:] == 0) & (part[:-2] >= 0) & (part[:-2] < len(names)) & (part[1:-1] > 0))[0]
        numbers, idents = part[hits], part[hits + 1].astype(np.int64)
        for number in np.unique(numbers):
            known = meshes.get(names[number])
            if known is None or not len(known):
                continue
            match = (numbers == number) & np.isin(idents, known)
            places = (hits[match] + base) * 4
            index = np.searchsorted(starts, places, "right") - 1
            inside = (index >= 0) & (places + 12 <= ends[np.maximum(index, 0)])
            for cls, ident in set(zip(classes[index[inside]].tolist(), idents[match][inside].tolist())):
                (picture if cls in PICTURE_ONLY else other).add((names[number], ident))
    return picture, other


def _reference(file, obj, streams):
    """(field of the offset, field of the size, file name) of the outsourced data, and the fields of the object"""
    if obj.cls in (TEXTURE, CUBEMAP, MESH, AUDIO):
        fields = file.fields(obj)
        prefix, names = ("m_Resource.", ("m_Offset", "m_Size", "m_Source")) if obj.cls == AUDIO else ("m_StreamData.", ("offset", "size", "path"))
        offset, size, path = (fields[prefix + n] for n in names)
        return (offset.start, "<Q", offset.value), (size.start, "<Q" if obj.cls == AUDIO else "<I", size.value), path.value.decode(), fields
    # Texture arrays and videos have no field list in the bundles. Find their reference by the file name in it.
    raw = bytes(file.data[obj.start:obj.start + obj.size])
    for path in streams:
        text = struct.pack("<I", len(path)) + path.encode()
        at = raw.find(text)
        if at < 0:
            continue
        if raw.find(text, at + 1) >= 0:
            raise ValueError("reference is not unique")
        if obj.cls == VIDEO:
            offset, size, fmt = at + ((len(text) + 3) & ~3), at + ((len(text) + 3) & ~3) + 8, "<Q"
        else:
            offset, size, fmt = at - 12, at - 4, "<I"
        return ((obj.start + offset, "<Q", struct.unpack_from("<Q", raw, offset)[0]),
                (obj.start + size, fmt, struct.unpack_from(fmt, raw, size)[0]), path, {})
    if b".resS" in raw or b".resource" in raw:
        raise ValueError("reference to an unexpected file")
    return None, None, "", {}


def _empty_mesh(raw, start, fields):
    """The same mesh without vertices and triangles. Name, bounds, channels and number of parts stay."""
    raw = bytearray(raw)
    at = lambda name: fields[name].start - start
    parts = fields["m_SubMeshes.n"].value
    if parts and fields["m_SubMeshes"].size != parts * 48:
        raise ValueError("unexpected mesh layout")
    for i in range(parts):
        struct.pack_into("<II", raw, at("m_SubMeshes") + 48 * i, 0, 0)
        struct.pack_into("<III", raw, at("m_SubMeshes") + 48 * i + 12, 0, 0, 0)
    struct.pack_into("<I", raw, at("m_VertexData.m_VertexCount"), 0)
    struct.pack_into("<Q", raw, at("m_StreamData.offset"), 0)
    struct.pack_into("<I", raw, at("m_StreamData.size"), 0)
    cuts = []
    for name in ("m_IndexBuffer", "m_VertexData.m_DataSize", "m_StreamData.path"):
        struct.pack_into("<I", raw, at(name + ".n"), 0)
        cuts.append((at(name), at(name) + ((fields[name].size + 3) & ~3)))
    for first, last in sorted(cuts, reverse=True):
        del raw[first:last]
    return bytes(raw)


def _may_be_empty(fields, ident, removable):
    get = lambda name: fields[name].value
    return (ident in removable and not get("m_IsReadable") and get("m_MeshCompression") == 0 and get("m_Shapes.vertices.n") == 0
            and get("m_MeshUsageFlags") == 0 and get("m_VertexData.m_VertexCount") > 0)


def shrink(job):
    """Writes the small versions of one scene file and its .resS/.resource. Returns (name, files written, problem)"""
    data, target, name, removable, silence = job
    written, problem = [], None
    try:
        plan = _plan(data, name, removable, silence)
        if plan is None:
            return name, [], None
        file, changed, pieces, ends = plan
        _write_assets(file, changed, os.path.join(target, name))
        written.append(name)
        for path in companions(name):
            if os.path.exists(os.path.join(data, path)):
                _write_stream(os.path.join(data, path), os.path.join(target, path), pieces[path], ends[path], silence)
                written.append(path)
        _verify(data, target, name, removable, silence)
        return name, written, None
    except Exception as error:  # the caller then copies the original files
        problem = f"{type(error).__name__}: {error}"
    gc.collect()  # closes the mapped files, Windows cannot delete them otherwise
    for path in (name, *companions(name)):
        if os.path.exists(os.path.join(target, path)):
            os.remove(os.path.join(target, path))
    return name, [], problem


def _plan(data, name, removable, silence):
    file = SerializedFile(open_mapped(os.path.join(data, name)), _trees)
    streams = companions(name)
    objects = [(obj, *_reference(file, obj, streams)) for obj in sorted(file.objects, key=lambda o: o.start) if obj.cls in STREAMED]
    if not objects:
        return None
    if any(path not in ("", *streams) for _, _, _, path, _ in objects):
        raise ValueError("reference to an unexpected file")
    changed, pieces, ends = {}, collections.defaultdict(list), collections.Counter()

    def take(path, offset, size, align=16):
        place = (ends[path] + align - 1) & -align
        pieces[path].append((offset, size, place))
        ends[path] = place + size
        return place

    videos = [(size[2], offset[2]) for obj, offset, size, path, _ in objects if obj.cls == VIDEO and path]
    video_place = silent_place = None
    for obj, offset, size, path, fields in objects:
        raw = bytes(file.data[obj.start:obj.start + obj.size])
        if obj.cls == MESH and _may_be_empty(fields, obj.id, removable):
            changed[obj.id] = _empty_mesh(raw, obj.start, fields)
            continue
        if not path:
            continue
        new, new_size = bytearray(raw), size[2]
        if obj.cls == AUDIO:
            if silent_place is None:
                silent_place = take(path, None, len(silence))
            place, new_size = silent_place, len(silence)
        elif obj.cls == VIDEO:
            if video_place is None:
                video_place = take(path, min(videos)[1], min(videos)[0])
            place, new_size = video_place, min(videos)[0]
        else:
            tiny = tiny_size(fields, size[2]) if obj.cls in (TEXTURE, CUBEMAP) and not fields["m_PlatformBlob.n"].value else 0
            if tiny:
                faces, face = fields["m_ImageCount"].value, fields["m_CompleteImageSize"].value
                place = take(path, offset[2], tiny)
                for i in range(1, faces):
                    take(path, offset[2] + i * face, tiny, 1)
                new_size = tiny * faces
                for field, value in (("m_Width", 4), ("m_Height", 4), ("m_CompleteImageSize", tiny), ("m_MipCount", 1)):
                    struct.pack_into("<i", new, fields[field].start - obj.start, value)
                new[fields["m_StreamingMipmaps"].start - obj.start] = 0
            else:
                place = take(path, offset[2], size[2])
        struct.pack_into(offset[1], new, offset[0] - obj.start, place)
        struct.pack_into(size[1], new, size[0] - obj.start, new_size)
        changed[obj.id] = bytes(new)
    return (file, changed, pieces, ends) if changed else None


def _write_assets(file, changed, path):
    order = sorted(file.objects, key=lambda o: o.start)
    if all(len(changed.get(obj.id, b"")) in (0, obj.size) for obj in order):
        with open(path, "wb") as out:
            out.write(file.data)
            for obj in order:
                if obj.id in changed:
                    out.seek(obj.start)
                    out.write(changed[obj.id])
        return
    align = 16
    while any((obj.start - file.data_start) % align for obj in order):
        align //= 2
    if align < 8:
        raise ValueError("unexpected alignment")
    head, place, places = bytearray(file.data[:file.data_start]), 0, []
    for obj in order:
        place = (place + align - 1) & -align
        size = len(changed[obj.id]) if obj.id in changed else obj.size
        struct.pack_into("<q", head, obj.entry + 8, place)
        struct.pack_into("<I", head, obj.entry + 16, size)
        places.append(place)
        place += size
    struct.pack_into(">Q", head, 24, file.data_start + place)
    with open(path, "wb") as out:
        out.write(head)
        for obj, start in zip(order, places):
            out.write(bytes(file.data_start + start - out.tell()))
            out.write(changed.get(obj.id) or file.data[obj.start:obj.start + obj.size])


def _write_stream(source, path, pieces, size, silence):
    with open(source, "rb") as file, open(path, "wb") as out:
        for offset, length, place in pieces:
            out.write(bytes(place - out.tell()))
            if offset is None:
                out.write(silence)
                continue
            file.seek(offset)
            while length:
                block = file.read(min(length, 1 << 22))
                if not block:
                    raise ValueError("source file is too short")
                out.write(block)
                length -= len(block)
        if out.tell() != size:
            raise ValueError("wrong size written")


def _verify(data, target, name, removable, silence):
    """Reads the written files again and compares every object with the original."""
    old, new = (SerializedFile(open_mapped(os.path.join(folder, name)), _trees) for folder in (data, target))
    streams = companions(name)
    open_all = lambda folder: {p: open_mapped(os.path.join(folder, p)) for p in streams
                               if os.path.exists(os.path.join(folder, p)) and os.path.getsize(os.path.join(folder, p))}
    old_data, new_data = open_all(data), open_all(target)

    def check(ok, what):
        if not ok:
            raise ValueError("check failed: " + what)

    check(new.size == len(new.data), "file size")
    check([(o.id, o.type) for o in old.objects] == [(o.id, o.type) for o in new.objects], "object list")
    for a, b in zip(old.objects, new.objects):
        raw_a, raw_b = old.data[a.start:a.start + a.size], new.data[b.start:b.start + b.size]
        if a.cls not in STREAMED:
            check(raw_a == raw_b, "untouched object")
            continue
        offset_a, size_a, path_a, fields_a = _reference(old, a, streams)
        offset_b, size_b, path_b, fields_b = _reference(new, b, streams)
        if a.cls == MESH and _may_be_empty(fields_a, a.id, removable):
            check(fields_b["m_VertexData.m_VertexCount"].value == 0 and fields_b["m_IndexBuffer.n"].value == 0 and not path_b, "empty mesh")
            check(fields_a["m_Name"].value == fields_b["m_Name"].value, "mesh name")
            continue
        check(path_a == path_b and a.size == b.size, "reference")
        if not path_a:
            check(raw_a == raw_b, "object without outsourced data")
            continue
        allowed = [offset_a, size_a]
        stored_b = new_data[path_b][offset_b[2]:offset_b[2] + size_b[2]]
        check(len(stored_b) == size_b[2], "range")
        if a.cls == AUDIO:
            check(stored_b == silence, "sound")
        elif a.cls == VIDEO:
            check(size_b[2] <= size_a[2], "video")
        elif a.cls in (TEXTURE, CUBEMAP) and fields_a["m_CompleteImageSize"].value != fields_b["m_CompleteImageSize"].value:
            check((fields_b["m_Width"].value, fields_b["m_Height"].value, fields_b["m_MipCount"].value) == (4, 4, 1), "texture size")
            faces, big, tiny = fields_b["m_ImageCount"].value, fields_a["m_CompleteImageSize"].value, fields_b["m_CompleteImageSize"].value
            source = [old_data[path_a][offset_a[2] + i * big:offset_a[2] + i * big + tiny] for i in range(faces)]
            check(b"".join(source) == stored_b, "texture data")
            allowed += [(fields_a[f].start, "<i") for f in ("m_Width", "m_Height", "m_CompleteImageSize", "m_MipCount")]
            allowed.append((fields_a["m_StreamingMipmaps"].start, "<B"))
        else:
            check(size_a[2] == size_b[2] and old_data[path_a][offset_a[2]:offset_a[2] + size_a[2]] == stored_b, "outsourced data")
        masked_a, masked_b = bytearray(raw_a), bytearray(raw_b)
        for place in allowed:
            at, length = place[0] - a.start, struct.calcsize(place[1])
            masked_a[at:at + length] = masked_b[at:at + length] = bytes(length)
        check(masked_a == masked_b, "other fields")


def silent_sound(data):
    """The game has a 128 byte long sound without content. Every sound of the scene files points to it afterwards."""
    file = SerializedFile(open_mapped(os.path.join(data, "resources.assets")), _trees)
    for obj in file.objects:
        if obj.cls == AUDIO:
            offset, size, path, fields = _reference(file, obj, companions("resources.assets"))
            if fields["m_Name"].value == b"prewarm_sound" and size[2] == 128:
                with open(os.path.join(data, path), "rb") as stream:
                    stream.seek(offset[2])
                    sound = stream.read(size[2])
                if sound[:4] == b"FSB5":
                    return sound
    raise ValueError("the silent sound was not found, this game version is not supported")
