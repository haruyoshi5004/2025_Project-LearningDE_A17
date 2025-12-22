from pathlib import Path
from typing import List
from uuid import UUID

from ultralytics import YOLO
from ultralytics.engine.results import Results, Boxes
import cv2
from cv2.typing import MatLike
import sys
import numpy as np


def extractBicycles(image: MatLike) -> list[tuple[MatLike, str]]:
    """
    clip part of bicylcle from arg image using yolo.
    outputs clipped image and color.
    if not bicycle don't exist.
    """
    model = YOLO("tmp/yolo11s-seg.pt")

    results = model.predict(source=image, save=False, save_crop=False, verbose=False)[0]

    bicycles: List[tuple[MatLike, "str"]] = []

    if results.boxes is None or len(results.boxes) == 0:
        return bicycles  # empty return

    h: int
    w: int
    h, w = image.shape[:2]

    def gatherHumanBoxes(boxes: Boxes) -> list[Boxes]:
        result: list[Boxes] = []
        for b in boxes:
            try:
                class_id = int(b.cls[0].item())
            except Exception:
                continue
            name = model.names[class_id]
            if name in ("person", "human"):
                result.append(b)
        return result

    def isBoxForBicycle(box: Boxes) -> bool:
        class_id = int(box.cls[0].item())
        return model.names[class_id] == "bicycle"

    def isBicycleBoxNearHumanBoxes(box: Boxes, humanBoxes) -> bool:
        # bicycle ボックス座標
        bx1, by1, bx2, by2 = map(float, box.xyxy[0])
        bw = max(0.0, bx2 - bx1)
        bh = max(0.0, by2 - by1)
        for humanBox in humanBoxes:
            hx1, hy1, hx2, hy2 = map(float, humanBox.xyxy[0])
            # intersection
            ix1 = max(bx1, hx1)
            iy1 = max(by1, hy1)
            ix2 = min(bx2, hx2)
            iy2 = min(by2, hy2)
            inter_w = max(0.0, ix2 - ix1)
            inter_h = max(0.0, iy2 - iy1)
            inter_area = inter_w * inter_h
            area_b = bw * bh
            area_h = max(0.0, hx2 - hx1) * max(0.0, hy2 - hy1)
            union = area_b + area_h - inter_area
            iou = inter_area / union if union > 0 else 0.0
            # IoU が小さくても中心距離で判定
            if iou > 0.05:
                return True
            b_cx = (bx1 + bx2) / 2.0
            b_cy = (by1 + by2) / 2.0
            h_cx = (hx1 + hx2) / 2.0
            h_cy = (hy1 + hy2) / 2.0
            dist = ((b_cx - h_cx) ** 2 + (b_cy - h_cy) ** 2) ** 0.5
            diag = (bw**2 + bh**2) ** 0.5
            if diag > 0 and dist < diag * 0.6:
                return True
        return False

    outlinesize = round(w * (5 / 100))  # 5 % of image width

    humanBoxes = gatherHumanBoxes(results.boxes)
    masks = results.masks
    for box in results.boxes:
        if not isBoxForBicycle(box):
            continue
        if isBicycleBoxNearHumanBoxes(box, humanBoxes):
            continue

        x1, y1, x2, y2 = map(int, box.xyxy[0])
        x1 = max(0, x1 - outlinesize)
        y1 = max(0, y1 - outlinesize)
        x2 = min(w, x2 + outlinesize)
        y2 = min(h, y2 + outlinesize)

        if x2 <= x1 or y2 <= y1:
            continue

        cropped = image[y1:y2, x1:x2].copy()

        # default alpha: full-opaque rectangle
        alpha_crop = np.full((y2 - y1, x2 - x1), 255, dtype=np.uint8)

        # if segmentation masks exist, refine alpha with mask
        if masks is not None and getattr(masks, "data", None) is not None:
            try:
                m = masks.data[i]
                try:
                    m_np = m.cpu().numpy()
                except Exception:
                    m_np = np.asarray(m)
                if m_np.shape[:2] != (h, w):
                    m_np = cv2.resize(m_np, (w, h), interpolation=cv2.INTER_NEAREST)
                m_bin = (m_np > 0.5).astype(np.uint8)
                m_crop = m_bin[y1:y2, x1:x2]
                if m_crop.size > 0:
                    alpha_crop = (m_crop * 255).astype(np.uint8)
            except Exception:
                pass

        segmented = np.dstack((cropped, alpha_crop))
        color = estimateBicycleColor(segmented)
        bicycles.append((cropped, color))

    return bicycles


