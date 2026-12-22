"""Writes the OpenFOAM v2606 case of the p6-cfd trial: half model of the p1_ref pick f00, a
symmetry plane at y = 0, snappyHexMesh around the watertight STL, simpleFoam with k-omega SST and
wall functions at the cruise speed and air properties of the tunnel file.

usage: python make_case.py <tunnel/f00.json> <stl> <out dir> <alpha deg> [level]

The freestream is tilted by alpha in the body frame (x aft, z up: U (cos a, 0, sin a), the same as
the VLM frames), so one mesh serves every alpha. `level` is the surface refinement level (4 = 2.5
mm cells on a 40 mm background; the one allowed coarsening is level 3). Every number is a choice of
this trial (assumed), listed in PARAM below.
"""

import json
import math
import shutil
import sys
from pathlib import Path

NU = 1.46e-5  # m2/s, air at 15 C (assumed: the tunnel file gives rho 1.225 and speed, not nu)
PARAM = {
    "bg_cell_m": 0.04,  # background cell, refinement level 0
    "domain": ((-0.8, 2.8), (0.0, 1.5), (-1.2, 1.2)),  # x aft, y half span, z up
    "intensity": 0.005,  # free-stream turbulence intensity
    "nut_ratio": 10.0,  # free-stream nut / nu
    "wake_box": ((0.0, 1.6), (0.0, 0.65), (-0.2, 0.3), 2),  # level 2 = 10 mm
    "tip_box": ((0.0, 1.3), (0.47, 0.63), (-0.10, 0.20), 3),  # level 3 = 5 mm
    "inside_point": (-0.317, 0.713, 0.529),
}
HEAD = (
    "FoamFile\n{\n    version 2.0;\n    format ascii;\n    class %s;\n    object %s;\n}\n"
    "// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //\n\n"
)


def w(path: Path, cls: str, obj: str, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEAD % (cls, obj) + body + "\n", encoding="utf-8", newline="\n")


def block_mesh(d: Path) -> None:
    (x0, x1), (y0, y1), (z0, z1) = PARAM["domain"]
    n = [round((b - a) / PARAM["bg_cell_m"]) for a, b in PARAM["domain"]]
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    verts = "\n".join(f"    ({a} {b} {c})" for a, b, c in v)
    w(d / "system/blockMeshDict", "dictionary", "blockMeshDict", f"""scale 1;
vertices
(
{verts}
);
blocks ( hex (0 1 3 2 4 5 7 6) ({n[0]} {n[1]} {n[2]}) simpleGrading (1 1 1) );
edges ();
boundary
(
    farfield {{ type patch; faces ( (0 4 6 2) (1 3 7 5) (2 6 7 3) (0 1 5 4) (4 5 7 6) ); }}
    symmetry {{ type symmetryPlane; faces ( (0 2 3 1) ); }}
);
mergePatchPairs ();""")


