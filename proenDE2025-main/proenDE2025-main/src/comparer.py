from __future__ import annotations
from datetime import datetime, timedelta
from math import sqrt
from typing import Optional, Tuple, TYPE_CHECKING
from logging import getLogger

if TYPE_CHECKING:
    from schemas import BicycleDetect, Bicycle

logger = getLogger("comparer.info")


class DetectComparer(object):
    bicycle1: BicycleDetect
    bicycle2: BicycleDetect

    # 重み　数値に関しては要調整
    weight = {
        "distance": 0.5,
        "color": 0.2,
        "parts": 0.3,
    }
    micrometer = 9.25  # 横浜市の緯度(0.0001度)
    max_distance = micrometer * 5  # メートル　暫定的数値
    meter = micrometer * 10000  # 1メートルあたりの度数変換

    def __init__(self, bicycle1: BicycleDetect, bicycle2: BicycleDetect) -> None:
        self.bicycle1 = bicycle1
        self.bicycle2 = bicycle2

    def simirality(self) -> float:
        """
        outputs 0.0 ~ 1.0
        """
        score_dist = self.distance_score()
        score_part = self.parts_score()
        score_color = self.colorSimilality()

        numerator = (
            score_dist * self.weight["distance"]
            + score_color * self.weight["color"]
            + score_part * self.weight["parts"]
        )
        donominator = sum(self.weight.values())

        return numerator / donominator

    def distance(self) -> float:
        distance_x = self.bicycle1.coordinate_x - self.bicycle2.coordinate_x
        distance_y = self.bicycle1.coordinate_y - self.bicycle2.coordinate_y
        distance = sqrt((distance_x**2) + (distance_y**2))

        return distance * self.meter

    def distance_score(self) -> float:
        dist = self.distance()
        if dist >= self.max_distance:
            return 0.0
        else:
            return 1.0 - (dist / self.max_distance)

    def parts_score(self) -> float:
        score = 0
        weight_basket = 0.8
        weight_battery = 0.3
        weight_childseat = 1.0
        total = weight_basket + weight_battery + weight_childseat

        if self.bicycle1.has_basket == self.bicycle2.has_basket:
            score += weight_basket
        if self.bicycle1.has_bateri == self.bicycle2.has_bateri:
            score += weight_battery
        if self.bicycle1.has_childseat == self.bicycle2.has_childseat:
            score += weight_childseat

        return score / total

    def colorSimilality(self) -> float:
        """Empirically rate similarity between canonical color names."""
        color1 = self.bicycle1.color.strip().lower()
        color2 = self.bicycle2.color.strip().lower()

        if not color1 or not color2:
            return 0.0
        if color1 == color2:
            return 1.0

        colorLookup = ("black", "white", "red", "yellow", "green", "blue")
        colorSimilalities = (
            [1.0, 0.8, 0.5, 0.5, 0.5, 0.5],
            [" ", 1.0, 0.5, 0.5, 0.5, 0.5],
            [" ", " ", 1.0, 0.1, 0.1, 0.1],
            [" ", " ", " ", 1.0, 0.1, 0.1],
            [" ", " ", " ", " ", 1.0, 0.1],
            [" ", " ", " ", " ", " ", 1.0],
        )  # " " are just for indent padding. never use them
        color_index1 = colorLookup.index(color1)
        color_index2 = colorLookup.index(color2)
        if color_index1 == color_index2:  # never
            return 1.0
        if color_index1 > color_index2:
            bigger = color_index1
            smaller = color_index2
        else:
            bigger = color_index2
            smaller = color_index1
        result = colorSimilalities[smaller][bigger]
        if type(result) is float:
            return result
        return 0.0  # fail safe

    def timedeltaSimple(self) -> timedelta:
        return self.bicycle2.detection_time - self.bicycle1.detection_time

    def timedeltaOrderless(self) -> timedelta:
        if self.bicycle1.detection_time < self.bicycle2.detection_time:
            early = self.bicycle1.detection_time
            later = self.bicycle2.detection_time
        else:
            early = self.bicycle2.detection_time
            later = self.bicycle1.detection_time
        return later - early

    def has7DaysPasseed(self) -> bool:
        return self.timedeltaOrderless().days > 7