def estimateBicycleColor(segmented_rgba: MatLike) -> str:
    """
    segmented の各ピクセルの色を取り、その平均値を自転車の色とし、
    原色カテゴリ（白・黒・赤・黄・緑・青・その他）に正規化して返す。

    戻り値: (カテゴリ, 平均BGR)
    """
    if segmented_rgba is None or segmented_rgba.shape[2] < 4:
        return "unknown"

    bgr = segmented_rgba[:, :, :3]
    alpha = segmented_rgba[:, :, 3]
    mask = alpha > 0

    if not np.any(mask):
        return "unknown"

    # HSVでカテゴリ判定（OpenCV: H in [0,179], S,V in [0,255]）
    hsv_full = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h_vals = hsv_full[:, :, 0][mask].astype(np.float32)
    s_vals = hsv_full[:, :, 1][mask].astype(np.float32)
    v_vals = hsv_full[:, :, 2][mask].astype(np.float32)

    mean_h = float(h_vals.mean())
    mean_s = float(s_vals.mean())
    mean_v = float(v_vals.mean())

    # 閾値は経験的に設定（必要に応じて調整）
    # 黒・白 優先
    if mean_v < 30:
        return "black"
    elif mean_s < 30 and mean_v > 200:
        return "white"

    # 色相による分類
    h = mean_h
    # 赤: 0-10 or 170-179
    if (0 <= h < 10) or (170 <= h <= 179):
        return "red"
    # 黄: 10-35（オレンジ含む）
    if 10 <= h < 35:
        return "yellow"
    # 緑: 35-85
    if 35 <= h < 85:
        return "green"
    # 青: 85-130（シアン〜青）
    if 85 <= h < 130:
        return "blue"

    # 上記に当てはまらない場合
    return "unknown"


def estimateBicycleOutlierColor(
    cropped_bgr: MatLike, segmented_rgba: MatLike, top_percent: float = 0.15
) -> str:
    """
    画像内（矩形クロップ）で背景と色が大きく異なる前景（マスク>0）の外れ値色を抽出し、
    その平均を代表色として返す。戻り値は (カテゴリ, 平均BGR)。

    手順:
    - 背景(α==0)の代表HSVを推定（平均）。背景が無ければ前景の中央値を使う。
    - 前景(α>0)各画素のHSVと背景代表HSVとの距離（円周Hue含む）を計算。
    - 距離の上位 top_percent の画素を外れ値集合とし、そのBGR平均を算出。
    - 既存のHSVしきい値で色カテゴリへ正規化。
    """
    if segmented_rgba is None or segmented_rgba.shape[2] < 4:
        return "unknown"

    h, w = segmented_rgba.shape[:2]
    if cropped_bgr is None or cropped_bgr.shape[0] != h or cropped_bgr.shape[1] != w:
        cropped_bgr = segmented_rgba[:, :, :3]

    alpha = segmented_rgba[:, :, 3]
    fg = alpha > 0
    bg = alpha == 0

    if not np.any(fg):
        return "unknown"

    hsv = cv2.cvtColor(cropped_bgr, cv2.COLOR_BGR2HSV)
    H = hsv[:, :, 0].astype(np.float32)
    S = hsv[:, :, 1].astype(np.float32)
    V = hsv[:, :, 2].astype(np.float32)

    # 背景代表色（HSV）
    if np.any(bg):
        bg_h = float(H[bg].mean())
        bg_s = float(S[bg].mean())
        bg_v = float(V[bg].mean())
    else:
        # 背景が無い場合は前景の中央値を基準にする
        bg_h = float(np.median(H[fg]))
        bg_s = float(np.median(S[fg]))
        bg_v = float(np.median(V[fg]))

    # Hueの円環距離
    def hue_dist(h1: np.ndarray, h2: float) -> np.ndarray:
        d = np.abs(h1 - h2)
        return np.minimum(d, 180.0 - d)

    # 正規化（0-1）で重み付き距離
    d_h = hue_dist(H[fg], bg_h) / 90.0  # 最大90で正規化
    d_s = np.abs(S[fg] - bg_s) / 255.0
    d_v = np.abs(V[fg] - bg_v) / 255.0

    # Hue重視
    dist = 2.0 * d_h + 1.0 * d_s + 1.0 * d_v

    # 上位パーセンタイルを外れ値集合に
    top_percent = float(np.clip(top_percent, 0.01, 0.9))
    thresh = np.quantile(dist, 1.0 - top_percent)
    outlier_idx = dist >= thresh

    # 前景画素のBGRから外れ値集合の平均BGRを算出
    fg_bgr = cropped_bgr[fg]
    outlier_pixels = fg_bgr[outlier_idx]
    if outlier_pixels.size == 0:
        # フォールバック: 前景平均
        mean_bgr = fg_bgr.mean(axis=0)
    else:
        mean_bgr = outlier_pixels.mean(axis=0)

    mean_bgr_tuple = (int(mean_bgr[0]), int(mean_bgr[1]), int(mean_bgr[2]))

    # カテゴリ化は既存ロジックと整合（平均色を1px画像としてHSV化）
    single = np.array(
        [[[mean_bgr_tuple[0], mean_bgr_tuple[1], mean_bgr_tuple[2]]]], dtype=np.uint8
    )
    h_, s_, v_ = cv2.cvtColor(single, cv2.COLOR_BGR2HSV)[0, 0]

    if sum([h_, s_, v_]) / 3 > 50:  # FIXME これ範囲の考え方合ってる？
        return "gray"
    if v_ < 50:
        return "black"
    if s_ < 30 and v_ > 200:
        return "white"
    if (0 <= h_ < 10) or (170 <= h_ <= 179):
        return "red"
    if 10 <= h_ < 35:
        return "yellow"
    if 35 <= h_ < 85:
        return "green"
    if 85 <= h_ < 130:
        return "blue"
    return "unknown"


