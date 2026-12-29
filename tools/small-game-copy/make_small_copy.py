#!/usr/bin/env python3
"""Builds a small copy of your own SPT folder for a Fika headless client. The original folder is only read.

    python make_small_copy.py SPT_FOLDER NEW_FOLDER [--processes 4]
"""
import argparse
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor

try:
    import bundles
    import scenes
    import unity
except ImportError as error:
    sys.exit(f"{error}\nPlease install the two needed packages first: python -m pip install numpy lz4")

GAME_DATA = "EscapeFromTarkov_Data"
# Not needed without picture and sound, relative to the game data folder
LEFT_OUT = {os.path.join("StreamingAssets", name) for name in ("Culling_Data", "AudioBakeData", "Grass", "Intro", "Ranks", "Video", "Acoustics")}
LEFT_OUT |= {os.path.join("Plugins", "x86_64", name) for name in ("VuplexWebViewChromium", "nvngx_dlss.dll")}
NEEDED_SPACE = 25 * 10**9
MARKER = "UNFINISHED - delete this folder.txt"


def files_below(folder, left_out=()):
    for base, folders, names in os.walk(folder, followlinks=True):
        inside = os.path.relpath(base, folder)
        path = lambda name: os.path.normpath(os.path.join(inside, name))
        folders[:] = [name for name in folders if path(name) not in left_out]
        for name in names:
            if path(name) not in left_out:
                yield path(name)


def size_of(folder):
    return sum(os.path.getsize(os.path.join(folder, name)) for name in files_below(folder))


def copy(source, target, name):
    path = os.path.join(target, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(os.path.join(source, name), path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", metavar="SPT_FOLDER", help="folder that contains EscapeFromTarkov.exe")
    parser.add_argument("target", metavar="NEW_FOLDER", help="new or empty folder for the small copy")
    parser.add_argument("--processes", type=int, default=min(4, os.cpu_count() or 1), help="how many files at the same time (default: up to 4)")
    options = parser.parse_args()
    source, target = os.path.realpath(options.source), os.path.realpath(options.target)
    data, new_data = os.path.join(source, GAME_DATA), os.path.join(target, GAME_DATA)
    if not os.path.isfile(os.path.join(source, "EscapeFromTarkov.exe")) or not os.path.isdir(data):
        sys.exit(f"No game found in {source}. Please name the folder that contains EscapeFromTarkov.exe.")
    same_drive = os.path.splitdrive(source)[0].lower() == os.path.splitdrive(target)[0].lower()
    if same_drive and os.path.commonpath([source, target]) in (source, target):
        sys.exit("The new folder must not be inside the SPT folder, or the other way round.")
    if os.path.isdir(target) and os.listdir(target):
        sys.exit(f"{target} is not empty. Please choose a new folder.")
    parent = target
    while not os.path.isdir(parent):
        parent = os.path.dirname(parent)
    above = parent
    while True:  # also finds the SPT folder under another name, for example through a network drive
        if os.path.samefile(above, source):
            sys.exit("The new folder must not be inside the SPT folder.")
        if above == os.path.dirname(above):
            break
        above = os.path.dirname(above)
    if os.name == "nt" and len(target) > 50:
        sys.exit("The path of the new folder is too long for Windows. Please use a short one, for example D:\\SPT-small.")
    if shutil.disk_usage(parent).free < NEEDED_SPACE:
        sys.exit(f"Not enough free space for {target}: {NEEDED_SPACE // 10**9} GB are needed while it is being built.")

    os.makedirs(new_data, exist_ok=True)
    marker = os.path.join(target, MARKER)
    open(marker, "w").close()
    try:
        build(source, target, data, new_data, max(1, options.processes))
    except (Exception, KeyboardInterrupt) as error:
        sys.exit(f"\nStopped: {type(error).__name__}: {error}\nThe copy is not finished. Your SPT folder was not changed. "
                 f"Please delete {target} and start again.")
    os.remove(marker)
    print("This copy only works for a headless client. It contains game files: do not share it.")


def build(source, target, data, new_data, processes):
    start, kept = time.time(), []
    step = lambda text: print(f"[{time.time() - start:5.0f} s] {text}", flush=True)
    windows = os.path.join("StreamingAssets", "Windows")
    source_bundles, new_bundles = os.path.join(data, windows), os.path.join(new_data, windows)
    done = set()

    step("Reading the field lists from the game's bundles")
    wanted = {unity.TEXTURE, unity.CUBEMAP, unity.MESH, unity.AUDIO}
    trees = unity.collect_trees(source_bundles, wanted)
    scenes.set_trees(trees)
    silence = scenes.silent_sound(data)
    with ProcessPoolExecutor(processes, initializer=scenes.set_trees, initargs=(trees,)) as pool:
        step("Looking for meshes that only the graphics card needs")
        names = scenes.scene_files(data)
        meshes = dict(pool.map(scenes.list_meshes, [(data, name) for name in names], chunksize=8))
        picture, other = set(), set()
        for seen, protected in pool.map(scenes.find_mesh_users, [(data, name, meshes) for name in names + ["globalgamemanagers.assets"]]):
            picture |= seen
            other |= protected
        removable = {name: set() for name in names}
        for name, ident in picture - other:
            removable[name].add(ident)
        step(f"Shrinking {len(names)} scene files")
        for name, written, problem in pool.map(scenes.shrink, [(data, new_data, name, removable[name], silence) for name in names]):
            done.update(written)
            if problem:
                kept.append((name, problem))
        paths = sorted(unity.bundle_paths(source_bundles), key=lambda p: -os.path.getsize(os.path.join(source_bundles, p)))
        step(f"Shrinking {len(paths)} bundles")
        for i, (name, size, problem) in enumerate(pool.map(bundles.shrink, [(source_bundles, new_bundles, p) for p in paths]), 1):
            if problem:
                kept.append((os.path.join(windows, name), problem))
            else:
                done.add(os.path.join(windows, name))
            if i % 1000 == 0:
                step(f"  {i} of {len(paths)}")

    step("Copying the files that stay as they are")
    for name in files_below(data, LEFT_OUT):
        if name not in done:
            copy(data, new_data, name)
    for name in files_below(source, {GAME_DATA, "Logs", "BsgLauncher"}):
        if not name.endswith(".log"):  # *.spt-bak must stay: Fika Headless Manager patches the game from these files
            copy(source, target, name)

    for name, problem in kept:
        print(f"  kept in full size: {name} ({problem})")
    step(f"Done: {size_of(source) / 1e9:.1f} GB -> {size_of(target) / 1e9:.1f} GB, {len(done)} files shrunk and checked, {len(kept)} kept in full size")


if __name__ == "__main__":
    main()
