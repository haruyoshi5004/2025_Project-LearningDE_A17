"""
スキーマ。fastAPIが使用するほか、各種機能にアクセスできる

通常のpythonクラスではなく、pydantic.BaseModelクラスを継承し実装する。
BaseModelクラスでは、通常のpythonクラス以上に強力な型チェックが行われるため、問題が発生しにくい。
実装方法については以下など。
https://zenn.dev/sh0nk/books/537bb028709ab9/viewer/2c02d7
"""

from __future__ import annotations
from typing import Any, Optional, TYPE_CHECKING
from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal, ROUND_CEILING
from logging import getLogger
import requests
from pathlib import Path
from uuid import UUID

import json

from fastapi import Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.exceptions import HTTPException
from pydantic import ValidationError, BaseModel, Field, field_serializer

from crud import (
    getConnectionToDB,
    DatabaseError,
    get_select,
    insert_query,
    update_query,
)
import auth
from comparer import DetectComparer

if TYPE_CHECKING:
    from fileServer import FileServerContentBicycle

logger = getLogger("bicyclecheck.schemas")


"""
sqlデータベースに接続
"""


def connectToDB():
    try:
        conn = getConnectionToDB()
    except DatabaseError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR) from e
    return conn


"""
sqlデータベースに接続する抽象クラス
"""


class SqlObject(ABC):

    @classmethod
    @abstractmethod
    def getTableName(cls) -> str:
        """
        DB上のテーブル名を取得する
        """

        raise NotImplementedError()

    @classmethod
    @abstractmethod
    def getOne(cls, id: int) -> Any | None:
        """
        指定されたidを元に、DB上のレコードを一つ取得する (cRud)
        """
        f"SELECT * FROM {cls.getTableName()} where id={id} LIMIT 1"

    # @classmethod
    # @abstractmethod
    # def getAll(cls) -> list:
    #     """
    #     DBのテーブルから全ての要素を取得する (cRud)
    #     """
    #     f"SELECT * FROM {cls.getTableName()}"

    @abstractmethod
    def create(self) -> None:
        """
        スキーマインスタンスを元に、DB上にレコードを追加する (Crud)
        """

    def update(self) -> None:
        """
        スキーマインスタンスを元に、DB上のレコードを更新する (crUd)
        """

    # def delete(self) -> None:
    #      """
    #      スキーマインスタンスのidを元に、DB上のレコードを削除する (cruD)
    #      """


class Schema(BaseModel, SqlObject):
    """
    スキーマの抽象クラス。
    """

    pass


class Bicycle(Schema):
    """
    自転車クラス。DB上のbike_infoテーブルと対応。
    """

    bicycle_id: int = Field(alias="bicycle_id")
    handled_flg: bool
    abandoned_flg: bool

    @classmethod
    def getTableName(cls) -> str:
        return "bike_info"

    def create(self) -> None:
        query = f"INSERT INTO {self.getTableName()} ( handled_flg, abandoned_flg ) VALUES (%s, %s)"
        value = (self.handled_flg, self.abandoned_flg)
        conn = connectToDB()
        id = insert_query(query, value, conn)
        if id is not None:
            self.bicycle_id = id

    @classmethod
    def getOne(
        cls,
        id: int,
    ) -> Bicycle | None:
        """
        指定されたidを元に、bike_infoテーブルからデータを一つ取得し、Bicycleスキーマのインスタンスにする。
        """
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE bicycle_id={id}"
        rows: list[dict] = get_select(query, conn)
        if rows and isinstance(rows, list):
            try:
                return Bicycle(**rows[0])
            except ValidationError as e:
                raise ValueError(f"failed to validate data: {e}") from e
        return None

    def getDetects(self) -> list[BicycleDetect]:
        """
        この自転車idに紐づいている自転車発見事例を全て取得する
        """
        return BicycleDetect.getByBicycleId(self.bicycle_id)

    def update(self) -> None:
        conn = connectToDB()
        query = f"UPDATE {self.getTableName()} SET handled_flg=%s, abandoned_flg=%s WHERE bicycle_id=%s"
        value = (
            self.handled_flg,
            self.bicycle_id,
        )
        update_query(query, value, conn)

    def getDetectsByDateOrder(self, limit: int) -> list[BicycleDetect]:
        return BicycleDetect.getByDateOrder(self.bicycle_id, limit)

    def updateAbandoned(self) -> bool:
        detects = self.getDetectsByDateOrder(2)
        if len(detects) < 2:
            return False
        newest = detects[0]
        older = detects[1]
        comparer = DetectComparer(newest, older)
        self.abandoned_flg = comparer.has7DaysPasseed()
        conn = connectToDB()
        query = f"UPDATE {self.getTableName()} SET abandoned_flg=%s WHERE bicycle_id=%s"
        value = (
            self.abandoned_flg,
            self.bicycle_id,
        )
        update_query(query, value, conn)
        return self.abandoned_flg


