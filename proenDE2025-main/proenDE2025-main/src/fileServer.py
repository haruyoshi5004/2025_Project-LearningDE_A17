from __future__ import annotations
from uuid import UUID, uuid4
from typing import Optional, overload, BinaryIO, TYPE_CHECKING
from pathlib import Path
import os
from shutil import rmtree, copyfileobj
from abc import ABC, abstractmethod
from logging import getLogger

from json import load as loadJson, dump as dumpJson
import cv2
from cv2.typing import MatLike
from datetime import datetime

from mp4extract import Mp4File, FrameUnifiedInfo, singlecoordinateType
from yolobicycle import extractBicycles, BicyclePartsCheck
from comparer import classifyBicycleDetect

if TYPE_CHECKING:
    from schemas import BicycleDetect

logger = getLogger("fileserver.info")


class FileServerContentBase(ABC):
    uuid: UUID
    _cached_base_dir: Optional[Path] = None

    @overload
    def __init__(self, uuid: UUID) -> None: ...
    @overload
    def __init__(self, uuid: str) -> None: ...
    def __init__(self, uuid: UUID | str) -> None:
        if type(uuid) is UUID:
            self.uuid = uuid
        else:
            self.uuid = UUID(str(uuid))

    def getPath(self) -> Path:
        path = self.getBaseDir() / str(self.uuid)
        # if not path.exists():
        #     raise FileNotFoundError("directory not found", path)
        return path

    def exists(self) -> bool:
        try:
            return self.getPath().exists()
        except FileNotFoundError:
            return False

    def ensureMyDir(self) -> Path:
        return self.ensuredDir(self.getPath())

    @classmethod
    def getBaseDir(cls) -> Path:
        if cls._cached_base_dir is None:
            path = Path("tmp/FileContent/")
            cls._cached_base_dir = cls.ensuredDir(path)
        return cls._cached_base_dir

    @staticmethod
    def ensuredDir(path: Path) -> Path:
        if not path.exists():
            os.mkdir(path)
        return path

    @classmethod
    @abstractmethod
    def getOne(cls, uuid: UUID | None = None) -> Optional[FileServerContentBase]: ...

    @classmethod
    @abstractmethod
    def newEntry(cls) -> FileServerContentVideo: ...

    def removeFromDisk(self) -> None:
        rmtree(self.getPath())


class FileServerContentRawFrame(FileServerContentBase):
    """
    represents raw frame from mp4file.
    contains frame itself and coordinate info file.
    they are temporary and would be deleted/moved to processed dir after.
    """

    def __init__(self, uuid: UUID) -> None:
        self.uuid = uuid

    @classmethod
    def getBaseDir(cls) -> Path:
        if cls._cached_base_dir is None:
            path = super().getBaseDir() / "raw"
            cls._cached_base_dir = cls.ensuredDir(path)
        return cls._cached_base_dir

    @classmethod
    @overload
    def newEntry(
        cls, frameUnifiedInfo: FrameUnifiedInfo
    ) -> FileServerContentRawFrame: ...

    @classmethod
    @overload
    def newEntry(
        cls, frameUnifiedInfo: list[FrameUnifiedInfo]
    ) -> list[FileServerContentRawFrame]: ...

    @classmethod
    def newEntry(cls, frameUnifiedInfo: FrameUnifiedInfo | list[FrameUnifiedInfo]):
        def single(
            singleFrameUnifiedInfo: FrameUnifiedInfo,
        ) -> FileServerContentRawFrame:
            uuid = uuid4()
            target = FileServerContentRawFrame(uuid)
            target.ensureMyDir()
            target.writeImage(singleFrameUnifiedInfo.image)
            info = (
                *singleFrameUnifiedInfo.coordinateInfo,
                singleFrameUnifiedInfo.runId,
            )
            target.writeInfo(info)
            return target

        if type(frameUnifiedInfo) is FrameUnifiedInfo:
            return single(frameUnifiedInfo)
        elif type(frameUnifiedInfo) is list:
            result: list[FileServerContentRawFrame] = []
            for obj in frameUnifiedInfo:
                result.append(single(obj))
            return result
        raise TypeError()

    @classmethod
    def extractFromOneVideo(
        cls, video: Optional[FileServerContentVideo] = None
    ) -> list[FileServerContentRawFrame]:
        if video is None:
            video = FileServerContentVideo.getOne()
            if video is None:
                logger.warning("tried to access a video despite none existed")
                return []
        result: list[FileServerContentRawFrame] = []
        mp4File = Mp4File(video.getVideoPath())
        try:
            runId = video.loadRunId()
        except FileNotFoundError:
            runId = 1
        logger.info("extractFromOneVideo uuid:runid: %s:%s", video.uuid, runId)
        unifiedInfos = mp4File.getUnifiedInfos(5, runId)
        for unifiedInfo in unifiedInfos:
            newInstance = cls.newEntry(unifiedInfo)
            result.append(newInstance)
        logger.info(
            "exctract finished for %s/%s", video.uuid, video.getVideoPath().name
        )
        video.removeFromDisk()
        return result

    @classmethod
    def getFromUuid(cls, uuid: UUID) -> FileServerContentRawFrame:
        if not (cls.getBaseDir() / str(uuid)).exists():
            raise FileNotFoundError("hoge")
        return cls(uuid)

    def loadImage(self) -> MatLike:
        path = self.getPath() / "image.jpg"
        image = cv2.imread(str(path))
        if image is None:
            raise FileNotFoundError()
        return image

    def loadInfo(
        self,
    ) -> tuple[
        int, datetime, tuple[singlecoordinateType, singlecoordinateType] | None, int
    ]:
        path = self.getPath() / "info.json"
        with open(path, mode="r") as file:
            content = loadJson(file)
        index: int = content[0]
        dt = datetime.fromisoformat(content[1])
        coordinate: tuple[singlecoordinateType, singlecoordinateType] | None
        if content[2] is None:
            coordinate = None
        else:
            coordinate = (
                tuple(content[2][0]),
                tuple(content[2][1]),
            )
        runId = content[3]
        return (index, dt, coordinate, runId)

    def writeImage(self, image: MatLike) -> None:
        cv2.imwrite(str(self.getPath() / "image.jpg"), image)

    def writeInfo(
        self,
        coordinateInfo: tuple[
            int, datetime, tuple[singlecoordinateType, singlecoordinateType] | None, int
        ],
    ) -> None:
        with open(self.getPath() / "info.json", mode="w") as file:
            dumpJson(coordinateInfo, file, default=jsonSerializer)

    def asUnifiedInfo(self) -> FrameUnifiedInfo:
        info = self.loadInfo()
        return FrameUnifiedInfo(self.loadImage(), info[:3], info[3])

    @classmethod
    def pop(cls, uuid: Optional[UUID] = None) -> Optional[FrameUnifiedInfo]:
        target = cls.getOne(uuid)
        if target is None:
            return None
        result = target.asUnifiedInfo()
        target.removeFromDisk()
        return result

    @classmethod
    def getOne(cls, uuid: Optional[UUID] = None) -> FileServerContentRawFrame | None:
        target: FileServerContentRawFrame | None = None
        if uuid is None:
            while target is None:
                try:
                    path = cls.getBaseDir().iterdir().__next__()
                except StopIteration:
                    return None
                if path.is_file():
                    continue
                try:
                    uuid = UUID(path.name)
                    break
                except ValueError:
                    continue
        if uuid is None:  # never
            return None
        target = cls(uuid)
        return target