def BicyclePartsCheck(image: MatLike) -> tuple[bool, bool, bool]:
    """
    using yolo, check parts of bicycle to be attached;
    1. basket
    2. battery
    3. childseat
    """

    """
    自転車の部分のみの画像が入力
    カゴ、バッテリー、チャイルドシートの有無(bool)、それぞれで計3つを出力する

    1. 自転車の画像を受け取ったものがすでにある = image
    2. imageをyoloで推論する
    3. yoloが推論した結果を出力する。形はtuple[bool, bool, bool]ではない 結局どういう形ですか
    4. 変換する。出力結果から必要な情報だけ抜き出す
    5. boolを三つ出力する
    """
    model = YOLO("yolo/models/detect--1/weights/best.pt")

    results = model.predict(source=image, save=False, verbose=False)[0]

    basket = battery = childseat = False

    if results.boxes is None or len(results.boxes) == 0:
        return (basket, battery, childseat)

    for box in results.boxes:
        label = model.names[int(box.cls[0].item())]
        if label == "basket":
            basket = True
        elif label == "battery":
            battery = True
        elif label == "childseat":
            childseat = True

        if basket and battery and childseat:
            break

    return (basket, battery, childseat)


def iou(boxA, boxB):
    ax1, ay1, ax2, ay2 = boxA
    bx1, by1, bx2, by2 = boxB
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    areaA = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    areaB = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = areaA + areaB - inter
    return inter / union if union > 0 else 0.0


# 使用例（直接実行時）
if __name__ == "__main__":
    from fileServer import FileServerContentRawFrame

    testImagesDir = FileServerContentRawFrame.getBaseDir()
    out_dir = Path("tmp/images")
    out_dir.mkdir(parents=True, exist_ok=True)
    if not testImagesDir.exists():
        print(f"directory not found: {testImagesDir}")
    else:
        for dir in sorted(testImagesDir.iterdir()):
            target = FileServerContentRawFrame(UUID(dir.name))
            fullImage = target.loadImage()
            if fullImage is None:
                print(f"{target.uuid}: cannot read image")
                continue
            extractedBicycles = extractBicycles(fullImage)
            if len(extractedBicycles) == 0:
                print(f"{target.uuid}: no bicycle was detected")
                continue
            for idx, (image, color) in enumerate(extractedBicycles, start=1):
                out_path = out_dir / f"{dir.stem}_bike_{idx}.jpg"
                cv2.imwrite(str(out_path), image)
                parts = BicyclePartsCheck(image)
                # ファイル名を含めて出力
                print(f"{dir.name} -> {out_path.name}: {parts}, {color}")

    # デバッグモード（引数で単一ファイルを調べたい場合）
    if len(sys.argv) >= 2:
        img_path = Path(sys.argv[1])
        model = YOLO("tmp/yolo11n.pt")
        res = model.predict(
            source=str(img_path), save=False, save_crop=False, verbose=False
        )[0]

        boxes = res.boxes or []
        labels = []
        humans = []
        bicycles = []

        for b in boxes:
            cls = int(b.cls[0].item())
            name = model.names[cls]
            xy = list(map(float, b.xyxy[0]))  # [x1,y1,x2,y2]
            labels.append((name, xy))
            if name in ("person", "human"):
                humans.append(xy)
            if name == "bicycle":
                bicycles.append(xy)

        print(f"{img_path.name}: detected labels:", [l[0] for l in labels])
        print(
            f"{img_path.name}: human count:",
            len(humans),
            "bicycle count:",
            len(bicycles),
        )

        # check proximity for each bicycle to any human
        for i, bx in enumerate(bicycles, start=1):
            near = False
            reason = ""
            for hx in humans:
                if iou(bx, hx) > 0.05:
                    near = True
                    reason = f"IoU={iou(bx,hx):.3f}"
                    break
            if not near and humans:
                bx_cx = (bx[0] + bx[2]) / 2
                bx_cy = (bx[1] + bx[3]) / 2
                bw = max(1.0, bx[2] - bx[0])
                bh = max(1.0, bx[3] - bx[1])
                diag = (bw**2 + bh**2) ** 0.5
                for hx in humans:
                    hx_cx = (hx[0] + hx[2]) / 2
                    hx_cy = (hx[1] + hx[3]) / 2
                    dist = ((bx_cx - hx_cx) ** 2 + (bx_cy - hx_cy) ** 2) ** 0.5
                    if diag > 0 and dist < diag * 0.6:
                        near = True
                        reason = f"center_dist={dist:.1f}, diag={diag:.1f}"
                        break
            print(
                f"{img_path.name} bicycle#{i} near human?:",
                near,
                (f"({reason})") if reason else "",
            )