class BicycleDetect(Schema):
    """
    自転車検出事例クラス。
    座標情報を扱う。
    座標は、DB内では[チャンク座標 + 端数座標]形態で、この :class:`BicycleDetect` クラス内では実座標形態で扱う。
    - 静的メソッド
        1. 実座標を[チャンク座標 + 端数座標]に変換する純粋関数
        2. [チャンク座標 + 端数座標]を実座標に変換する純粋関数
    - クラスメソッド
        1. 特定の座標に近い検出事例を全て抜き出す。
    """

    instance_id: int = Field(...)
    bicycle_id: Optional[int] = Field(...)
    runtime_id: Optional[int] = Field(...)
    detection_time: datetime = Field(...)
    coordinate_x: float = Field(...)
    coordinate_y: float = Field(...)
    image_path: str = Field(...)
    color: str = Field(...)
    has_basket: bool = Field(...)
    has_bateri: bool = Field(...)
    has_childseat: bool = Field(...)
    address: str = Field(default="横浜市")

    def create(self) -> None:
        x_chunk, x_fractional = self.coordinateActualToChunked(self.coordinate_x)
        y_chunk, y_fractional = self.coordinateActualToChunked(self.coordinate_y)
        address = self.getAddress()
        query = f"INSERT INTO {self.getTableName()}(bicycle_id,runtime_id,detection_time,x_chunk,y_chunk,x_fractional,y_fractional,image_path,color,has_basket,has_bateri,has_childseat,address) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
        value = (
            self.bicycle_id,
            self.runtime_id,
            self.detection_time,
            x_chunk,
            y_chunk,
            x_fractional,
            y_fractional,
            self.image_path,
            self.color,
            self.has_basket,
            self.has_bateri,
            self.has_childseat,
            address,
        )
        conn = connectToDB()
        id = insert_query(query, value, conn)
        if id is not None:
            self.instance_id = id

    @field_serializer("detection_time")
    def serializeDatetime(self, datetime: datetime) -> str:
        return datetime.isoformat()

    def getAddress(self) -> str:
        try:
            filepath = Path("configs/secrets.json")
            with open(filepath, "r", encoding="utf-8") as file:
                data = json.load(file)
                APIkey = data["APIKey"]
            url = "https://map.yahooapis.jp/geoapi/V1/reverseGeoCoder"
        except KeyError:
            return "error"
        params = {
            "appid": APIkey,
            "lat": self.coordinate_y,
            "lon": self.coordinate_x,
            "output": "json",
        }
        try:
            response = requests.get(url, params=params)
            json_data = response.json()
            if json_data == None:
                data = self.address
            else:
                data = json_data["Feature"][0]["Property"]["Address"]
        except KeyError:
            return "errror"
        return data

    @classmethod
    def getTableName(cls) -> str:
        return "kensys_info"

    @classmethod
    def getByDateOrder(cls, bicycle_id: int, limit: int) -> list[BicycleDetect]:
        if limit <= 0:
            limit = 1
        conn = connectToDB()
        query = (
            f"SELECT * FROM {cls.getTableName()} "
            f"WHERE bicycle_id = {bicycle_id} "
            f"ORDER BY detection_time DESC LIMIT {limit}"
        )
        rows: list[dict] = get_select(query, conn)
        result: list[BicycleDetect] = []
        for row in rows:
            result.append(cls.rawToBicycleDetect(row))
        return result

    @classmethod
    def coordinateActualToChunked(cls, coordinateActual: float) -> tuple[int, float]:
        chunk_size = Decimal("0.0002")

        a = coordinateActual
        b = str(a)
        x = Decimal(b)
        inp_int = int(x)
        inp_frac = x - inp_int

        if inp_int >= 100:
            center = "139.4640"  # 経度
        else:
            center = "35.3160"  # 緯度

        ce_center = Decimal(center)
        ce_int = int(ce_center)
        ce_frac = ce_center - ce_int

        inte_int = inp_int - ce_int
        inte_frac = (inte_int + inp_frac) - ce_frac

        chunk_int = inte_frac // chunk_size
        chunk_mod = inte_frac % chunk_size

        return (int(chunk_int), float(chunk_mod))

    @classmethod
    def coordinateChunkedToActual(
        cls, chunkedCoordinate: tuple[int, float], lgt: bool
    ) -> float:
        # lgt True for x-lnt
        # lgt False for y-lat
        s = Decimal("0.0002")  # チャンクサイズ
        a = Decimal(str(chunkedCoordinate[0]))
        b = Decimal(str(chunkedCoordinate[1]))
        if lgt:
            x = Decimal("139.4640")
        else:
            x = Decimal("35.3160")
        map_zah = (a * s) + b + x
        return float(map_zah)

    @classmethod
    def getOne(cls, id: int) -> BicycleDetect | None:
        """
        指定されたidを元に、bike_infoテーブルからデータを一つ取得し、Bicycleスキーマのインスタンスにする。
        DB上では座標はチャンク番号と端数番号に分解されているので、 coordinateChunkedToActualを利用して実座標に変換すること。
        """
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE instance_id = {id} LIMIT 1"
        rows: list[dict] = get_select(query, conn)
        if rows and isinstance(rows, list):
            return cls.rawToBicycleDetect(rows[0])
        return None

    @classmethod
    def getCount(cls):
        conn = connectToDB()
        query = f"SELECT COUNT(*) AS con FROM {cls.getTableName()};"
        rows = get_select(query, conn)
        return rows

    @classmethod
    def getsome(cls, page: int) -> list[BicycleDetect]:
        conn = connectToDB()
        if page < 1:
            page = 1

        limit = 20
        offset = (page - 1) * limit
        query = f"SELECT * FROM {cls.getTableName()} ORDER BY bicycle_id ASC LIMIT {limit} OFFSET {offset};"
        rows = get_select(query, conn)
        result: list[BicycleDetect] = []
        for row in rows:
            result.append(cls.rawToBicycleDetect(row))
        return result

    @classmethod
    def rawToBicycleDetect(cls, raw: dict) -> BicycleDetect:
        coordinateY = cls.coordinateChunkedToActual(
            (raw["y_chunk"], raw["y_fractional"]), False
        )
        coordinateX = cls.coordinateChunkedToActual(
            (raw["x_chunk"], raw["x_fractional"]), True
        )
        return BicycleDetect(
            **{**raw, "coordinate_x": coordinateX, "coordinate_y": coordinateY}
        )

    @classmethod
    def getByBicycleId(cls, bicycleId: int) -> list[BicycleDetect]:
        """
        DB上から、特定の自転車idに紐づいている発見事例レコードを全て取得する
        """
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} where bicycle_id={bicycleId}"
        result: list[BicycleDetect] = []
        rows: list[dict] = get_select(query, conn)
        for row in rows:
            result.append(cls.rawToBicycleDetect(row))
        return result

    @classmethod
    def getByRuntimeId(cls, runtime_id: int) -> list[BicycleDetect]:
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE runtime_id = {runtime_id}"
        result: list[BicycleDetect] = []
        rows: list[dict] = get_select(query, conn)
        for row in rows:
            result.append(cls.rawToBicycleDetect(row))
        return result

    @classmethod
    def getByCoordinates(
        cls, coordinate_x: float, coordinate_y: float, radius: float
    ) -> list[BicycleDetect]:
        """
        指定された座標に近い自転車検出事例を全て取得する。
        「近い座標」の考慮にはチャンク座標を用いる。
        """
        coordinate_chunk_x = cls.coordinateActualToChunked(coordinate_x)[0]
        coordinate_chunk_y = cls.coordinateActualToChunked(coordinate_y)[0]

        chunkradius_x = cls.meter_to_chunk(radius, False)
        chunkradius_y = cls.meter_to_chunk(radius, True)

        max_cordinate_x = coordinate_chunk_x + chunkradius_x
        min_cordinate_x = coordinate_chunk_x - chunkradius_x
        max_cordinate_y = coordinate_chunk_y + chunkradius_y
        min_cordinate_y = coordinate_chunk_y - chunkradius_y

        conn = connectToDB()
        query = f"""
            SELECT * FROM {cls.getTableName()}
            WHERE x_chunk BETWEEN {min_cordinate_x} AND {max_cordinate_x}
            AND y_chunk BETWEEN {min_cordinate_y} AND {max_cordinate_y};
        """
        rows: list[dict] = get_select(query, conn)
        result: list[BicycleDetect] = []

        for row in rows:
            for key, value in row.items():
                if isinstance(value, datetime):
                    row[key] = value.strftime("%Y-%m-%d %H:%M:%S")

            # 実座標に変換
            row["coordinate_x"] = cls.coordinateChunkedToActual(
                (row["x_chunk"], row["x_fractional"]), lgt=True
            )
            row["coordinate_y"] = cls.coordinateChunkedToActual(
                (row["y_chunk"], row["y_fractional"]), lgt=False
            )
            # 実距離でフィルタ
            # dx = (row["coordinate_x"] - coordinate_x) * 111320
            # dy = (row["coordinate_y"] - coordinate_y) * 111320 * math.cos(math.radians(coordinate_x))
            # distance = sqrt(dx**2 + dy**2)

            # if distance <= radius:
            result.append(cls.rawToBicycleDetect(row))

        return result

    def getBicycle(self) -> Bicycle | None:
        """
        自身の持つ自転車idの紐づく自転車を取得する
        """
        if self.bicycle_id is None:
            logger.warning(
                "bicycleDetect: %s has tried to acccess bicycle despite its bicycle_id is None",
                self.instance_id,
            )
            return None
        bicycle = Bicycle.getOne(self.bicycle_id)
        if bicycle is None:
            logger.warning(
                "bicycleDetect: %s has tried to access bicycle %s despite its None",
                self.instance_id,
                self.bicycle_id,
            )
        return bicycle

    def getNearBicycleDetects(self) -> list[BicycleDetect]:
        """
        自身の座標に近い自転車検出事例を全て取得する。
        自身は除外。
        """
        RADIUS = 10  # FIXME 適切な値

        allCase = BicycleDetect.getByCoordinates(
            self.coordinate_x, self.coordinate_y, RADIUS
        )
        return [case for case in allCase if case.instance_id != self.instance_id]

    def getSharedBicycleDetects(self) -> list[BicycleDetect]:
        """
        紐づけられた自転車を共有する検出事例を全て取得する。
        自身は除外
        """
        bicycle = self.getBicycle()
        if bicycle is None:
            return []
        result: list[BicycleDetect] = []
        allDetects = bicycle.getDetects()
        for detect in allDetects:
            if detect.instance_id == self.instance_id:
                continue
            result.append(detect)
        return result

    @staticmethod
    def meter_to_chunk(meter: float, lat_based: bool = True) -> int:
        """
        半径(m)をチャンク数に変換する。
        - latitude: 現在地の緯度or経度（例: 35.465）
        - lat_based=True なら緯度方向（南北）
        - lat_based=False なら経度方向（東西）でcos(緯度)補正を自動適用
        """
        chunk_size = Decimal("0.0002")
        if lat_based:
            earth_radius_m = Decimal("111300")  # 緯度方向
        else:
            earth_radius_m = Decimal("91800")  # 経度方向
        x = Decimal(meter) / earth_radius_m
        x = x.quantize(Decimal("0.00000000000001"), rounding=ROUND_CEILING)
        chunk_x = x // chunk_size
        chunk_x = chunk_x.to_integral_value(rounding=ROUND_CEILING)
        chunk_float_x = (x / chunk_size) - chunk_x
        if chunk_float_x != 0:
            chunk_x = chunk_x + 1
        return int(chunk_x)

    def update(self) -> None:
        conn = connectToDB()
        x_chunk, x_fractional = self.coordinateActualToChunked(self.coordinate_x)
        y_chunk, y_fractional = self.coordinateActualToChunked(self.coordinate_y)
        address = self.getAddress()
        query = f"UPDATE {self.getTableName()} SET bicycle_id = %s,detection_time=%s,x_chunk=%s,y_chunk=%s,x_fractional=%s,y_fractional=%s,color=%s,image_path=%s,has_basket=%s,has_bateri=%s,has_childseat=%s,address=%s WHERE instance_id=%s"
        value = (
            self.bicycle_id,
            self.detection_time,
            x_chunk,
            y_chunk,
            x_fractional,
            y_fractional,
            self.color,
            self.image_path,
            self.has_basket,
            self.has_bateri,
            self.has_childseat,
            address,
            self.instance_id,
        )
        update_query(query, value, conn)


