"""MBTiles (TMS rows) -> static XYZ WEBP tiles for Workers static assets. -> public/tiles/<layer>/<z>/<x>/<y>.webp"""
import glob, os, shutil, sqlite3, sys
only = set(sys.argv[1:])
for mb in sorted(glob.glob("data/work/*.mbtiles")):
    lid = os.path.basename(mb)[:-8]
    if only and lid not in only: continue
    out = f"public/tiles/{lid}"; shutil.rmtree(out, ignore_errors=True)
    con = sqlite3.connect(mb); n = 0
    for z, x, y, data in con.execute("select zoom_level, tile_column, tile_row, tile_data from tiles"):
        d = f"{out}/{z}/{x}"; os.makedirs(d, exist_ok=True)
        open(f"{d}/{(1 << z) - 1 - y}.webp", "wb").write(data); n += 1
    con.close(); print(lid, n)
