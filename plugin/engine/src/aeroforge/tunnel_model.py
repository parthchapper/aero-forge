"""The JSON a `tunnel` run writes (P4): `designs/<id>/tunnel/<finalist>.json`.

One frozen pydantic model per block; `TunnelResult.model_validate` is the schema check (every field
named, no extra ones). Angles in degrees, lengths in m, speeds in m/s, forces in N."""

from __future__ import annotations

from aeroforge.models import Frozen

SCHEMA = "aeroforge.tunnel/1"

Vec3 = tuple[float, float, float]


class Flow(Frozen):
    """What the tunnel flew: speed, air, references and the moment reference point."""

    speed_ms: float
    rho_kg_m3: float
    dynamic_pressure_pa: float
    weight_n: float
    s_ref_m2: float
    c_ref_m: float
    b_ref_m: float
    moment_ref_m: Vec3  # the aft CG: the static-margin check's CG


class BodyEntry(Frozen):
    """How one body instance entered the tunnel."""

    name: str
    treatment: str  # flat_plate | omitted
    why: str
    added_area_m2: float  # planform area the blend added to the wings


class SweepRow(Frozen):
    """One alpha of the sweep. cd = cd_induced (VLM) + cd_parasite (the engine's estimate)."""

    alpha_deg: float
    cl: float
    cd_induced: float
    cd_parasite: float
    cd: float
    cm: float  # about the moment reference, nose up positive, controls undeflected
    l_over_d: float


class Derived(Frozen):
    """Quantities of the linear sweep."""

    cl_alpha_per_rad: float
    cm_alpha_per_rad: float
    alpha_zero_lift_deg: float
    static_margin: float  # (neutral point - CG) / c_ref, positive = stable
    neutral_point_x_m: float
    best_l_over_d: float
    best_l_over_d_alpha_deg: float


class DesignPoint(Frozen):
    """The sweep's lift line solved at the cruise lift the weight needs (the engine's cruise CL)."""

    cl_required: float
    alpha_deg: float
    cl: float
    cd_induced: float
    cd_parasite: float
    cd: float
    l_over_d: float
    cm: float
    alpha_in_sweep: bool


class PanelSurface(Frozen):
    """A run of panels of one wing: name and the first panel and the count."""

    name: str
    first: int
    count: int


class Panels(Frozen):
    """Per-panel output at the design point. delta_cp is the pressure difference across the
    panel (lower minus upper surface) over q: a lifting surface has no separate Cp per side."""

    alpha_deg: float
    surfaces: tuple[PanelSurface, ...]
    corners_m: tuple[
        tuple[Vec3, Vec3, Vec3, Vec3], ...
    ]  # front left, front right, back right, back left
    area_m2: tuple[float, ...]
    delta_cp: tuple[float, ...]
    # P6 fix: strength [m^2/s] of each panel's horseshoe vortex and the direction its trailing
    # legs run (empty / None in a P4 file); with `vortices` they give the exact velocity anywhere
    gamma: tuple[float, ...] = ()
    trailing: Vec3 | None = None


class Field(Frozen):
    """Velocity [m/s] on a coarse grid: velocity_ms[i][j][k] at (x_m[i], y_m[j], z_m[k]), from the
    freestream plus the horseshoe vortices with a finite core."""

    alpha_deg: float
    core_radius_m: float
    freestream_ms: Vec3
    x_m: tuple[float, ...]
    y_m: tuple[float, ...]
    z_m: tuple[float, ...]
    velocity_ms: tuple[tuple[tuple[Vec3, ...], ...], ...]


class Vortices(Frozen):
    """The VLM's horseshoe vortices (P6 fix): bound leg of panel i from left_m[i] to right_m[i],
    trailing legs to infinity; core_m is the finite core radius of the induced velocity. With
    the strengths of a frame the page computes the velocity exactly instead of from the grid."""

    left_m: tuple[Vec3, ...]
    right_m: tuple[Vec3, ...]
    core_m: float


class AlphaFrame(Frozen):
    """The flow at one alpha of the sweep (P6): delta_cp per panel (the panel list of `panels`) and
    the velocity [m/s] on the grid of `field`, for the viewer's alpha slider."""

    alpha_deg: float
    freestream_ms: Vec3
    delta_cp: tuple[float, ...]
    velocity_ms: tuple[tuple[tuple[Vec3, ...], ...], ...]
    gamma: tuple[float, ...] = ()  # P6 fix: horseshoe strengths at this alpha
    trailing: Vec3 | None = None  # P6 fix: direction of the trailing legs at this alpha


class GapRow(Frozen):
    """One compared quantity: the tunnel against the engine's tier 1 and tier 2. A gap over the
    flag limit carries a reason (or says `no reason found`)."""

    quantity: str
    unit: str
    tunnel: float
    tunnel_without_body: float | None  # the tunnel with the body's blended chord left out
    tier1: float
    tier1_without_body: float | None  # tier 1 with the fuselage removed (None: no body)
    tier2: float
    tier2_without_body: float | None
    gap_tier1_pct: float
    gap_tier2_pct: float
    flagged_tier1: bool
    flagged_tier2: bool
    reason_tier1: str | None
    reason_tier2: str | None


class TunnelResult(Frozen):
    """The tunnel file of one finalist."""

    schema_id: str = SCHEMA
    design: str
    finalist: str
    mass_basis: str
    flow: Flow
    limitations: tuple[str, ...]
    bodies: tuple[BodyEntry, ...]
    sweep: tuple[SweepRow, ...]
    derived: Derived
    design_point: DesignPoint
    panels: Panels
    field: Field
    comparison: tuple[GapRow, ...]
    frames: tuple[AlphaFrame, ...] = ()  # one per sweep alpha (P6); empty in a P4 file
    vortices: Vortices | None = None  # P6 fix: the horseshoes of every frame (None in older files)