class Area(Schema):
    """
    管区クラス。
    """

    district_id: int = Field(...)
    name: str = Field(...)

    @classmethod
    def getTableName(cls) -> str:
        return "district_info"

    def create(self) -> None:
        query = f"INSERT INTO {self.getTableName()}(name) VALUES (%s)"
        value = (self.name,)
        conn = connectToDB()
        id = insert_query(query, value, conn)
        if id is not None:
            self.district_id = id

    @classmethod
    def getOne(cls, id: int) -> Area | None:
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE district_id = {id} LIMIT 1"
        rows: list[dict] = get_select(query, conn)
        if rows and isinstance(rows, list):
            return Area(**rows[0])
        return None

    def getCars(self) -> list[Car]:
        """
        この管区に紐づく車両クラスを全て取得する
        """
        return Car.getByAreaId(self.district_id)


class Car(Schema):
    """
    車両クラス。
    """

    vehicle_id: int = Field(...)
    vehicle_name: str = Field(...)
    district_id: int = Field(...)

    @classmethod
    def getTableName(cls) -> str:
        return "car_info"

    def create(self) -> None:
        query = f"INSERT INTO {self.getTableName()}(vehicle_name,district_id) VALUES (%s,%s)"
        value = (
            self.vehicle_name,
            self.district_id,
        )
        conn = connectToDB()
        id = insert_query(query, value, conn)
        if id is not None:
            self.vehicle_id = id

    @classmethod
    def getOne(cls, id: int) -> Car | None:
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE vehicle_id = {id} LIMIT 1"
        rows: list[dict] = get_select(query, conn)
        if rows and isinstance(rows, list):
            return Car(**rows[0])
        return None

    @classmethod
    def getByAreaId(cls, areaId: int) -> list[Car]:
        """
        特定の管区に紐づく車両を全て取得する
        """
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE district_id = {areaId}"
        result: list[Car] = []
        rows: list[dict] = get_select(query, conn)
        for row in rows:
            result.append(Car(**row))
        return result

    def getRuns(self) -> list[Run]:
        """
        この車両に紐づく走行を全て取得する
        """
        return Run.getByCarId(self.vehicle_id)


