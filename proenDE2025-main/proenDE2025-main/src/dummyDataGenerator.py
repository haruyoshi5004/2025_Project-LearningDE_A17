from uuid import UUID, uuid4
from datetime import datetime

from cv2 import imread
from cv2.typing import MatLike
from fileServer import FileServerContentBicycle
from schemas import UserSql, User, Car, Run, Bicycle, BicycleDetect, Schema


def prepareUser(username: str) -> User | None:
    userDB = UserSql.getOne(username)
    if userDB is None:
        return None
    user = userDB.asUser()
    return user


def prepareDummyImage() -> FileServerContentBicycle | None:
    bicycle = imread("tmp/bicycle.jpg")
    raw = imread("tmp/raw.jpg")
    if bicycle is None or raw is None:
        return None
    target = FileServerContentBicycle.newEntry(bicycle, raw)
    return target


if __name__ == "__main__":
    user = prepareUser(input("input username: "))
    if user is None:
        print("no user. check src/auth.py for adding dummy user")
        exit(-1)
    fscBicycle = prepareDummyImage()
    if fscBicycle is None:
        print("put both image in tmp/")
        exit(-1)

    vehicle = Car.getOne(1)
    if vehicle is None:
        vehicle = Car(vehicle_id=0, vehicle_name="testCar", district_id=1)
        vehicle.create()

    run1 = Run(
        runtime_id=0,
        vehicle_id=vehicle.vehicle_id,
        user_id=user.user_id,
        Run_start=datetime(2025, 10, 28, 10, 0),
        Run_fin=datetime(2025, 10, 28, 20, 0),
    )
    run1.create()
    bicycle1 = Bicycle(bicycle_id=0, handled_flg=False, abandoned_flg=True)
    bicycle1.create()
    bicycle2 = Bicycle(bicycle_id=0, handled_flg=False, abandoned_flg=False)
    bicycle2.create()
    cases1 = [
        BicycleDetect(
            instance_id=0,
            bicycle_id=bicycle2.bicycle_id,
            runtime_id=None,
            coordinate_x=139.6216,
            coordinate_y=35.46022,
            detection_time=datetime(2025, 10, 28, 11, 30),
            image_path=str(fscBicycle.uuid),
            color="black",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        ),
        BicycleDetect(
            instance_id=0,
            bicycle_id=bicycle1.bicycle_id,
            runtime_id=None,
            coordinate_x=139.62095,
            coordinate_y=35.460059,
            detection_time=datetime(2025, 10, 28, 13, 50),
            image_path=str(fscBicycle.uuid),
            color="black",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        ),
    ]
    for case in cases1:
        case.runtime_id = run1.runtime_id
        case.create()
    run2 = Run(
        runtime_id=0,
        vehicle_id=vehicle.vehicle_id,
        user_id=user.user_id,
        Run_start=datetime(2025, 11, 18, 10, 0),
        Run_fin=datetime(2025, 11, 18, 20, 0),
    )
    run2.create()
    cases2 = [
        BicycleDetect(
            instance_id=0,
            bicycle_id=bicycle1.bicycle_id,
            runtime_id=None,
            coordinate_x=139.62106,
            coordinate_y=35.46014,
            detection_time=datetime(2025, 11, 25, 14, 30),
            image_path=str(fscBicycle.uuid),
            color="blue",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        ),
    ]
    for case in cases2:
        case.runtime_id = run2.runtime_id
        case.create()
    print("done")