def scorePerBicycle(
    newDetectCase: BicycleDetect, aroundCases: list[BicycleDetect]
) -> list[tuple[Bicycle, float]]:
    """
    gather every Bicycle from BicycleDetect
    """
    bicycles: list[Bicycle] = []

    def appendBicycle(detectCase: BicycleDetect) -> None:
        from schemas import Bicycle

        for bicycle in bicycles:
            if detectCase.bicycle_id == bicycle.bicycle_id:
                return
        if detectCase.bicycle_id is None:
            return
        bicycle = Bicycle.getOne(detectCase.bicycle_id)
        if bicycle is None:
            return
        bicycles.append(bicycle)

    for aroundCase in aroundCases:
        appendBicycle(aroundCase)

    result: list[tuple[Bicycle, float]] = []
    for bicycle in bicycles:
        detectCaseForBicycle = [
            case for case in aroundCases if case.bicycle_id == bicycle.bicycle_id
        ]
        scores: list[float] = []
        for compareTarget in detectCaseForBicycle:
            comparer = DetectComparer(newDetectCase, compareTarget)
            scores.append(comparer.simirality())
        if len(scores) == 0:
            scoreAvg = 0.0
        else:
            scoreAvg = sum(scores) / len(scores)
        result.append((bicycle, scoreAvg))
    return result


def getMostLikelyBicycle(
    bicyclesWithScores: list[tuple[Bicycle, float]],
) -> Bicycle | None:
    THRESHOLD = 0.7
    if len(bicyclesWithScores) == 0:
        return None

    logger.info(bicyclesWithScores)
    best_bicycle, best_score = max(bicyclesWithScores, key=lambda t: t[1])

    if best_score >= THRESHOLD:
        return best_bicycle
    return None


def classifyBicycleDetect(newDetectCase: BicycleDetect) -> Bicycle:
    from schemas import Bicycle

    bicycle = getMostLikelyBicycle(
        scorePerBicycle(newDetectCase, newDetectCase.getNearBicycleDetects())
    )
    if bicycle is None:
        bicycle = Bicycle(bicycle_id=0, handled_flg=False, abandoned_flg=False)
        bicycle.create()
    newDetectCase.bicycle_id = bicycle.bicycle_id
    try:
        newDetectCase.update()
    except NameError:  # FIXME implement
        logger.error(
            "couldn't update BicycleDetect of %s bicycle id", newDetectCase.instance_id
        )
        ...
    return bicycle


if __name__ == "__main__":
    from schemas import BicycleDetect, Bicycle

    # ダミーデータ
    dummy_db = [
        # 場所が近く、パーツも同じ
        BicycleDetect(
            instance_id=101,
            bicycle_id=4,
            runtime_id=10,
            coordinate_x=139.6304900,
            coordinate_y=35.4476003,
            detection_time=datetime(2025, 10, 28, 11, 30),
            image_path="test1.png",
            color="black",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        ),
        # 場所が近く、パーツも同じ
        BicycleDetect(
            instance_id=101,
            bicycle_id=4,
            runtime_id=10,
            coordinate_x=139.6305001,
            coordinate_y=35.4476004,
            detection_time=datetime(2025, 10, 28, 11, 30),
            image_path="test1.png",
            color="black",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        ),
        # 場所は遠いが、パーツは同じ
        BicycleDetect(
            instance_id=102,
            bicycle_id=5,
            runtime_id=10,
            coordinate_x=139.6400000,
            coordinate_y=35.4500000,
            detection_time=datetime(2025, 10, 29, 10, 00),
            image_path="test2.png",
            color="white",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        ),
        # 場所は遠いが、パーツは同じ
        BicycleDetect(
            instance_id=102,
            bicycle_id=5,
            runtime_id=10,
            coordinate_x=139.6400000,
            coordinate_y=35.4500000,
            detection_time=datetime(2025, 10, 29, 10, 00),
            image_path="test2.png",
            color="black",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        ),
        # 場所は近いが、パーツが違う
        BicycleDetect(
            instance_id=103,
            bicycle_id=6,
            runtime_id=10,
            coordinate_x=139.6305025,
            coordinate_y=35.4476015,
            detection_time=datetime(2025, 11, 10, 13, 00),
            image_path="test3.png",
            color="blue",
            has_basket=True,
            has_bateri=True,
            has_childseat=True,
        ),
        # 場所も遠く、パーツが違う
        BicycleDetect(
            instance_id=104,
            bicycle_id=7,
            runtime_id=10,
            coordinate_x=139.6400000,
            coordinate_y=35.4500000,
            detection_time=datetime(2025, 11, 10, 13, 00),
            image_path="test4.png",
            color="blue",
            has_basket=True,
            has_bateri=True,
            has_childseat=True,
        ),
    ]
    newDetectCase = BicycleDetect(
        instance_id=0,
        bicycle_id=None,
        runtime_id=None,
        coordinate_x=139.630502,
        coordinate_y=35.447601,
        detection_time=datetime(2025, 10, 28, 11, 30),
        image_path="testimage.png",
        color="black",
        has_basket=False,
        has_bateri=False,
        has_childseat=False,
    )
    print(scorePerBicycle(newDetectCase, dummy_db))
