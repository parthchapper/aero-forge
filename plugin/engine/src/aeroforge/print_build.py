"""Build method, printers and materials (P8): which material each part class is made of.

`data/materials.yaml` holds the materials, `data/printers.yaml` the printer profiles and
`data/part_materials.yaml` the default assignment per build method. Every part class gets exactly
one material; the brief's `print_materials` overrides it per class."""

from aeroforge.constants import constant, load_table
from aeroforge.errors import InputError
from aeroforge.models import Brief, Build

FOAM = "foam"
# the part classes of a built airframe, each made of one material
PART_CLASSES = (
    "skin_wing",  # wing and tail skins (and their core / infill)
    "skin_body",  # body shells
    "wing_root",  # wing and tail root joints
    "motor_mount",  # one per motor
    "servo_mount",  # one per servo
    "bumper",  # nose bumper, and the skid on a skid landing
    "insert",  # spar rod or tube inside a surface
)


def materials() -> dict[str, dict]:
    """The material table (key -> fields)."""
    return load_table("materials")


def printers() -> dict[str, dict]:
    """The printer table (key -> fields)."""
    return load_table("printers")


def default_printer() -> str:
    """The printer a brief that names none uses."""
    return str(constant("constants", "print_default_printer"))


def build_of(b: Brief) -> Build | None:
    """The brief's build (None for foam, the 1.x build); InputError names a bad printer or
    material."""
    if b.build_method == FOAM:
        return None
    printer = b.printer or default_printer()
    if printer not in printers():
        raise InputError(f"printer {printer!r} is not in data/printers.yaml: {sorted(printers())}")
    chosen = dict(b.print_materials or {})
    for part, mat in chosen.items():
        if part not in PART_CLASSES:
            raise InputError(f"print_materials: unknown part class {part!r}: {list(PART_CLASSES)}")
        if mat not in materials():
            raise InputError(f"print_materials: unknown material {mat!r}: {sorted(materials())}")
    return Build(
        method=b.build_method, printer=printer, hybrid_wings=b.hybrid_wings, materials=chosen
    )


def assignment(build: Build | None) -> dict[str, str]:
    """Material key of every part class for a build: the method's defaults
    (`data/part_materials.yaml`), hybrid wings in foam unless asked, then the brief's overrides."""
    rules = load_table("part_materials")
    method = FOAM if build is None else build.method
    out = dict(rules[method])
    if build is not None and build.method == "hybrid" and build.hybrid_wings == "print":
        out["skin_wing"] = rules["print"]["skin_wing"]
    if build is not None:
        out.update(build.materials)
    missing = [p for p in PART_CLASSES if p not in out]
    if missing:
        raise InputError(f"data/part_materials.yaml {method}: no material for {missing}")
    return {p: out[p] for p in PART_CLASSES}


def is_printed(material: str) -> bool:
    """True for a material the printer makes (not foam board or stock carbon)."""
    return bool(materials()[material]["printed"])
