"""GeoTIFF (EPSG:3857, RGBA) -> WEBP MBTiles with overviews -> PMTiles; returns layer metadata."""
import os, sqlite3
from osgeo import gdal
from pmtiles.convert import mbtiles_to_pmtiles
gdal.UseExceptions()

def tile(tif, lid, strategy="AUTO", levels=6, quality=80):
    mb = f"data/work/{lid}.mbtiles"
    if os.path.exists(mb): os.remove(mb)
    gdal.Translate(mb, tif, format="MBTILES", creationOptions=[f"TILE_FORMAT=WEBP", f"QUALITY={quality}", f"ZOOM_LEVEL_STRATEGY={strategy}", "RESAMPLING=CUBIC"])
    ds = gdal.Open(mb, gdal.GA_Update); ds.BuildOverviews("AVERAGE", [2 ** k for k in range(1, levels + 1)]); ds = None
    con = sqlite3.connect(mb); meta = dict(con.execute("select name, value from metadata").fetchall())
    zs = con.execute("select min(zoom_level), max(zoom_level), count(*) from tiles").fetchone(); con.close()
    out = f"tiles/{lid}.pmtiles"; mbtiles_to_pmtiles(mb, out, zs[1])
    return {"id": lid, "bounds": [float(v) for v in meta["bounds"].split(",")], "minzoom": zs[0], "maxzoom": zs[1], "tiles": zs[2], "bytes": os.path.getsize(out)}