class FileServerContentBicycle(FileServerContentBase):
    """
    represents processed bicycle frame.
    would be accessed from schemas.BicycleDetect as UUID of this dir is stored in sql table.
    """

    def getRawPath(self) -> Path:
        return self.getPath() / "raw.jpg"

    def getBicycleClipPath(self) -> Path:
        return self.getPath() / "bicycle.jpg"

    def loadRaw(self) -> MatLike:
        image = cv2.imread(str(self.getRawPath()))
        if image is None:
            raise FileNotFoundError()
        return image

    def loadBicycleClip(self) -> MatLike:
        image = cv2.imread(str(self.getBicycleClipPath()))
        if image is None:
            raise FileNotFoundError()
        return image

    def writeRaw(self, image: MatLike) -> None:
        cv2.imwrite(str(self.getRawPath()), image)

    def writeBicycleClip(self, image: MatLike) -> None:
        cv2.imwrite(str(self.getBicycleClipPath()), image)

    @classmethod
    def newEntry(
        cls, fullFrame: MatLike, bicycleFrame: MatLike
    ) -> FileServerContentBicycle:
        uuid = uuid4()
        result = cls(uuid)
        result.ensureMyDir()
        result.writeRaw(fullFrame)
        result.writeBicycleClip(bicycleFrame)
        return result

    @classmethod
    def runOne(
        cls, FSCRawFrame: Optional[FileServerContentRawFrame] = None
    ) -> "list[tuple[BicycleDetect, FileServerContentBicycle]]":
        """
        proceess a frame from rawframe
        """
        from schemas import BicycleDetect

        if FSCRawFrame is None:
            FSCRawFrame = FileServerContentRawFrame.getOne()
            if FSCRawFrame is None:
                return []
        try:
            frameUnifiedInfo = FSCRawFrame.asUnifiedInfo()
        except FileNotFoundError:
            return []
        if frameUnifiedInfo.isCoordinateInArea():
            FSCRawFrame.removeFromDisk()
            return []

        result: list[tuple[BicycleDetect, FileServerContentBicycle]] = []
        bicycles = extractBicycles(frameUnifiedInfo.image)

        logger.info(
            "FSCbicycle.runOne frameUnified.index:frameUnified.runid: %s:%s",
            frameUnifiedInfo.coordinateInfo[0],
            frameUnifiedInfo.runId,
        )
        for bicycle in bicycles:
            newEntry = cls.newEntry(frameUnifiedInfo.image, bicycle[0])
            hasBasket, hasBattery, hasChildseat = BicyclePartsCheck(bicycle[0])
            newEntry.uuid  # image_path
            runId = frameUnifiedInfo.runId  # runtimeId
            coordinateInfo = frameUnifiedInfo.coordinateInfo[2]
            detectTime = frameUnifiedInfo.coordinateInfo[1]  # detection_time
            if coordinateInfo is None:
                continue
            coordinateX = coordinateInfo[1][0]
            coordinateY = coordinateInfo[0][0]
            logger.info(coordinateInfo)
            detectCase = BicycleDetect(
                instance_id=0,
                bicycle_id=None,
                runtime_id=runId,
                detection_time=detectTime,
                coordinate_x=coordinateX,
                coordinate_y=coordinateY,
                image_path=str(newEntry.uuid),
                has_basket=hasBasket,
                has_bateri=hasBattery,
                has_childseat=hasChildseat,
                color=bicycle[1],
            )
            detectCase.create()
            bicycle = classifyBicycleDetect(detectCase)
            detectCase.bicycle_id = bicycle.bicycle_id
            result.append((detectCase, newEntry))
            bicycle.updateAbandoned()
        FSCRawFrame.removeFromDisk()
        return result

    @classmethod
    def runSome(
        cls, times: int
    ) -> "list[tuple[BicycleDetect, FileServerContentBicycle]]":
        results: list[tuple[BicycleDetect, FileServerContentBicycle]] = []
        for i in range(times):
            results += cls.runOne()
        return results

        return result

    @classmethod
    def getBaseDir(cls) -> Path:
        return cls.ensuredDir(super().getBaseDir() / "processed")

    @classmethod
    def getOne(cls, uuid: UUID | None = None) -> FileServerContentBicycle | None:
        if uuid is None:
            try:
                path = cls.getBaseDir().iterdir().__next__()
            except StopIteration:
                return None
            uuid = UUID(path.name)
        target = cls(uuid)
        return target


