"""Season switch for the modern isometric render."""

from __future__ import annotations

SEASON = "summer"

SNOW = ("#e7eef3", "#d5dee6", "#c2ced8")
SNOW_DIM = ("#dce4ea", "#c9d3db", "#b4c0c9")
SNOW_ROOF = ("#f2f6f8", "#dde5ea", "#c8d2d9")
BARE = ("#5a4638", "#46362c", "#342820")
SHORE_SNOW = ("#d9e0e4", "#c5ced4", "#b0bac2")
REED_WINTER = ("#8a7a58", "#746648", "#5e523a")
REED_WINTER_LIGHT = ("#9a8a66", "#847456", "#6c5e46")


def set_season(name: str) -> None:
    global SEASON
    SEASON = "winter" if name == "winter" else "summer"


def is_winter() -> bool:
    return SEASON == "winter"


def apply_winter() -> None:
    """Swap summer ground, roof and foliage colors for the winter render."""
    import cemetery_detail
    import church_stadium
    import fortress_geom
    import landmark_detail
    import park_district
    import school_detail
    import site_detail
    import tyra_excavation
    import west_water
    import wood_detail

    park_district.PARK_FILL = SNOW
    park_district.BED_FILL = SNOW_DIM
    park_district.HEDGE = ("#6d7a72", "#5b675f", "#4a554e")
    park_district.BUSH = BARE
    park_district.CROWN = BARE
    park_district.CROWN_LIGHT = ("#6a5344", "#564236", "#433328")
    park_district.BIRCH_CROWN = BARE
    park_district.BIRCH_LIGHT = ("#6a5344", "#564236", "#433328")
    park_district.POPLAR = BARE
    park_district.POPLAR_LIGHT = ("#6a5344", "#564236", "#433328")
    park_district.ROTUNDA_ROOF = SNOW_ROOF
    for style in park_district.STYLES.values():
        style["roof"] = SNOW_ROOF

    for style in landmark_detail.LANDMARK_STYLES.values():
        style["roof"] = SNOW_ROOF
    landmark_detail.KINDERGARTEN_ROOFS = tuple(SNOW_ROOF for _ in landmark_detail.KINDERGARTEN_ROOFS)

    school_detail.YARD = SNOW
    school_detail.YARD_EDGE = SNOW_DIM
    school_detail.PITCH = SNOW_DIM
    school_detail.COURT = SNOW_DIM
    school_detail.TRACK = SNOW_DIM
    school_detail.PLAY = SNOW
    school_detail.PATH = SNOW_DIM

    site_detail.GRASSLAND = SNOW
    site_detail.HEATH = SNOW_DIM
    site_detail.WOOD = SNOW_DIM
    site_detail.LAWN = SNOW
    site_detail.WETLAND = SNOW_DIM
    site_detail.PITCH = SNOW_DIM
    site_detail.COURT = SNOW_DIM
    site_detail.PLAY = SNOW
    site_detail.WORN = SNOW_DIM
    site_detail.PATH = SNOW_DIM
    site_detail.GROUND_TAGS = {
        ("natural", "grassland"): SNOW,
        ("natural", "heath"): SNOW_DIM,
        ("natural", "wood"): SNOW_DIM,
        ("natural", "scrub"): SNOW_DIM,
        ("natural", "wetland"): SNOW_DIM,
        ("landuse", "grass"): SNOW,
        ("landuse", "meadow"): SNOW,
        ("landuse", "forest"): SNOW_DIM,
    }

    church_stadium.CHURCH_ROOF = SNOW_ROOF
    church_stadium.CATHEDRAL_ROOF = SNOW_ROOF
    church_stadium.ARMENIAN_ROOF = SNOW_ROOF
    church_stadium.SYN_ROOF = SNOW_ROOF
    church_stadium.PITCH = SNOW_DIM
    church_stadium.SMALL_PITCH = SNOW_DIM
    church_stadium.TRACK = SNOW_DIM
    church_stadium.GROUND = SNOW
    church_stadium.APRON = SNOW_DIM

    west_water.MARSH = SNOW_DIM
    west_water.POND_SHORE = SHORE_SNOW
    west_water.REED = REED_WINTER
    west_water.REED_LIGHT = REED_WINTER_LIGHT
    wood_detail.WOOD_FILL = SNOW_DIM
    cemetery_detail.CEMETERY_FILL = SNOW_DIM
    cemetery_detail.TREE_CROWN = BARE
    tyra_excavation.LOWER = SNOW_DIM
    fortress_geom.FORTRESS_PALETTE["courtyard"] = SNOW
    fortress_geom.FORTRESS_PALETTE["courtyard_citadel"] = SNOW_DIM
    fortress_geom.FORTRESS_PALETTE["courtyard_military"] = SNOW
    fortress_geom.FORTRESS_PALETTE["courtyard_civil"] = SNOW_DIM
