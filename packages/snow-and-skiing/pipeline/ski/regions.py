"""Hand-made ski_region labels. Rules are written out here so they can be argued with.

Order of tests: Alps polygon (split West/East at the Rhine, Splugen, Lake Como line, about 9.4 E), Pyrenees box,
then country and first-level region. Everything else is 'other'.
"""
from shapely.geometry import Point, Polygon
from shapely.prepared import prep

# A rough outline of the Alps (lon, lat), drawn along the edge of the Po plain, the Swiss plateau and the
# Bavarian and Austrian foreland. Jura, Vosges, Black Forest and Apennines stay outside.
ALPS = prep(Polygon([
    (5.2, 43.6), (7.5, 43.75), (8.4, 44.15), (8.0, 44.45), (7.45, 44.55), (7.3, 45.0), (7.6, 45.5),
    (8.3, 45.85), (9.0, 45.8), (10.0, 45.7), (10.6, 45.55), (11.2, 45.7), (12.3, 45.9), (13.4, 46.0),
    (14.6, 46.1), (15.8, 46.35), (16.3, 47.2), (16.2, 47.85), (15.0, 47.95), (13.0, 47.9), (12.0, 47.75),
    (10.5, 47.65), (9.6, 47.55), (8.5, 47.25), (7.5, 46.95), (6.85, 46.6), (6.4, 46.4), (6.0, 46.05),
    (5.5, 45.6), (5.3, 45.0), (5.2, 44.3),
]))
ALPS_EAST_OF = 9.4

US_ROCKIES = {"CO", "UT", "WY", "MT", "ID", "NM", "AZ"}
US_WEST = {"CA", "OR", "WA"}
US_NORTHEAST = {"ME", "NH", "VT", "MA", "CT", "RI", "NY", "PA", "NJ"}
US_MIDWEST = {"MI", "WI", "MN", "IA", "IL", "IN", "OH", "MO", "ND", "SD", "NE", "KS"}
CA_EAST = {"QC", "ON", "NB", "NS", "NL", "PE"}
ANDES = {"AR", "CL", "BO", "PE", "EC", "CO", "VE"}
SCANDINAVIA = {"NO", "SE", "FI"}
# Japanese prefectures on Honshu: JP-02 Aomori to JP-35 Yamaguchi. Shikoku and Kyushu stay 'other'.
HONSHU = {f"JP-{i:02d}" for i in range(2, 36)}


def ski_region(country, iso2_sub, lat, lon):
    if lat is None or lon is None:
        return "other"
    pt = Point(lon, lat)
    if ALPS.contains(pt):
        return "Eastern Alps" if lon > ALPS_EAST_OF else "Western Alps"
    if country in ("ES", "FR", "AD") and 42.0 <= lat <= 43.35 and -2.2 <= lon <= 3.3:
        return "Pyrenees"
    sub = (iso2_sub or "").split("-")[-1]
    if country in SCANDINAVIA:
        return "Scandinavia"
    if country == "JP":
        if iso2_sub == "JP-01":
            return "Hokkaido"
        if iso2_sub in HONSHU:
            return "Honshu"
        return "other"
    if country == "US":
        if sub in US_ROCKIES:
            return "Rockies US"
        if sub in US_WEST:
            return "Sierra and Cascades"
        if sub == "NV":
            return "Sierra and Cascades" if lon < -119.4 else "Rockies US"
        if sub in US_NORTHEAST:
            return "Northeast US"
        if sub in US_MIDWEST:
            return "Midwest US"
        return "other"
    if country == "CA":
        if sub in ("BC", "AB"):
            return "BC and Alberta"
        if sub in CA_EAST:
            return "Quebec and Eastern Canada"
        return "other"
    if country in ANDES and lat < 0 or (country in ANDES and lon < -60):
        return "Andes"
    if country == "AU":
        return "other" if lat < -40.5 else "Australian Alps"  # Tasmania is not the Australian Alps
    if country == "NZ":
        return "NZ Southern Alps" if lat < -40.6 else "other"  # North Island (Ruapehu) is not the Southern Alps
    return "other"
