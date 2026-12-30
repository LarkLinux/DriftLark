"""Verify isolated KWin traces alongside the Wayland client test."""
import re
import sys
from pathlib import Path

session, compositor = [Path(name).read_text(errors="replace") for name in sys.argv[1:]]
if "status=0" not in session:
    raise SystemExit("Wayland test did not complete")
target = re.search(r"PASS hidden dock target (\d+) (\d+) (\d+)",session)
if not target:
    raise SystemExit("Missing dock geometry")
x,y,size = target.groups()
flights = re.findall(r"driftlark.genie: flight (true|false) ([\d.e+-]+) QRectF\(([^)]+)\)",compositor)
expected = f"{x},{y} {size}x{size}"
if not all(any(state==direction and dest==expected for state,_,dest in flights)
           for direction in ("true","false")):
    raise SystemExit(f"Missing Genie target {expected}")
if not any(state=="false" and 0<float(t)<1 and dest==expected for state,t,dest in flights):
    raise SystemExit("No intermediate reversal observed")
if not any(int(n)>1 and 0<float(t)<1 for n,t in re.findall(r"driftlark.genie: mesh (\d+) ([\d.e+-]+)",compositor)):
    raise SystemExit("No animated surface subdivisions")
if "driftlark.snap: target QRect(0, 34, 640, 690) inset 630 680" not in compositor:
    raise SystemExit("Unexpected snap geometry")
if any("outline/driftlark/outline.qml:" in line for line in compositor.splitlines()):
    raise SystemExit("Snap preview emitted QML diagnostics")
print("PASS mesh, intermediate reversal, hidden icon target and snap bounds")
