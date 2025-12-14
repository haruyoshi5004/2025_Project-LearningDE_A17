from typing import Optional, Annotated
from datetime import datetime
from pathlib import Path
import asyncio
from logging import getLogger
from uuid import uuid4

from yaml import load as loadYaml, FullLoader
from json import load as loadJson
import httpx

from pydantic import BaseModel, Field
from fastapi import (
    APIRouter,
    Depends,
    status,
    Request,
    UploadFile,
    BackgroundTasks,
    Form,
)
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, FileResponse, Response
from fastapi.exceptions import HTTPException

from auth import hashPassword, ACCESS_TOKEN_COOKIE_NAME, ACCESS_TOKEN_EXPIRE_MINUTES
from schemas import User, Bicycle, BicycleDetect, Area, Run, Car, UserSql, AccessToken
from fileServer import (
    FileServerContentVideo,
    FileServerContentRawFrame,
    FileServerContentBicycle,
)
from mp4extract import Mp4File

logger = getLogger(f"uvicorn.debug")

routerUser = APIRouter(dependencies=[Depends(User.require)])
routerPublic = APIRouter()


def jsonifyBicycleDetect(bicycleDetect: BicycleDetect) -> dict:
    bicycle = bicycleDetect.getBicycle()
    return {
        "instance_id": bicycleDetect.instance_id,
        "bicycle_id": bicycleDetect.bicycle_id,
        "runtime_id": bicycleDetect.runtime_id,
        "detection_time": bicycleDetect.detection_time.strftime("%Y-%m-%d %H:%M:%S"),
        "coordinate_x": bicycleDetect.coordinate_x,
        "coordinate_y": bicycleDetect.coordinate_y,
        "color": bicycleDetect.color,
        "has_basket": bicycleDetect.has_basket,
        "has_childseat": bicycleDetect.has_childseat,
        "image_path": bicycleDetect.image_path,
        "address": bicycleDetect.address,
        "handled_flg": bicycle.handled_flg if bicycle else False,
        "isAbandoned": bicycle.updateAbandoned() if bicycle else False,
    }


# API Key読み込み
def loadYahooGisAPIKey() -> str | None:
    filepath = Path("configs/secrets.json")
    try:
        with open(filepath, "r", encoding="utf-8") as file:
            result = loadJson(file)["APIKey"]
        return result
    except FileNotFoundError:
        # TODO logger
        return None
    except KeyError:
        # TODO logger
        return None


@routerPublic.post(
    "/api/users/login",
    response_class=JSONResponse,
    description="get token from email and password",
)
async def login(response: Response, token: AccessToken = Depends(User.login)):
    max_age_seconds = ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=ACCESS_TOKEN_COOKIE_NAME,
        value=token.access_token,
        httponly=True,
        samesite="lax",
        max_age=max_age_seconds,
        expires=max_age_seconds,
        path="/",
    )
    response.status_code = status.HTTP_200_OK
    return response


@routerUser.get("/api/users/me", response_class=JSONResponse)
async def checkUser(user: User | None = Depends(User.require)):
    print(type(user))
    if user is None:
        return JSONResponse({"username": None}, status_code=status.HTTP_404_NOT_FOUND)
    else:
        return JSONResponse(user.model_dump(), status_code=status.HTTP_200_OK)


@routerUser.get("/api/bicycle", response_class=JSONResponse)
async def getBicycle(bicycle: Bicycle | None = Depends(Bicycle.getOne)):
    if bicycle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    return JSONResponse(bicycle.model_dump(), status_code=status.HTTP_200_OK)


@routerUser.get("/api/bicycledetect", response_class=JSONResponse)
async def getBicyclesdetect(
    bicycledetect: BicycleDetect | None = Depends(BicycleDetect.getOne),
):
    if bicycledetect is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    return JSONResponse(bicycledetect.model_dump(), status_code=status.HTTP_200_OK)


