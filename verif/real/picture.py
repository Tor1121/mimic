"""Draw only the nine relevant pulses and the two sample windows."""

from pathlib import Path
import sys
from play import read

config, t, v = read(Path(sys.argv[1]) / "work/17.npz")
assert config[0] == 1000000 and t[5] == 24530


def x(i):
    return int(t[i] - t[5]) + 70


print(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 360" role="img" aria-labelledby="title desc">
<title id="title">One pulse late on a humidity sensor</title>
<desc id="desc">Nine pulse widths measured at one megahertz. Sampling the first eight gives 02. Starting with pulse two gives 05.</desc>
<rect width="1020" height="360" rx="16" fill="#f6f8fc"/>
<g font-family="sans-serif" fill="#172a43">
<text x="38" y="38" font-size="21" font-weight="bold">A humidity sensor replies</text>
<text x="978" y="38" text-anchor="end" font-size="16">Recording 17  /  1 sample per µs</text>
<text x="38" y="70" font-size="15">Time high in µs</text>
<rect x="70" y="78" width="81" height="176" fill="#f9dfce"/>"""
)
d = "M 36 112 H 70"
for i in range(5, 23, 2):
    d += f" V 169 H {x(i+1)} V 112 H {x(i+2)}"
    print(
        f'<text x="{(x(i+1)+x(i+2))//2}" y="101" text-anchor="middle" font-size="16">{t[i+2]-t[i+1]}</text>'
    )
    bit = int(t[i + 2] - t[i + 1] > 48)
    for y, color, enabled in [(220, "#006657", i < 21), (276, "#9d3709", i > 5)]:
        if enabled:
            print(
                f'<text x="{(x(i)+x(i+2))//2}" y="{y}" text-anchor="middle" fill="{color}" font-size="23" font-weight="bold">{bit}</text>'
            )
print(f"""<path d="{d} V 169 H 960" stroke="#233f68" fill="none" stroke-width="3"/>
<path d="M 70 224 v 7 H {x(21)} v -7" stroke="#006657" fill="none" stroke-width="2"/>
<path d="M {x(7)} 280 v 7 H {x(23)} v -7" stroke="#9d3709" fill="none" stroke-width="2"/>
<text x="980" y="222" font-size="18" text-anchor="end" fill="#006657">Wire  02</text>
<text x="980" y="274" font-size="18" text-anchor="end" fill="#9d3709">Mimic  05</text>
<text x="38" y="332" font-size="17">The first low begins at sample 24,530. Mimic skips the shaded bit and takes the ninth bit instead.</text>
</g></svg>""")
