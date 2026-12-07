"""Control conflicts (U6, SPEC §9): pairs of controls no design can satisfy, found before any
search. One plain line each; `resolve_controls` raises them so `validate` exits 2. Pure."""

from aeroforge.constants import constant, load_table
from aeroforge.controls import Setting
from aeroforge.models import Brief

MULTI_SURFACE = ("conventional", "canard", "tandem", "three_surface", "joined")


def _layout_surfaces(name: str) -> int:
    """Active surfaces a layout preset puts on s1-s3, plus the wing."""
    preset = load_table("layouts")["layouts"][name]
    return 1 + sum(preset.get(f"s{i}_active") == "on" for i in (1, 2, 3))


def _cants(name: str) -> list[float]:
    """Cant of every active slot of a layout preset [deg]."""
    preset = load_table("layouts")["layouts"][name]
    return [
        float(preset[f"s{i}_cant_deg"])
        for i in (1, 2, 3)
        if preset.get(f"s{i}_active") == "on" and f"s{i}_cant_deg" in preset
    ]


def _outside(policy: str, cants: list[float]) -> bool:
    """True when a layout's slot cant lies outside what the fin policy allows."""
    lo, hi = constant("constants", "fin_policy_cant_deg")[policy]  # type: ignore[index]
    return any(not lo <= c <= hi for c in cants)


def _typed(s: dict[str, Setting], name: str) -> tuple[str, ...]:
    return s[name].choices if name in s else ()


def _layout_conflicts(s: dict[str, Setting]) -> list[str]:
    layouts = [x for x in _typed(s, "layout") if x != "free"]
    if not layouts or "free" in _typed(s, "layout"):
        return []
    out = []
    cap = s.get("surfaces_allowed")
    if cap is not None and cap.hi == 1 and all(x in MULTI_SURFACE for x in layouts):
        out.append(f"surfaces_allowed max 1 cannot hold layout {', '.join(layouts)}: more surfaces")
    if cap is not None and cap.lo and all(_layout_surfaces(x) < cap.lo for x in layouts):
        out.append(f"surfaces_allowed min {cap.lo:g} is more than layout {', '.join(layouts)} has")
    policy = _typed(s, "fin_policy")
    if policy and policy[0] != "any" and all(_outside(policy[0], _cants(x)) for x in layouts):
        out.append(
            f"fin_policy {policy[0]} conflicts with layout {', '.join(layouts)}: it has a fin"
        )
    if "tip_joins_allowed" in s and s["tip_joins_allowed"].flag is False and layouts == ["joined"]:
        out.append("tip_joins_allowed false conflicts with layout joined")
    banned = set(_typed(s, "exclude_layouts"))
    if banned and set(layouts) <= banned:
        out.append(f"exclude_layouts bans every layout asked for: {', '.join(layouts)}")
    return out


def _body_conflicts(s: dict[str, Setting]) -> list[str]:
    out = []
    boxes = _typed(s, "box_layout")
    if _typed(s, "body_on") == ("off",) and boxes and "wing_root" not in boxes:
        out.append(f"body_on off needs box_layout wing_root, not {', '.join(boxes)}")
    view = _typed(s, "payload_view")
    wing_only = _typed(s, "body_on") == ("off",) or boxes == ("wing_root",)
    if view and view[0] != "none" and wing_only:
        out.append(f"payload_view {view[0]} needs a body face, but the payload rides in the wing")
    return out


def brief_conflicts(b: Brief, s: dict[str, Setting]) -> list[str]:
    """Plain lines naming the controls of brief b (settings s) that cannot be met together."""
    out = _layout_conflicts(s) + _body_conflicts(s)
    if "stowage_box_m" in s:
        box = sorted(s["stowage_box_m"].box, reverse=True)
        load = sorted(b.payload_box_m, reverse=True)
        if any(p > r for p, r in zip(load, box, strict=True)):
            out.append(
                "stowage_box_m "
                + "x".join(f"{v:g}" for v in box)
                + " m is smaller than the payload box "
                + "x".join(f"{v:g}" for v in load)
                + " m"
            )
    return out
