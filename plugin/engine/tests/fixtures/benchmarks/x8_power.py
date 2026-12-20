"""Level-flight electric power of the X8 from its public flight data (CC0, DOI 10.18710/U4TLYV).

Run: python x8_power.py DIR  with DIR holding the 9 longitudinal_*.csv files of the dataset.
Power = battery voltage x current; the sink rate is fitted out over the manoeuvres.
"""

import sys
from pathlib import Path

import numpy as np

HEIGHT, AIRSPEED, CURRENT, VOLTAGE = 31, 28, 37, 38  # 0-based columns (dataset README)


def main(folder: Path) -> None:
    """Print each manoeuvre and the fit at zero sink rate."""
    rows = []
    for path in sorted(folder.glob("longitudinal_*.csv")):
        a = np.genfromtxt(path, delimiter=",")
        a = a[~np.isnan(a[:, 0])]
        power = float((a[:, CURRENT] * a[:, VOLTAGE]).mean())
        sink = float(-np.polyfit(a[:, 0], a[:, HEIGHT], 1)[0])
        rows.append((power, sink, float(a[:, AIRSPEED].mean())))
        print(f"{path.name}: P {power:.0f} W, sink {sink:.2f} m/s, IAS {rows[-1][2]:.1f} m/s")
    r = np.array(rows)
    slope, level = np.polyfit(r[:, 1], r[:, 0], 1)
    rms = float(np.std(r[:, 0] - (slope * r[:, 1] + level)))
    print(f"level flight {level:.0f} W (rms {rms:.0f}, n={len(r)}), IAS {r[:, 2].mean():.1f} m/s")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