@routerUser.get("/api/area", response_class=JSONResponse)
async def getArea(area: Area | None = Depends(Area.getOne)):
    if area is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    return JSONResponse(area.model_dump(), status_code=status.HTTP_200_OK)


@routerUser.get("/api/car", response_class=JSONResponse)
async def getCar(car: Car | None = Depends(Car.getOne)):
    if car is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    return JSONResponse(car.model_dump(), status_code=status.HTTP_200_OK)


@routerUser.get("/api/run", response_class=JSONResponse)
async def getRun(car: Run | None = Depends(Run.getOne)):
    if car is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
    return JSONResponse(car.model_dump(), status_code=status.HTTP_200_OK)


@routerPublic.get("/api/map", response_class=JSONResponse)
async def api_bicycle_map(bicycleDetects=Depends(BicycleDetect.getByCoordinates)):
    result: list[dict] = []
    bicycle_id: dict[int, dict] = {}
    for bicycleDetect in bicycleDetects:
        result.append(jsonifyBicycleDetect(bicycleDetect))
    return JSONResponse(content=result, status_code=status.HTTP_200_OK)


@routerUser.get("/api/bike_list", response_class=JSONResponse)
def get_lis_con(request: Request, page: int):
    bicycleDetects = BicycleDetect.getsome(page)
    result: list[dict] = []
    for bicycleDetect in bicycleDetects:
        result.append(jsonifyBicycleDetect(bicycleDetect))
    return JSONResponse(content=result, status_code=status.HTTP_200_OK)


@routerUser.get("/api/countList", response_class=JSONResponse)
def get_list(request: Request):
    result = BicycleDetect.getCount()
    return JSONResponse(content=result, status_code=status.HTTP_200_OK)


@routerUser.get("/api/prepareDummyData/{email}", response_class=JSONResponse)
def prepareDummies(request: Request, email: str):
    user = UserSql.getOne(email)
    if user is None:
        return JSONResponse({"message": "didn't run. no user"})
    user = user.asUser()
    try:
        bicycle = Bicycle(bicycle_id=0, handled_flg=False, abandoned_flg=False)
        bicycle.create()
        area = Area(district_id=0, name="test")
        area.create()
        car = Car(vehicle_id=0, vehicle_name="test car", district_id=area.district_id)
        car.create()
        run = Run(
            runtime_id=0,
            vehicle_id=car.vehicle_id,
            user_id=user.user_id,
            Run_start=datetime(2025, 10, 28, 10),
            Run_fin=datetime(2025, 10, 28, 15),
        )
        run.create()
        bicycleDetect1 = BicycleDetect(
            instance_id=0,
            bicycle_id=bicycle.bicycle_id,
            runtime_id=run.runtime_id,
            coordinate_x=139.630502,
            coordinate_y=35.447601,
            detection_time=datetime(2025, 10, 28, 11, 30),
            image_path=str(uuid4()),
            color="black",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        )
        bicycleDetect1.create()
        bicycleDetect2 = BicycleDetect(
            instance_id=0,
            bicycle_id=bicycle.bicycle_id,
            runtime_id=run.runtime_id,
            coordinate_x=139.6305001,
            coordinate_y=35.4476004,
            detection_time=datetime(2025, 10, 28, 13, 50),
            image_path=str(uuid4()),
            color="black",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        )
        bicycleDetect2.create()
        bicycleDetect3 = BicycleDetect(
            instance_id=3,
            bicycle_id=bicycle.bicycle_id,
            runtime_id=run.runtime_id,
            coordinate_x=139.6305010,
            coordinate_y=35.447601,
            detection_time=datetime(2025, 10, 28, 14, 30),
            image_path=str(uuid4()),
            color="blue",
            has_basket=False,
            has_bateri=False,
            has_childseat=False,
        )
        bicycleDetect3.create()
        return JSONResponse({"message": "created"})
    except:  # TODO proper error handle
        return JSONResponse({"message": "didn't run"})


