"""Generate optional DSP meters without changing the installed voice pair."""
import argparse
from pathlib import Path
import runpy
import struct

ROOT = Path(__file__).resolve().parents[4]
graph = runpy.run_path(str(ROOT / "tests/packaging/test_meizu_voice_graph.py"))
PUSH = 0x07001007
SPLITTER = 0x07001011
TAP = 0x7D01
METER = 0x7D02
ENCODER_EDGE = (0x41AD, 1, 0x41AE, 2)
TX_EDGE = (0x4167, 1, METER, 2)


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def count_up(payload, increment):
    count, = struct.unpack_from("<I", payload)
    return words(count + increment) + payload[4:]


def instrument(image, point):
    modules, links, config = graph["graph"](image)
    _, count, size, _ = struct.unpack_from("<4I", image)
    start = 16 + 4 * count
    if (count != 8 or {TAP, METER}.intersection(modules)
            or modules.get(0x4167) != SPLITTER
            or modules.get(0x41AE) != 0x07001008
            or ENCODER_EDGE not in links):
        raise ValueError("Unexpected Meizu voice graph revision")

    # Only branch from an unused splitter port at the input. At the encoder
    # there is no free splitter, so keep its original destination on port 1.
    if point == "input":
        group, container, total = 0xB0000039, 0xE0000045, 3
        anchor = 0x4167
        new_modules = {METER: PUSH}
        ports = {METER: 0}
        edge = (0x4147, 1, anchor, 2)
        replacement = [edge, TX_EDGE]
    elif point == "post":
        group, container, total = 0xB000003F, 0xE000004D, 10
        anchor = 0x41AE
        new_modules = {TAP: SPLITTER, METER: PUSH}
        ports = {TAP: 2, METER: 0}
        edge = ENCODER_EDGE
        replacement = [(0x41AD, 1, TAP, 2), (TAP, 1, 0x41AE, 2), (TAP, 3, METER, 2)]
    else:
        raise ValueError(point)

    result = bytearray()
    changed = []
    for instance, key, data in graph["records"](image[start:start+size]):
        if key == 0x08001002 and data[4:16] == words(group, container, total):
            end = 16 + total * 8
            rows = b"".join(words(kind, iid) for iid, kind in new_modules.items())
            data = data[:12] + words(total + len(new_modules)) + data[16:end] + rows + data[end:]
            changed.append(key)
        elif key == 0x08001003 and words(anchor, 1, 0x08001015) in data:
            data = count_up(data, len(ports))
            for iid, outputs in ports.items():
                data += words(iid, 1, 0x08001015, 8, 1, outputs)
            changed.append(key)
        elif key == 0x08001004 and edge in struct.iter_unpack("<4I", data[4:]):
            edges = list(struct.iter_unpack("<4I", data[4:]))
            idx = edges.index(edge)
            if point == "input":
                edges.append(TX_EDGE)
            else:
                edges[idx:idx+1] = replacement
            data = words(len(edges)) + b"".join(words(*item) for item in edges)
            changed.append(key)
        result += words(instance, key, len(data), 0) + data + bytes(-len(data) % 8)

    new = image[:8] + words(len(result)) + image[12:start] + result + image[start+size:]
    actual, routes, params = graph["graph"](new)
    if (sorted(changed) != [0x08001002, 0x08001003, 0x08001004]
            or actual != {**modules, **new_modules}
            or routes != (links - {edge}) | set(replacement) or params != config
            or not all(graph["reaches"](actual, routes, 0x43AF, dst)
                       for dst in (0x41B0, METER))):
        raise ValueError("Failed uplink topology or calibration check")
    return new


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    for point in ("input", "post"):
        folder = args.out / point
        folder.mkdir(exist_ok=True, parents=True)
        for mode in ("earpiece", "speaker"):
            name = f"voice-{mode}.mzv"
            original = graph["PACKAGE"] / name
            if (folder / name).resolve() == original.resolve():
                parser.error("Refusing to overwrite normal firmware")
            (folder / name).write_bytes(instrument(original.read_bytes(), point))