class Run(Schema):
    """
    走行
    """

    runtime_id: int = Field(...)
    vehicle_id: int = Field(...)
    user_id: int = Field(...)
    Run_start: datetime = Field(...)
    Run_fin: datetime = Field(...)

    @field_serializer("Run_start", "Run_fin")
    def serializeDatetime(self, datetime: datetime) -> str:
        return datetime.isoformat()

    @classmethod
    def getTableName(cls) -> str:
        return "run_info"

    def create(self) -> None:
        query = f"INSERT INTO {self.getTableName()}(vehicle_id,user_id,Run_start,Run_fin) VALUES (%s,%s,%s,%s)"
        value = (
            self.vehicle_id,
            self.user_id,
            self.Run_start,
            self.Run_fin,
        )
        conn = connectToDB()
        id = insert_query(query, value, conn)
        if id is not None:
            self.runtime_id = id

    @classmethod
    def getOne(cls, id: int) -> Run | None:
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE runtime_id = {id} LIMIT 1"
        rows: list[dict] = get_select(query, conn)
        if rows and isinstance(rows, list):
            return Run(**rows[0])
        return None

    @classmethod
    def getByCarId(cls, carId: int) -> list[Run]:
        """
        特定の車両に紐づく走行を全て取得する
        """
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE vehicle_id = {carId}"
        result: list[Run] = []
        rows: list[dict] = get_select(query, conn)
        for row in rows:
            result.append(Run(**row))
        return result

    @classmethod
    def getByUserId(cls, userId: int) -> list[Run]:
        """
        特定のユーザーに紐づく走行を全て取得する
        """
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE user_id = {userId}"
        result: list[Run] = []
        rows: list[dict] = get_select(query, conn)
        for row in rows:
            result.append(Run(**row))
        return result

    def getBicycleDetects(self) -> list[BicycleDetect]:
        return BicycleDetect.getByRuntimeId(self.runtime_id)


