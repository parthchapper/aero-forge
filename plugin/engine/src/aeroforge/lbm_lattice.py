"""The D3Q19 lattice of the viewer's LBM flow view (P6, user-requested scope change).

One definition feeds the WGSL kernels, the JS CPU reference and the tests, so they cannot drift:
velocities, weights and opposite directions. Weights are the standard D3Q19 set (rest 1/3, six
axis neighbours 1/18, twelve edge neighbours 1/36); the speed of sound is cs^2 = 1/3."""

from itertools import product

Vec = tuple[int, int, int]
REST: Vec = (0, 0, 0)
AXES: tuple[Vec, ...] = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
EDGES: tuple[Vec, ...] = tuple(
    (a, b, c)
    for a, b, c in product((-1, 0, 1), repeat=3)
    if abs(a) + abs(b) + abs(c) == 2  # two non-zero components
)
E: tuple[Vec, ...] = (REST, *AXES, *EDGES)
W: tuple[float, ...] = tuple(
    1 / 3 if sum(map(abs, v)) == 0 else 1 / 18 if sum(map(abs, v)) == 1 else 1 / 36 for v in E
)
OPP: tuple[int, ...] = tuple(E.index((-v[0], -v[1], -v[2])) for v in E)
Q = len(E)  # 19


def wgsl_lattice() -> str:
    """WGSL module-scope tables E, W, OPP (private vars: they are indexed at run time)."""
    vecs = ",".join(f"vec3<i32>({v[0]},{v[1]},{v[2]})" for v in E)
    return (
        f"var<private> E: array<vec3<i32>, {Q}> = array<vec3<i32>, {Q}>({vecs});\n"
        f"var<private> W: array<f32, {Q}> = array<f32, {Q}>({','.join(repr(w) for w in W)});\n"
        f"var<private> OPP: array<u32, {Q}> = array<u32, {Q}>({','.join(map(str, OPP))});\n"
    )


def js_lattice() -> str:
    """JS constants LBM_E, LBM_W, LBM_OPP, LBM_Q."""
    return (
        f"const LBM_Q = {Q};\n"
        f"const LBM_E = {[list(v) for v in E]};\n"
        f"const LBM_W = {list(W)};\n"
        f"const LBM_OPP = {list(OPP)};\n"
    )
