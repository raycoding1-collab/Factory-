"""Command-line shim that gives the bpy module Blender's CLI shape.

Supported:  blender [-b] [file.blend] [-P script.py] [-- args...]
            blender --version
"""
import os
import runpy
import sys


def main(argv):
    if "--version" in argv:
        import bpy
        print("Blender", bpy.app.version_string)
        return 0
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    blend, script = None, None
    it = iter(argv)
    for a in it:
        if a in ("-b", "--background"):
            continue
        if a in ("-P", "--python"):
            script = next(it)
        elif a.endswith(".blend"):
            blend = a
    import bpy  # noqa: F401  (initialises Blender)
    if blend:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
    if script:
        script = os.path.abspath(script)
        sys.argv = [script, "--"] + extra
        sys.path.insert(0, os.path.dirname(script))
        runpy.run_path(script, run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