class User(Schema):
    """
    ユーザー基底クラス。
    """

    user_id: int = Field(...)
    name: str = Field(...)
    email: str = Field(...)

    @classmethod
    def getTableName(cls) -> str:
        return "user_info"

    def create(self) -> None:
        raise NotImplementedError("don't use this")

    @classmethod
    def login(cls, form: OAuth2PasswordRequestForm = Depends()) -> "AccessToken":
        if not auth.AuthUser(form.username, form.password):
            logger.info("login attempt to '%s'. fail", form.username)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        logger.info("login attempt to %s", form.username)
        tokenbody = auth.generateToken(form.username)
        return AccessToken(access_token=tokenbody, token_type="bearer")

    @classmethod
    def getOne(cls, id: int) -> Any | None:
        raise NotImplementedError("don't use this")

    @classmethod
    def require(cls, user: User | None = Depends(auth.getCurrentUser)) -> User | None:
        if user:
            logger.info("user %s got required", user.user_id)
        return user

    def getRuns(self) -> list[Run]:
        return Run.getByUserId(self.user_id)


class UserSql(User):
    """
    ユーザーのDB寄りクラス。
    """

    hashedPassword: str = Field(..., alias="password")

    @classmethod
    def getTableName(cls) -> str:
        return "user_info"

    def create(self) -> None:
        query = (
            f"INSERT INTO {self.getTableName()}(name,email,password) VALUES (%s,%s,%s)"
        )
        value = (self.name, self.email, self.hashedPassword)
        conn = connectToDB()
        insert_query(query, value, conn)

    @classmethod
    def getOne(cls, email: str) -> UserSql | None:
        conn = connectToDB()
        query = f"SELECT * FROM {cls.getTableName()} WHERE email = '{email}' LIMIT 1"
        rows: list[dict] = get_select(query, conn)
        if rows and isinstance(rows, list):
            user = UserSql(**rows[0])
            return user
        return None

    def asUser(self) -> User:
        return User(**self.model_dump())


class AccessToken(BaseModel):
    access_token: str
    token_type: str


if __name__ == "__main__":
    NEVER = False
    if NEVER:
        Bicycle(bicycle_id=1, handled_flg=True, abandoned_flg=False)
        user = UserSql(
            user_id=1,
            name="johndoe",
            email="test@example.com",
            password=auth.hashPassword("test"),
        )
        # User.login()
        BicycleDetect(**{})
        Area(**{})
        Car(**{})
        Run(**{})
        User(**{})