def snappy(d: Path, level: int) -> None:
    def box(name: str, b: tuple) -> str:
        (a0, a1), (b0, b1), (c0, c1), _ = b
        return f"    {name} {{ type searchableBox; min ({a0} {b0} {c0}); max ({a1} {b1} {c1}); }}\n"

    wb, tb = PARAM["wake_box"], PARAM["tip_box"]
    ip = PARAM["inside_point"]
    w(d / "system/snappyHexMeshDict", "dictionary", "snappyHexMeshDict", f"""castellatedMesh true;
snap true;
addLayers false;
geometry
{{
    airplane.stl {{ type triSurfaceMesh; name airplane; }}
{box("wakeBox", wb)}{box("tipBox", tb)}}}
castellatedMeshControls
{{
    maxLocalCells 4000000;
    maxGlobalCells 8000000;
    minRefinementCells 20;
    maxLoadUnbalance 0.2;
    nCellsBetweenLevels 3;
    features ( {{ file "airplane.eMesh"; level {level + 1}; }} );
    refinementSurfaces {{ airplane {{ level ({level} {level}); patchInfo {{ type wall; }} }} }}
    resolveFeatureAngle 30;
    refinementRegions
    {{
        airplane {{ mode distance; levels ((0.006 {level - 1}) (0.03 {level - 2})); }}
        wakeBox {{ mode inside; levels ((1e15 {wb[3]})); }}
        tipBox {{ mode inside; levels ((1e15 {tb[3]})); }}
    }}
    locationInMesh ({ip[0]} {ip[1]} {ip[2]});
    allowFreeStandingZoneFaces true;
}}
snapControls
{{
    nSmoothPatch 3;
    tolerance 2.0;
    nSolveIter 50;
    nRelaxIter 5;
    nFeatureSnapIter 10;
    implicitFeatureSnap false;
    explicitFeatureSnap true;
    multiRegionFeatureSnap false;
}}
addLayersControls
{{
    relativeSizes true;
    layers {{}};
    expansionRatio 1.2;
    finalLayerThickness 0.5;
    minThickness 0.1;
    nGrow 0;
    featureAngle 130;
    nRelaxIter 3;
    nSmoothSurfaceNormals 1;
    nSmoothNormals 3;
    nSmoothThickness 10;
    maxFaceThicknessRatio 0.5;
    maxThicknessToMedialRatio 0.3;
    minMedialAxisAngle 90;
    nBufferCellsNoExtrude 0;
    nLayerIter 50;
}}
meshQualityControls
{{
    maxNonOrtho 65;
    maxBoundarySkewness 20;
    maxInternalSkewness 4;
    maxConcave 80;
    minVol 1e-13;
    minTetQuality 1e-15;
    minArea -1;
    minTwist 0.02;
    minDeterminant 0.001;
    minFaceWeight 0.05;
    minVolRatio 0.01;
    minTriangleTwist -1;
    nSmoothScale 4;
    errorReduction 0.75;
}}
mergeTolerance 1e-6;
debug 0;""")
    w(d / "system/surfaceFeatureExtractDict", "dictionary", "surfaceFeatureExtractDict", """airplane.stl
{
    extractionMethod extractFromSurface;
    extractFromSurfaceCoeffs { includedAngle 150; }
    writeObj no;
}""")


def fields(d: Path, u: float, alpha: float) -> None:
    a = math.radians(alpha)
    uv = f"({u * math.cos(a):.6f} 0 {u * math.sin(a):.6f})"
    k = 1.5 * (PARAM["intensity"] * u) ** 2
    om = k / (NU * PARAM["nut_ratio"])
    nut = NU * PARAM["nut_ratio"]
    fs = "farfield { type %s; %s }"
    w(d / "0.orig/U", "volVectorField", "U", f"""dimensions [0 1 -1 0 0 0 0];
internalField uniform {uv};
boundaryField
{{
    farfield {{ type freestreamVelocity; freestreamValue uniform {uv}; }}
    symmetry {{ type symmetryPlane; }}
    "proc.*" {{ type processor; value $internalField; }}
    "airplane.*" {{ type noSlip; }}
}}""")
    w(d / "0.orig/p", "volScalarField", "p", """dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField
{
    farfield { type freestreamPressure; freestreamValue uniform 0; supersonic false; }
    symmetry { type symmetryPlane; }
    "proc.*" { type processor; value $internalField; }
    "airplane.*" { type zeroGradient; }
}""")
    for name, val, wall in (("k", k, "kqRWallFunction"), ("omega", om, "omegaWallFunction")):
        dim = "[0 2 -2 0 0 0 0]" if name == "k" else "[0 0 -1 0 0 0 0]"
        w(d / f"0.orig/{name}", "volScalarField", name, f"""dimensions {dim};
internalField uniform {val:.6g};
boundaryField
{{
    farfield {{ type freestream; freestreamValue uniform {val:.6g}; }}
    symmetry {{ type symmetryPlane; }}
    "proc.*" {{ type processor; value $internalField; }}
    "airplane.*" {{ type {wall}; value uniform {val:.6g}; }}
}}""")
    w(d / "0.orig/nut", "volScalarField", "nut", f"""dimensions [0 2 -1 0 0 0 0];
internalField uniform {nut:.6g};
boundaryField
{{
    farfield {{ type calculated; value uniform {nut:.6g}; }}
    symmetry {{ type symmetryPlane; }}
    "proc.*" {{ type processor; value $internalField; }}
    "airplane.*" {{ type nutUSpaldingWallFunction; value uniform 0; }}
}}""")


