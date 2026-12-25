"""Frame around Bilhorod-Dnistrovskyi / Akkerman (WGS84)."""

# Fortress / historic center near Dniester estuary
CENTER_LAT = 46.2010
CENTER_LON = 30.3490

# Whole city: old town, fortress, Solnechny, Parkova, Pobeda, Sovkhoz
# City relation 3200259 plus a small pad; north and west opened for more liman.
BBOX_SOUTH = 46.1626
BBOX_WEST = 30.2800
BBOX_NORTH = 46.2100
BBOX_EAST = 30.3814

CELL_M = 2.0  # grid step in meters
UTM_EPSG = 32636  # UTM zone 36N

# Isometric draw scale (pixels per meter in ground plane)
ISO_SCALE = 3.2
DEFAULT_LEVELS = 3
LEVEL_HEIGHT_M = 3.0
FORTRESS_EXTRA_M = 4.0  # bump for historic/castle tags without height

# Tight bbox around Akkerman fortress (~650 m)
# Peninsula of Akkerman fortress (exclude town blocks outside walls)
FORTRESS_BBOX_SOUTH = 46.1986
FORTRESS_BBOX_WEST = 30.3466
FORTRESS_BBOX_NORTH = 46.2025
FORTRESS_BBOX_EAST = 30.3518

WALL_HEIGHT_M = 9.0
WALL_WIDTH_DEFAULT_M = 4.0
WALL_GAP_CLOSE_M = 1.0  # small morphological close between wall segments
TOWER_HEIGHT_M = 14.0
COURTYARD_HEIGHT_M = 0.45
FORTRESS_BUILDING_HEIGHT_M = 12.0

# Test district: Park Peremohy and the blocks around it
PARK_SOUTH = 46.1926
PARK_WEST = 30.3428
PARK_NORTH = 46.1964
PARK_EAST = 30.3492

# Fortress and the streets immediately around the walls
FORT_SOUTH = 46.1966
FORT_WEST = 30.3438
FORT_NORTH = 46.2040
FORT_EAST = 30.3542

# Former Lenin Park, now Mykhailivskyi Square
SQUARE_SOUTH = 46.19445
SQUARE_WEST = 30.34920
SQUARE_NORTH = 46.19590
SQUARE_EAST = 30.35100

# Detail frames: Sonyachna houses, Sonyachna wasteland, Kishinevska quarter, Parkova motocross
SITE_FRAMES = {
    "sony_houses": (46.1718, 30.3468, 46.1768, 30.3545),
    "sony_waste": (46.1755, 30.3470, 46.1822, 30.3568),
    "kysh": (46.1948, 30.3365, 46.2002, 30.3465),
    "parkova": (46.1722, 30.3608, 46.1820, 30.3720),
}