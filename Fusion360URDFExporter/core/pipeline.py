"""The URDF export pipeline, without any user interface.

Used by both the Export URDF dialog and the scripting API (core/api.py), so they always
produce the same result:

    analysis = analyze(root_component, ...)      # no files written
    write_package(design, analysis, ...)         # meshes, inertia, URDF, diagnostics

Both take an optional progress(message, percent) callback. Returning False from it cancels
the export (raises ExportCancelled).
"""

import os
import re

from config.defaults import (
    DEFAULT_INERTIA_VISIBLE_ONLY,
    DEFAULT_JOINT_NAMING_PATTERN,
    DEFAULT_MESH_QUALITY,
    DEFAULT_SKIP_INVISIBLE,
)
from .diagnostics import generate_diagnostic_report
from .geometry_filter import filter_link_bodies
from .inertial_calc import InertialCalculator
from .joint_analyzer import JointAnalyzer
from .kinematic_builder import KinematicTreeBuilder
from .mesh_exporter import MeshExporter
from .preflight import PreflightResult, collect_issues
from .rigid_resolver import RigidGroupResolver
from .transform_utils import (
    extract_joint_origin_world_frame,
    get_world_transform,
    get_world_transform_as_list,
)
from .tree_walker import AssemblyTreeWalker
from .urdf_writer import URDFWriter

DIAGNOSTICS_FILENAME = 'urdf_export_diagnostics.txt'


class ExportCancelled(Exception):
    """The progress callback asked to stop."""


class Analysis:
    """Everything the analysis steps produced for one design."""
    def __init__(self, walker, analyzer, joint_infos, resolver, builder, preflight, selected_root_occ,
                 geometry=None):
        self.walker = walker
        self.analyzer = analyzer
        self.joint_infos = joint_infos
        self.resolver = resolver
        self.builder = builder
        self.preflight = preflight
        self.selected_root_occ = selected_root_occ
        # (kept, total) bodies if the design has a 'URDF_Geometry' selection set, else None
        self.geometry = geometry

    @property
    def links(self):
        return self.builder.links

    @property
    def joints(self):
        return self.builder.joints


def clean_robot_name(name):
    """Robot name as used for the package folder, the .urdf file and the <robot> element."""
    return re.sub(r'[^a-zA-Z0-9_]', '_', name or '').strip('_').lower() or 'robot'


def _report(progress, message, percent):
    if progress is not None and progress(message, percent) is False:
        raise ExportCancelled()


def analyze(root_component, selected_root_occ=None, selected_base_jo=None, naming_pattern=None, progress=None):
    """Build the kinematic tree and run the pre-flight check. Writes no files."""
    # Base frame (cm). Joint origins from sub-components are proxies, so their transform is
    # already in world space; root joint origins are in root (= world) space.
    base_frame = None
    if selected_base_jo is not None:
        base_frame = extract_joint_origin_world_frame(selected_base_jo)
    elif selected_root_occ is not None:
        base_frame = get_world_transform_as_list(selected_root_occ)

    _report(progress, 'Step 1/7: Scanning assembly structure and occurrences...', 8)
    walker = AssemblyTreeWalker(root_component, selected_base_occ=selected_root_occ)
    walker.walk()

    _report(progress, 'Step 2/7: Analyzing joints and kinematic motion...', 16)
    analyzer = JointAnalyzer(root_component, tree_nodes=walker.all_nodes)
    joint_infos = analyzer.analyze_all(selected_base_origin=selected_base_jo)

    # Moving children of joints must not be merged across their joint
    _report(progress, 'Step 3/7: Resolving rigid groups and rigid joints...', 24)
    protected = {ji.child_link_path for ji in joint_infos if ji.child_link_path}
    resolver = RigidGroupResolver(root_component, walker.all_nodes, base_node=walker.base_node,
                                  protected_paths=protected)
    resolver.resolve()

    _report(progress, 'Step 4/7: Building kinematic tree and coordinate frames...', 32)
    builder = KinematicTreeBuilder(
        walker.all_nodes, joint_infos, base_node=walker.base_node,
        base_origin_world_frame=base_frame,
        naming_pattern=naming_pattern or DEFAULT_JOINT_NAMING_PATTERN
    )
    builder.build()

    # Only the bodies in the 'URDF_Geometry' selection set, if the design has one
    geometry = filter_link_bodies(builder.links, getattr(root_component, 'parentDesign', None))

    issues = collect_issues(root_component, walker, analyzer, joint_infos, resolver, builder,
                            selected_root_occ=selected_root_occ)
    preflight = PreflightResult(issues, walker, analyzer, joint_infos, resolver, builder)
    return Analysis(walker, analyzer, joint_infos, resolver, builder, preflight, selected_root_occ, geometry)


