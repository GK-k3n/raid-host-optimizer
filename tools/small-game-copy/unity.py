"""Reads Unity SerializedFiles (format 22 and 23) and UnityFS bundles. Nothing here writes to the game folder."""
import mmap
import os
import struct
from collections import namedtuple

import lz4.block

TEXTURE, CUBEMAP, MESH, AUDIO, TEXTURE_ARRAY, CUBEMAP_ARRAY, VIDEO = 28, 89, 43, 83, 187, 188, 329

# Strings that Unity does not store in a type tree because every Unity build knows them. The order matters.
_COMMON = (
    "AABB|AnimationClip|AnimationCurve|AnimationState|Array|Base|BitField|bitset|bool|char|ColorRGBA|Component|data|deque|double|"
    "dynamic_array|FastPropertyName|first|float|Font|GameObject|Generic Mono|GradientNEW|GUID|GUIStyle|int|list|long long|map|"
    "Matrix4x4f|MdFour|MonoBehaviour|MonoScript|m_ByteSize|m_Curve|m_EditorClassIdentifier|m_EditorHideFlags|m_Enabled|"
    "m_ExtensionPtr|m_GameObject|m_Index|m_IsArray|m_IsStatic|m_MetaFlag|m_Name|m_ObjectHideFlags|m_PrefabInternal|"
    "m_PrefabParentObject|m_Script|m_StaticEditorFlags|m_Type|m_Version|Object|pair|PPtr<Component>|PPtr<GameObject>|"
    "PPtr<Material>|PPtr<MonoBehaviour>|PPtr<MonoScript>|PPtr<Object>|PPtr<Prefab>|PPtr<Sprite>|PPtr<TextAsset>|PPtr<Texture>|"
    "PPtr<Texture2D>|PPtr<Transform>|Prefab|Quaternionf|Rectf|RectInt|RectOffset|second|set|short|size|SInt16|SInt32|SInt64|"
    "SInt8|staticvector|string|TextAsset|TextMesh|Texture|Texture2D|Transform|TypelessData|UInt16|UInt32|UInt64|UInt8|"
    "unsigned int|unsigned long long|unsigned short|vector|Vector2f|Vector3f|Vector4f|m_ScriptingClassIdentifier|Gradient|Type*|"
    "int2_storage|int3_storage|BoundsInt|m_CorrespondingSourceObject|m_PrefabInstance|m_PrefabAsset|FileSize|Hash128|"
    "RenderingLayerMask|fixed_array|EntityId|LoadableReference"
).replace("|", "\0").encode() + b"\0"

_FORMAT = {
    "SInt8": "b", "UInt8": "B", "char": "B", "bool": "B", "SInt16": "h", "short": "h", "UInt16": "H", "unsigned short": "H",
    "int": "i", "SInt32": "i", "Type*": "i", "unsigned int": "I", "UInt32": "I", "SInt64": "q", "long long": "q",
    "UInt64": "Q", "unsigned long long": "Q", "FileSize": "Q", "float": "f", "double": "d",
}

Obj = namedtuple("Obj", "id start size type entry cls")
Type = namedtuple("Type", "cls hash tree")
Field = namedtuple("Field", "start size value")
Node = namedtuple("Node", "start size flags name")


class TreeNode:
    __slots__ = ("type", "name", "size", "is_array", "align", "children", "fixed")


def _parse_tree(data, pos):
    count, text_size = struct.unpack_from("<ii", data, pos)
    pos += 8
    text = bytes(data[pos + count * 32:pos + count * 32 + text_size])

    def string(offset):
        source, offset = (_COMMON, offset & 0x7FFFFFFF) if offset & 0x80000000 else (text, offset)
        return source[offset:source.index(b"\0", offset)].decode()

    root, stack = None, []
    for i in range(count):
        _, level, flags, type_offset, name_offset, size, _, meta, _ = struct.unpack_from("<HBBIIiiIQ", data, pos + 32 * i)
        node = TreeNode()
        node.type, node.name, node.size = string(type_offset), string(name_offset), size
        node.is_array, node.align, node.children = bool(flags & 1), bool(meta & 0x4000), []
        del stack[level:]
        if level:
            stack[-1].children.append(node)
        else:
            root = node
        stack.append(node)
    _set_fixed(root)
    return root, pos + count * 32 + text_size


