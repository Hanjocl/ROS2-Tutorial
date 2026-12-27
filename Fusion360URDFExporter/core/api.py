"""Scripting API for the URDF exporter, for AI assistants and scripts.

While the add-in runs it is importable from any script in Fusion:

    import urdf_exporter_api as urdf
    urdf.get_info()                    # what the active design offers, valid option values
    urdf.check()                       # pre-flight check and resulting tree, writes nothing
    urdf.export(r"D:\\Exports")         # export without any dialog

All functions work on the active design, show no dialogs, do not change the design and return
plain JSON-serialisable data. See AI_USAGE.md for the full description.
"""

import os

import config.defaults as defaults
from . import pipeline
from .geometry_filter import find_geometry_set
from .tree_walker import AssemblyTreeWalker

try:
    import adsk.core
    import adsk.fusion
except ImportError:
    adsk = None

API_VERSION = 1

_ADDIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDE_FILE = os.path.join(_ADDIN_DIR, 'guide', 'troubleshooting.html')


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _design():
    design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
    if not design:
        raise RuntimeError('No active Fusion design. Open and activate the design (Design workspace) first.')
    return design


def _log(message):
    adsk.core.Application.get().log(message)


def _occurrence_nodes(root):
    """{path: node} of every occurrence, with the same unique paths the exporter uses."""
    walker = AssemblyTreeWalker(root)
    walker.walk()
    return {path: node for path, node in walker.all_nodes.items() if path != 'root'}


def _joint_origins(root):
    """[(occurrence path or None, joint origin)]; origins in sub-components are assembly proxies."""
    found, seen = [], set()
    for collection in (getattr(root, 'jointOrigins', None), getattr(root, 'allJointOrigins', None)):
        for jo in collection or []:
            occ = getattr(jo, 'assemblyContext', None)
            key = (occ.fullPathName if occ else None, jo.name)
            token = getattr(jo, 'entityToken', None) or key
            if token not in seen:
                seen.add(token)
                found.append((key[0], jo))
    return found


def _one_match(matches, what, value, choices):
    if len(matches) == 1:
        return matches[0]
    shown = ', '.join(repr(c) for c in choices[:20]) + (', ...' if len(choices) > 20 else '')
    if not matches:
        raise ValueError(f'{what} {value!r} not found. Available: {shown or "none"}')
    raise ValueError(f'{what} {value!r} is ambiguous ({len(matches)} matches). Use one of: {shown}')


