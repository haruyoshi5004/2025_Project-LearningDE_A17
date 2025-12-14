import json
from datetime import datetime
from shapely.geometry import shape, Point

singlecoordinateType = tuple[
    float,  # 十進度
    int,  # 時
    int,  # 分
    float,  # 秒
    bool,  # 緯度なら：北緯か。 経度なら:東経か。
]
coordinateType = tuple[
    int,  # index
    datetime,  # 日付
    tuple[
        singlecoordinateType, singlecoordinateType
    ]  # GPSが取得できたら、座標情報の本体。緯度と経度
    | None,  # GPSが取得できない場合
]


def isCoordinateInArea(coordinate: coordinateType) -> bool:
    with open("src/data/yokohama_restricted.geojson", encoding="UTF-8") as f:
        data = json.load(f)
    if coordinate[2] is None:
        return False  # ほんとうに？
    else:
        lat = coordinate[2][0][0]  # 緯度 y
        lnt = coordinate[2][1][0]  # 経度 x
        ...  # TODO 実装
        point = Point(lat, lnt)
        for detection in data["features"]:
            polygon = shape(detection["geometry"])
            if polygon.contains(point):
                return True
        return False


DUMMYDATA1: coordinateType = (
    1,
    datetime(2025, 10, 9, 12, 34, 56),
    ((35.5201716, 35, 31, 12.618, True), (139.4968783, 139, 29, 48.7619, True)),
)
DUMMYDATA2: coordinateType = (
    1,
    datetime(2025, 10, 10, 1, 23, 45),
    ((35.518035, 35, 31, 4.926, True), (139.4899583, 139, 29, 23.85, True)),
)

if __name__ == "__main__":
    isCoordinateInArea(DUMMYDATA1)
