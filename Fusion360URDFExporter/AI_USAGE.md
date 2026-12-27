# URDF Exporter - use by an AI assistant or script

This file is written for an AI assistant (or anyone scripting Fusion) that should check or
export a robot assembly as URDF with this add-in.

## Calling the API

The add-in must be running (Utilities > Scripts and Add-ins > Fusion360URDFExporter). Run a
Python script inside Fusion, for example through the Fusion MCP `script` tool, with the robot
assembly open and active:

```python
import json
import urdf_exporter_api as urdf

def run(_context: str):
    print(json.dumps(urdf.check()))
```

If `import urdf_exporter_api` fails, the add-in isn't running: ask the user to start it.

No dialogs are shown and the design is not changed. Wrong arguments raise `ValueError` or
`RuntimeError` with a message that says what to fix and which values are available.

## Recommended steps

1. `get_info()`: see the components, joint origins and valid options.
2. `check(...)`: look at `issues`, `root_links` and `joints`. Is every joint the user expects there?
3. Tell the user about errors and warnings. Fix the design only if they ask you to.
4. `export(folder, ...)` with the **same** `root_component`, `base_origin` and `joint_naming`.
5. Report `urdf`, the warnings and any implausible `mass_kg`. Masses come from the materials
   set in Fusion, or from the attribute `URDF` / `mass_kg` on a top-level occurrence if it has one.

## get_info()

```python
{"api_version": 1, "design": "Robot v12", "default_robot_name": "robot_v12",
 "top_level_occurrences": [{"path": "Chassis:1", "grounded": True}, ...],
 "joint_origins": [{"joint_origin": "base_link", "occurrence": None},      # None: top level
                   {"joint_origin": "Mount", "occurrence": "Arm:1+Hand:1"}],
 "has_geometry_set": False,          # see "Main geometry only"
 "defaults": {...}, "valid": {"mesh_quality": [...], "joint_naming": [...]}}
```

## check(root_component=None, base_origin=None, joint_naming=None)

Runs the pre-flight check and builds the link/joint tree. Writes no files.

```python
{"ok": True,                         # False if there are errors
 "summary": "Pre-flight check: 0 error(s), 2 warning(s), 4 note(s).",
 "issues": [{"severity": "warning", "code": "DETACHED_SUBTREES", "title": "...",
             "detail": "...", "items": ["shell_link"], "anchor": "detached-subtrees"}],
 "guide_file": "...\\guide\\troubleshooting.html",
 "geometry_set": None,
 "root_links": ["base_link"],        # a valid URDF has exactly one
 "links": [{"name": "base_link", "bodies": 120}, ...],
 "joints": [{"name": "leg_1_c1_l1", "type": "revolute", "parent": "base_link", "child": "coxa_link",
             "origin_xyz_m": [...], "origin_rpy_rad": [...], "axis": [0, 0, 1], "limits": {...}}]}
```

`severity` is `error`, `warning` or `info`. For the cause and fix of an issue, read the section
of `guide_file` whose `id` is the issue's `anchor`.

## export(folder, ...)

Writes `<folder>/<robot_name>/` with `<robot_name>.urdf`, `meshes/` and
`urdf_export_diagnostics.txt`.

| Argument | Meaning | Default |
|---|---|---|
| `folder` | absolute path, created if needed | required |
| `robot_name` | package, file and robot name; cleaned to `a-z 0-9 _` | design name |
| `root_component` | occurrence that is the base link: path (`"Arm:1+Base:1"`) or unique name. Parts outside it that aren't jointed to it are left out | grounded component, else the assembly root |
| `base_origin` | joint origin that is the URDF origin: name, or `{"joint_origin": name, "occurrence": path or None}` if the name isn't unique | base component origin |
| `mesh_quality` | `Low`, `Medium` or `High` | `Medium` |
| `joint_naming` | pattern with `{branch_name}`, `{chain}`, `{level}`, `{type}`, `{child_link}` | `{branch_name}_c{chain}_l{level}` |
| `skip_invisible` | leave hidden bodies out of the meshes | `True` |
| `inertia_visible_only` | leave hidden bodies out of mass and inertia | `False` |
| `overwrite` | replace an existing URDF of this name; `False` raises an error instead | `True` |
| `ignore_errors` | export even if the pre-flight check finds errors | `False` |

Returns the same data as `check()` plus:

```python
{"ok": True, "exported": True, "package": "D:\\Exports\\robot", "urdf": "D:\\Exports\\robot\\robot.urdf",
 "diagnostics": "...", "total_mass_kg": 12.3,
 "links": [{"name": "base_link", "bodies": 120, "mass_kg": 9.1, "mesh": "meshes/visual/base_link.stl"}]}
```

- With pre-flight errors nothing is written: `ok` and `exported` are `False` and `issues` says why.
  Use `ignore_errors=True` only if the user agrees.
- `mass_kg` is `None` for pure frames (unused joint origins).
- `mesh` is `None` for frames without geometry and for links whose bodies are all hidden.
- Fusion is blocked while exporting. Large assemblies can take minutes, longer than some tools
  wait. If the call times out, check later whether the `.urdf` file has a new date (it is
  written last) before you start the export again.
- Files of links that no longer exist are not deleted from an existing package.

## Main geometry only

If the design has a selection set named `URDF_Geometry`, only the bodies (or components) in it
are used for meshes and inertia, hidden or not, and `skip_invisible` and `inertia_visible_only`
have no effect. `geometry_set` then gives `exported_bodies` and `total_bodies`. This speeds up the export of
detailed assemblies a lot. Masses then count only those bodies,
plus the parts with a `mass_kg` attribute.