def _set_fixed(node):
    """Size in bytes if the node always has the same size and no padding inside, otherwise None."""
    sizes = [_set_fixed(child) for child in node.children]
    if node.is_array or node.type == "TypelessData" or node.align:
        node.fixed = None
    elif not node.children:
        node.fixed = node.size if node.size >= 0 else None
    else:
        node.fixed = None if None in sizes else sum(sizes)
    return node.fixed


class SerializedFile:
    def __init__(self, data, trees=None):
        """trees: {type hash: tree} for files that come without type trees"""
        self.data, self._pos = data, 48
        version = struct.unpack_from(">I", data, 8)[0]
        if version not in (22, 23) or data[16]:
            raise ValueError(f"unknown file format {version}")
        self.version = version
        _, self.size, self.data_start = struct.unpack_from(">IQQ", data, 20)
        self._text()
        self._int()
        self._has_trees = data[self._pos]
        self._pos += 1
        self.types = [self._type(trees or {}) for _ in range(self._int())]
        self.objects = []
        for _ in range(self._int()):
            self._pos = (self._pos + 3) & ~3
            ident, offset, size, kind = struct.unpack_from("<qqII", data, self._pos)
            self.objects.append(Obj(ident, self.data_start + offset, size, kind, self._pos, self.types[kind].cls))
            self._pos += 24
        for _ in range(self._int()):
            self._int()
            self._pos = ((self._pos + 3) & ~3) + 8
        self.externals = []
        for _ in range(self._int()):
            self._text()
            self._pos += 20
            self.externals.append(self._text())

    def _int(self):
        self._pos += 4
        return struct.unpack_from("<i", self.data, self._pos - 4)[0]

    def _text(self):
        start = self._pos
        while self.data[self._pos]:
            self._pos += 1
        self._pos += 1
        return bytes(self.data[start:self._pos - 1]).decode("utf-8", "replace")

    def _type(self, trees):
        cls = self._int()
        self._pos += 3 + (16 if cls == 114 else 0)
        digest = bytes(self.data[self._pos:self._pos + 16])
        self._pos += 16
        tree = trees.get(digest)
        if self._has_trees:
            if self.version >= 23:
                self._pos += 16
                length = self._int()
                end = self._pos + length
                if length:
                    tree = (self._pos + 8, None)
                self._pos = end
            else:
                tree, self._pos = _parse_tree(self.data, self._pos)
            count = self._int()
            self._pos += 4 * count
        return Type(cls, digest, tree)

    def tree(self, kind):
        entry = self.types[kind]
        if isinstance(entry.tree, tuple):  # read it only when it is needed
            entry = entry._replace(tree=_parse_tree(self.data, entry.tree[0])[0])
            self.types[kind] = entry
        if entry.tree is None:
            raise ValueError(f"no field list for class {entry.cls}")
        return entry.tree

    def fields(self, obj, wanted=None):
        """{path: Field} of an object, positions are positions in the file. Fails if the object does not fit to the last byte."""
        result, data, first, end = {}, self.data, obj.start, obj.start + obj.size

        def walk(node, pos, path, keep):
            if node.is_array or node.type == "TypelessData":
                count = struct.unpack_from("<i", data, pos)[0]
                element = node.children[1]
                if count < 0:
                    raise ValueError("negative length")
                if keep:
                    result[path + ".n"] = Field(pos, 4, count)
                pos += 4
                if element.fixed is not None:
                    size = count * element.fixed
                    if keep:
                        small = element.fixed == 1 and count < 65536
                        result[path] = Field(pos, size, bytes(data[pos:pos + size]) if small else None)
                    pos += size
                else:
                    for i in range(count):
                        pos = walk(element, pos, f"{path}[{i}]", False)
            elif not node.children:
                if keep and node.type in _FORMAT:
                    result[path] = Field(pos, node.size, struct.unpack_from("<" + _FORMAT[node.type], data, pos)[0])
                pos += node.size
            elif node.fixed is not None and not keep:
                pos += node.fixed
            else:
                for child in node.children:
                    name = path if child.type == "Array" else f"{path}.{child.name}" if path else child.name
                    pos = walk(child, pos, name, keep)
            if node.align:
                pos = first + ((pos - first + 3) & ~3)
            if pos > end:
                raise ValueError("object is longer than expected")
            return pos

        pos = first
        for child in self.tree(obj.type).children:
            pos = walk(child, pos, child.name, wanted is None or child.name in wanted)
        if pos != end:
            raise ValueError("object is shorter than expected")
        return result


def open_mapped(path):
    with open(path, "rb") as file:
        return mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)


def compress(data):
    return lz4.block.compress(data, mode="high_compression", compression=9, store_size=False)