def _link_frames(analysis):
    """{link name: world frame} with the occurrence transform where a link has no frame of its own."""
    link_to_node = {}
    for path, node in analysis.walker.all_nodes.items():
        if not node.is_merged:
            link = analysis.builder._link_map.get(path)
            if link:
                link_to_node[link.name] = node
    if analysis.walker.base_node:
        link_to_node['base_link'] = analysis.walker.base_node

    frames = {}
    for link in analysis.links:
        frame = link.frame_world_transform
        if frame is None:
            node = link_to_node.get(link.name)
            if node and node.occurrence:
                frame = get_world_transform(node.occurrence)
        frames[link.name] = frame
    return frames


def write_package(design, analysis, robot_name, pkg_dir, mesh_quality=DEFAULT_MESH_QUALITY,
                  skip_invisible=DEFAULT_SKIP_INVISIBLE, inertia_visible_only=DEFAULT_INERTIA_VISIBLE_ONLY,
                  progress=None, log=None):
    """Write diagnostics, meshes and the URDF into pkg_dir. Returns the .urdf path."""
    if analysis.geometry:
        # The selection set decides what is exported, hidden or not
        skip_invisible = inertia_visible_only = False
        if log:
            log(f'URDF_Geometry selection set: exporting {analysis.geometry[0]} of {analysis.geometry[1]} bodies')

    os.makedirs(pkg_dir, exist_ok=True)
    try:
        generate_diagnostic_report(
            design, analysis.selected_root_occ, analysis.walker, analysis.resolver, analysis.analyzer,
            analysis.builder, pkg_dir, preflight_result=analysis.preflight
        )
    except Exception as e:
        if log:
            log(f'Warning: Failed to write diagnostic report: {e}')

    links = analysis.links
    total = max(1, len(links))
    frames = _link_frames(analysis)

    mesh_exporter = MeshExporter(design, pkg_dir, visual_quality=mesh_quality, skip_invisible=skip_invisible)
    for i, link in enumerate(links):
        start, end = 35 + int(45 * i / total), 35 + int(45 * (i + 1) / total)
        _report(progress, f"Step 5/7: Exporting meshes for '{link.name}' ({i + 1}/{total})...", start)

        def on_body(body_idx, body_count, body_name, mesh_type, link=link, i=i, start=start, end=end):
            if progress is None:
                return True
            return progress(
                f"Step 5/7: Exporting {mesh_type} mesh for '{link.name}' ({i + 1}/{total})\n"
                f"Component/Body {body_idx}/{body_count}: {body_name}",
                start + int((end - start) * (body_idx / max(1, body_count)))
            )

        if mesh_exporter.export_link_meshes(link, frames[link.name], progress_callback=on_body) is False:
            raise ExportCancelled()

    inertial = InertialCalculator(visible_only=inertia_visible_only)
    for i, link in enumerate(links):
        _report(progress, f"Step 6/7: Computing inertia for '{link.name}' ({i + 1}/{total})...",
                82 + int(12 * (i + 1) / total))
        inertial.compute_link_inertial(link, frames[link.name])

    _report(progress, 'Step 7/7: Writing URDF XML package...', 96)
    urdf_path = os.path.join(pkg_dir, f'{robot_name}.urdf')
    with open(urdf_path, 'w', encoding='utf-8') as f:
        f.write(URDFWriter(robot_name, links, analysis.joints).generate())
    return urdf_path