def _find_root_component(root, value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError('root_component must be an occurrence path or name, for example "Chassis:1".')
    nodes = _occurrence_nodes(root)
    if value in nodes:
        return nodes[value].occurrence
    paths = [p for p, n in nodes.items() if n.name == value]
    return nodes[_one_match(paths, 'root_component', value, paths or [p for p, n in nodes.items() if n.depth == 1])].occurrence


def _find_base_origin(root, value):
    if value is None:
        return None
    if isinstance(value, str):
        value = {'joint_origin': value}
    if not isinstance(value, dict) or 'joint_origin' not in value or set(value) - {'joint_origin', 'occurrence'}:
        raise ValueError('base_origin must be a joint origin name or '
                         '{"joint_origin": name, "occurrence": path}; use occurrence None for the top level.')
    origins = _joint_origins(root)
    matches = [(path, jo) for path, jo in origins
               if jo.name == value['joint_origin'] and ('occurrence' not in value or path == value['occurrence'])]
    choices = [{'joint_origin': jo.name, 'occurrence': path} for path, jo in (matches or origins)]
    return _one_match(matches, 'base_origin', value, choices)[1]


def _choice(name, value, valid):
    if value not in valid:
        raise ValueError(f'{name} must be one of {list(valid)}, not {value!r}.')
    return value


def _naming(value):
    if value is None:
        return defaults.DEFAULT_JOINT_NAMING_PATTERN
    if not isinstance(value, str) or not value.strip():
        raise ValueError('joint_naming must be a pattern such as "{branch_name}_c{chain}_l{level}".')
    return value.strip()


def _describe(analysis):
    """Pre-flight findings and the link/joint tree as plain data."""
    links, joints = analysis.links, analysis.joints
    children = {j.child_link for j in joints}
    preflight = analysis.preflight
    return {
        'summary': preflight.summary_line(),
        'issues': [i.to_dict() for i in preflight.issues],
        'guide_file': GUIDE_FILE,
        'geometry_set': ({'exported_bodies': analysis.geometry[0], 'total_bodies': analysis.geometry[1]}
                         if analysis.geometry else None),
        'root_links': [l.name for l in links if l.name not in children],
        'links': [{'name': l.name, 'bodies': len(l.bodies)} for l in links],
        'joints': [{
            'name': j.name,
            'type': j.joint_type,
            'parent': j.parent_link,
            'child': j.child_link,
            'origin_xyz_m': [round(v, 6) for v in j.origin_xyz],
            'origin_rpy_rad': [round(v, 6) for v in j.origin_rpy],
            'axis': list(j.axis),
            'limits': dict(j.limits),
        } for j in joints],
    }


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------
def get_info():
    """What the active design offers for export, and the valid option values."""
    design = _design()
    root = design.rootComponent
    return {
        'api_version': API_VERSION,
        'design': root.name,
        'default_robot_name': pipeline.clean_robot_name(root.name),
        'top_level_occurrences': [
            {'path': path, 'grounded': bool(node.is_grounded)}
            for path, node in _occurrence_nodes(root).items() if node.depth == 1
        ],
        'joint_origins': [{'joint_origin': jo.name, 'occurrence': path} for path, jo in _joint_origins(root)],
        'has_geometry_set': find_geometry_set(design) is not None,
        'defaults': {
            'mesh_quality': defaults.DEFAULT_MESH_QUALITY,
            'joint_naming': defaults.DEFAULT_JOINT_NAMING_PATTERN,
            'skip_invisible': defaults.DEFAULT_SKIP_INVISIBLE,
            'inertia_visible_only': defaults.DEFAULT_INERTIA_VISIBLE_ONLY,
        },
        'valid': {
            'mesh_quality': list(defaults.MESH_QUALITIES),
            'joint_naming': [p for p, _ in defaults.JOINT_NAMING_PRESETS if p != 'Custom'],
        },
    }


def check(root_component=None, base_origin=None, joint_naming=None):
    """Run the pre-flight check and return its issues and the resulting tree. Writes no files."""
    root = _design().rootComponent
    analysis = pipeline.analyze(root, _find_root_component(root, root_component),
                                _find_base_origin(root, base_origin), _naming(joint_naming))
    result = {'ok': not analysis.preflight.has_errors}
    result.update(_describe(analysis))
    return result


def export(folder, robot_name=None, root_component=None, base_origin=None, mesh_quality=None,
           joint_naming=None, skip_invisible=None, inertia_visible_only=None,
           overwrite=True, ignore_errors=False):
    """Export the active design as <folder>/<robot_name>/<robot_name>.urdf plus STL meshes.

    With pre-flight errors nothing is written and 'ok' is False, unless ignore_errors is True.
    """
    # Check every argument before the slow part
    if not isinstance(folder, str) or not os.path.isabs(folder):
        raise ValueError('folder must be an absolute path.')
    quality = _choice('mesh_quality', defaults.DEFAULT_MESH_QUALITY if mesh_quality is None else mesh_quality,
                      defaults.MESH_QUALITIES)
    naming = _naming(joint_naming)
    skip_invisible = defaults.DEFAULT_SKIP_INVISIBLE if skip_invisible is None else skip_invisible
    if inertia_visible_only is None:
        inertia_visible_only = defaults.DEFAULT_INERTIA_VISIBLE_ONLY
    for name, value in (('skip_invisible', skip_invisible), ('inertia_visible_only', inertia_visible_only),
                        ('overwrite', overwrite), ('ignore_errors', ignore_errors)):
        _choice(name, value, (True, False))

    design = _design()
    root = design.rootComponent
    name = pipeline.clean_robot_name(root.name if robot_name is None else robot_name)
    package = os.path.join(folder, name)
    urdf_path = os.path.join(package, f'{name}.urdf')
    if not overwrite and os.path.exists(urdf_path):
        raise ValueError(f'{urdf_path} already exists. Use overwrite=True or another robot_name or folder.')

    analysis = pipeline.analyze(root, _find_root_component(root, root_component),
                                _find_base_origin(root, base_origin), naming)
    if analysis.preflight.has_errors and not ignore_errors:
        result = {'ok': False, 'exported': False, 'package': package, 'urdf': None}
        result.update(_describe(analysis))
        return result

    pipeline.write_package(design, analysis, name, package, mesh_quality=quality,
                           skip_invisible=skip_invisible, inertia_visible_only=inertia_visible_only, log=_log)

    result = {
        'ok': True,
        'exported': True,
        'package': package,
        'urdf': urdf_path,
        'diagnostics': os.path.join(package, pipeline.DIAGNOSTICS_FILENAME),
    }
    result.update(_describe(analysis))
    for entry, link in zip(result['links'], analysis.links):
        # Frames without geometry have no inertial element in the URDF
        entry['mass_kg'] = None if getattr(link, 'is_virtual', False) else round(link.mass, 6)
        entry['mesh'] = link.visual_mesh_path or None
    result['total_mass_kg'] = round(sum(e['mass_kg'] or 0.0 for e in result['links']), 6)
    return result