@routerUser.post(f"/api/upload_files")
async def create_file(
    request: Request,
    backgroundtasks: BackgroundTasks,
    files: list[UploadFile],
    user: User | None = Depends(User.require),
):
    if user is None:
        logger.warning("user is None")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED)
    logger.info("user %s is uploading videos", user.name)
    if len(files) == 0:
        return Response(status_code=status.HTTP_400_BAD_REQUEST)
    starttime: Optional[datetime] = None
    endtime: Optional[datetime] = None

    videoDirs: list[FileServerContentVideo] = []
    for file in files:
        print(file)
        logger.info("new file is being uploaded: %s", file.filename)
        if file.filename is None:
            logger.warning("filename of the video is invalid: %s", file.filename)
            return Response(status_code=status.HTTP_400_BAD_REQUEST)
        if not Mp4File.isFilenameParsable(file.filename):
            message = "video filename is empty"
            logger.info(message)
            return Response(status_code=status.HTTP_400_BAD_REQUEST)
        target = FileServerContentVideo.newEntry(file.file, file.filename, 0)
        mp4file = Mp4File(target.getVideoPath())
        fileStarttime = mp4file.getStartDate()
        fileEndtime = mp4file.getEndDate()
        if starttime is None or fileStarttime < starttime:
            starttime = fileStarttime
        if endtime is None or endtime < fileEndtime:
            endtime = fileEndtime
        videoDirs.append(target)
    if starttime is None or endtime is None:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"message": "failed to process date"},
        )  # unlikely happens
    run = Run(
        runtime_id=0,
        vehicle_id=1,
        user_id=user.user_id,
        Run_start=starttime,
        Run_fin=endtime,
    )
    run.create()
    logger.info("runid: %s", run.runtime_id)
    for videoDir in videoDirs:
        videoDir.writeInfo(run.runtime_id)
        backgroundtasks.add_task(
            FileServerContentRawFrame.extractFromOneVideo, videoDir
        )
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"message": "accepted", "runId": run.runtime_id},
    )


@routerUser.get("/api/detectsOfRun")
def detectsOfRun(
    request: Request,
    bicycleDetects=Depends(BicycleDetect.getByRuntimeId),
) -> JSONResponse:
    result = []
    for bicycleDetect in bicycleDetects:
        result.append(jsonifyBicycleDetect(bicycleDetect))
    return JSONResponse(result, status_code=status.HTTP_200_OK)


@routerUser.get("/api/bicycleImages/{uuid}", response_class=FileResponse)
def getBicycleImage(request: Request, uuid: str):
    try:
        target = FileServerContentBicycle(uuid)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    if not target.exists():
        return JSONResponse(
            {"message": "file not found"}, status_code=status.HTTP_404_NOT_FOUND
        )
    return FileResponse(target.getBicycleClipPath(), status_code=200)


class NewUserForm(BaseModel):
    # ゴミみたいな位置に書くことになったけど許せ！！
    """
    新しいユーザーとして登録される情報
    """
    login_id: str = Field(...)
    password: str = Field(...)


@routerUser.post("/api/users/new")
def newUser(request: Request, newUserForm: Annotated[NewUserForm, Form()]):
    logger.info("new user form received: %s", newUserForm.login_id)
    newUser = UserSql(
        user_id=0,
        name="dummy",
        email=newUserForm.login_id,
        password=hashPassword(newUserForm.password),
    )
    newUser.create()
    return JSONResponse(
        {"message": "ok", "id": newUser.user_id}, status_code=status.HTTP_200_OK
    )

@routerUser.get("/api/detectDetail")
def detectDetail(request: Request, target: BicycleDetect | None = Depends(BicycleDetect.getOne)):
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    result: dict[str, dict | list] = {}
    bicycle = target.getBicycle()
    sharesRaw = target.getSharedBicycleDetects()
    shares: list[dict] = []
    for shareRaw in sharesRaw:
        shares.append(jsonifyBicycleDetect(shareRaw))
    result["target"] = jsonifyBicycleDetect(target)
    result["shared"] = shares
    return JSONResponse(result, status_code=status.HTTP_200_OK)