def _unpack(data, size, method):
    if method == 0:
        return bytes(data)
    if method in (2, 3):
        return lz4.block.decompress(bytes(data), uncompressed_size=size)
    raise ValueError(f"unknown compression {method}")


class Bundle:
    """.data is the unpacked content, .nodes the files in it"""

    def __init__(self, path):
        raw = self.raw = open_mapped(path)
        if raw[:8] != b"UnityFS\0":
            raise ValueError("not a UnityFS bundle")
        version = struct.unpack_from(">I", raw, 8)[0]
        end = raw.find(b"\0", raw.find(b"\0", 12) + 1) + 1
        self.head = raw[:end]
        size, packed, unpacked, flags = struct.unpack_from(">QIII", raw, end)
        if version != 8 or size != len(raw) or flags & 0x1C0 != 0x40:
            raise ValueError("unknown bundle format")
        pos = (end + 20 + 15) & ~15
        info = _unpack(raw[pos:pos + packed], unpacked, flags & 63)
        pos += packed
        if flags & 0x200:
            pos = (pos + 15) & ~15
        self.hash = info[:16]
        count = struct.unpack_from(">I", info, 16)[0]
        blocks = [struct.unpack_from(">IIH", info, 20 + 10 * i) for i in range(count)]
        at = 20 + 10 * count
        self.nodes = []
        count = struct.unpack_from(">I", info, at)[0]
        at += 4
        for _ in range(count):
            start, length, node_flags = struct.unpack_from(">QQI", info, at)
            stop = info.index(b"\0", at + 20)
            self.nodes.append(Node(start, length, node_flags, info[at + 20:stop].decode()))
            at = stop + 1
        if pos + sum(block[1] for block in blocks) != size:
            raise ValueError("block list does not fit")
        if len(blocks) == 1 and blocks[0][2] & 63 == 0:
            self.data = memoryview(raw)[pos:pos + blocks[0][0]]
            return
        content, at = bytearray(sum(block[0] for block in blocks)), 0
        for length, stored, block_flags in blocks:
            content[at:at + length] = _unpack(raw[pos:pos + stored], length, block_flags & 63)
            pos += stored
            at += length
        self.data = memoryview(content)


def bundle_paths(folder):
    return sorted(os.path.relpath(os.path.join(base, name), folder)
                  for base, _, names in os.walk(folder) for name in names if not name.endswith(".json"))


def collect_trees(folder, classes):
    """Field lists of the given classes, taken from the game's own bundles: {type hash: tree}"""
    found, trees = set(), {}
    for path in bundle_paths(folder):
        try:
            bundle = Bundle(os.path.join(folder, path))
        except ValueError:
            continue
        for node in bundle.nodes:
            if node.flags & 4:
                file = SerializedFile(bundle.data[node.start:node.start + node.size])
                for i, entry in enumerate(file.types):
                    if entry.cls in classes and entry.tree and entry.hash not in trees:
                        trees[entry.hash] = file.tree(i)
                        found.add(entry.cls)
        if found == set(classes):
            break
    return trees


# bytes per 4x4 block and per pixel, by Unity TextureFormat
_BLOCK = {10: 8, 26: 8, 12: 16, 24: 16, 25: 16, 27: 16}
_PIXEL = {1: 1, 63: 1, 3: 3, 4: 4, 5: 4, 14: 4, 7: 2, 13: 2, 2: 2, 9: 2, 15: 2, 16: 4, 17: 8, 18: 4, 19: 8, 20: 16, 22: 4, 62: 2, 72: 4,
          73: 6, 74: 8}


def _level_size(width, height, fmt):
    return ((width + 3) // 4) * ((height + 3) // 4) * _BLOCK[fmt] if fmt in _BLOCK else width * height * _PIXEL[fmt]


def tiny_size(fields, stored):
    """Bytes per face of the texture at 4x4 without mipmaps, or 0 if the texture must stay as it is."""
    get = lambda name: fields[name].value
    width, height, fmt, faces = get("m_Width"), get("m_Height"), get("m_TextureFormat"), get("m_ImageCount")
    if fmt not in _BLOCK and fmt not in _PIXEL or get("m_IsReadable") or get("image data.n") or width * height <= 16 or faces not in (1, 6):
        return 0
    full, w, h = 0, width, height
    for _ in range(get("m_MipCount")):
        full += _level_size(w, h, fmt)
        w, h = max(1, w // 2), max(1, h // 2)
    return _level_size(4, 4, fmt) if full == get("m_CompleteImageSize") and full * faces == stored else 0