class FileServerContentVideo(FileServerContentBase):
    @classmethod
    def getBaseDir(cls) -> Path:
        if cls._cached_base_dir is None:
            path = super().getBaseDir() / "video"
            cls._cached_base_dir = cls.ensuredDir(path)
        return cls._cached_base_dir

    @classmethod
    def newEntry(
        cls, video: BinaryIO, filename: str, runId: int
    ) -> FileServerContentVideo:
        uuid = uuid4()
        newInstance = cls(uuid)
        newInstance.ensureMyDir()
        try:
            videoPath = newInstance.getPath() / filename
            with open(videoPath, mode="wb") as targetFile:
                copyfileobj(video, targetFile)
            newInstance.writeInfo(runId)
        except Exception as e:
            newInstance.removeFromDisk()
            logger.error("unknown error: ")
            raise e
        return newInstance

    def getVideoPath(self) -> Path:
        for file in self.getPath().iterdir():
            if file.suffix == ".MP4":
                return file
        raise FileNotFoundError("video file not found")

    def getInfoPath(self) -> Path:
        return self.getPath() / "info.json"

    def writeInfo(self, runId: int) -> None:
        with open(self.getInfoPath(), mode="w") as file:
            dumpJson({"runId": runId}, file)

    def loadInfo(self) -> dict[str, int]:
        with open(self.getInfoPath(), mode="r") as file:
            info = loadJson(file)
        return info

    def loadRunId(self) -> int:
        return self.loadInfo()["runId"]

    @classmethod
    def getOne(cls, uuid: UUID | None = None) -> Optional[FileServerContentVideo]:
        if uuid is None:
            try:
                path = cls.getBaseDir().iterdir().__next__()
            except StopIteration:
                return None
            uuid = UUID(path.name)
        target = cls(uuid)
        return target


class InvalidFileName(Exception): ...


def jsonSerializer(obj):
    if type(obj) is datetime:
        return obj.isoformat()


if __name__ == "__main__":
    from schemas import Run
    from mp4extract import Mp4File

    # upload video (which is from test file)
    filename = "A___-251116-114326-001047F.MP4"
    path = Path("tmp/testVideos") / filename
    mp4file = Mp4File(path)
    startdate = mp4file.getStartDate()
    enddate = mp4file.getEndDate()
    run = Run(
        runtime_id=0,
        vehicle_id=1,
        user_id=1,
        Run_start=startdate,
        Run_fin=enddate,
    )
    run.create()
    FileServerContentVideo.newEntry(open(path, mode="rb"), filename, run.runtime_id)

    input("next")  # breakpoint

    # extract rawframes from video
    FileServerContentRawFrame.extractFromOneVideo(FileServerContentVideo.getOne())

    input("next")  # breakpoint

    # extract bicycle frames from rawFrames
    # FileServerContentBicycle.runOne(FileServerContentRawFrame(UUID("f9599cdb-0c62-499a-87ab-089f939a3842")))
    while True:
        run = FileServerContentBicycle.runOne()
        if not run:
            break

if TYPE_CHECKING:
    FileServerContentBicycle(uuid4())
    FileServerContentRawFrame(uuid4())
    FileServerContentVideo(uuid4())