def solver(d: Path, fl: dict, alpha: float, iters: int, procs: int) -> None:
    a = math.radians(alpha)
    u, c, s2 = fl["speed_ms"], fl["c_ref_m"], fl["s_ref_m2"] / 2.0  # half model: half the area
    cofr = fl["moment_ref_m"]
    lift = f"({-math.sin(a):.6f} 0 {math.cos(a):.6f})"
    drag = f"({math.cos(a):.6f} 0 {math.sin(a):.6f})"
    w(d / "system/controlDict", "dictionary", "controlDict", f"""application simpleFoam;
startFrom latestTime;
startTime 0;
stopAt endTime;
endTime {iters};
deltaT 1;
writeControl timeStep;
writeInterval 250;
purgeWrite 2;
writeFormat binary;
writePrecision 8;
runTimeModifiable true;
functions
{{
    forceCoeffs1
    {{
        type forceCoeffs;
        libs ("libforces.so");
        writeControl timeStep;
        writeInterval 1;
        patches ("airplane.*");
        rho rhoInf;
        rhoInf {fl["rho_kg_m3"]};
        liftDir {lift};
        dragDir {drag};
        pitchAxis (0 1 0);
        CofR ({cofr[0]} {cofr[1]} {cofr[2]});
        magUInf {u};
        lRef {c};
        Aref {s2};
    }}
}}""")
    w(d / "system/fvSchemes", "dictionary", "fvSchemes", """ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; limited cellLimited Gauss linear 1; grad(U) $limited; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linearUpwind limited;
    div(phi,k) bounded Gauss limitedLinear 1;
    div(phi,omega) bounded Gauss limitedLinear 1;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
wallDist { method meshWave; }""")
    w(d / "system/fvSolution", "dictionary", "fvSolution", """solvers
{
    p { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.01; }
    "(U|k|omega)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-8; relTol 0.1; }
}
SIMPLE
{
    nNonOrthogonalCorrectors 1;
    consistent yes;
    residualControl { p 1e-5; U 1e-6; "(k|omega)" 1e-6; }
}
relaxationFactors
{
    equations { U 0.9; ".*" 0.9; }
}""")
    w(d / "system/decomposeParDict", "dictionary", "decomposeParDict", f"""numberOfSubdomains {procs};
method scotch;""")
    w(d / "constant/transportProperties", "dictionary", "transportProperties", f"""transportModel Newtonian;
nu [0 2 -1 0 0 0 0] {NU};""")
    for name in ("momentumTransport", "turbulenceProperties"):
        w(d / f"constant/{name}", "dictionary", name, """simulationType RAS;
RAS { model kOmegaSST; turbulence on; printCoeffs on; }""")


def tip_te(stl: str) -> tuple[float, float, float]:
    """The outer wing tip's trailing-edge point (largest y, then largest x), like the LBM slice."""
    import trimesh

    v = trimesh.load(stl).vertices
    tip = v[v[:, 1] > v[:, 1].max() - 0.002]
    return tuple(float(c) for c in tip[tip[:, 0].argmax()])  # type: ignore[return-value]


def post(d: Path, alpha: float, fl: dict, tip: tuple[float, float, float]) -> None:
    """system/sampleSurfaces: the wake plane one reference chord behind the tip trailing edge,
    normal to the freestream (the LBM slice's plane), and the skin for the surface Cp."""
    a = math.radians(alpha)
    n = (math.cos(a), 0.0, math.sin(a))
    c = fl["c_ref_m"]
    pt = tuple(tip[i] + c * n[i] for i in range(3))
    w(d / "system/sampleSurfaces", "dictionary", "sampleSurfaces", f"""type surfaces;
libs ("libsampling.so");
writeControl onEnd;
interpolationScheme cellPoint;
surfaceFormat raw;
fields (vorticity U p);
surfaces
(
    wake {{ type cuttingPlane; point ({pt[0]:.5f} {pt[1]:.5f} {pt[2]:.5f});
            normal ({n[0]:.6f} 0 {n[2]:.6f}); interpolate true; }}
    skin {{ type patch; patches ("airplane.*"); interpolate true; }}
);""")
    (d / "wake_point.json").write_text(json.dumps({"point": pt, "normal": n, "tip_te": tip}))


def main(tunnel: str, stl: str, out: str, alpha: float, level: int = 4, procs: int = 16) -> None:
    fl = json.loads(Path(tunnel).read_text())["flow"]
    d = Path(out)
    d.mkdir(parents=True, exist_ok=True)
    (d / "constant/triSurface").mkdir(parents=True, exist_ok=True)
    shutil.copy(stl, d / "constant/triSurface/airplane.stl")
    block_mesh(d)
    snappy(d, level)
    fields(d, fl["speed_ms"], alpha)
    solver(d, fl, alpha, 3000, procs)
    post(d, alpha, fl, tip_te(stl))
    print("case written to", d, "alpha", alpha, "level", level)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), *map(int, sys.argv[5:]))
