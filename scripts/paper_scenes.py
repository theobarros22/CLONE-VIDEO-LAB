"""Folded-paper inserts for the existing video compositor."""

import math
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from paper_motion import fold_progress
from paper_world import HEIGHT, WIDTH, paper_panel, shadow


def stock(width, height, color, seed=40):
    texture = np.random.default_rng(seed).normal(0, 1.7, (height, width, 1))
    return np.uint8(np.clip(np.array(color) + texture, 0, 255))


def record_cover(art, band, song):
    cover = stock(840, 840, (42, 54, 44))
    cv2.rectangle(cover, (26, 26), (813, 813), (144, 172, 151), 2, cv2.LINE_AA)
    cv2.rectangle(cover, (35, 35), (804, 804), (85, 113, 93), 1, cv2.LINE_AA)
    art_window = cv2.resize(art[int(art.shape[0] * .33):int(art.shape[0] * .83)],
                            (660, 485), interpolation=cv2.INTER_AREA)
    cover[191:676, 90:750] = art_window
    cv2.rectangle(cover, (86, 187), (754, 680), (117, 145, 124), 2, cv2.LINE_AA)
    image = Image.fromarray(cv2.cvtColor(cover, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(image)
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for value, top, size in [(band, 68, 84), (song, 716, 40)]:
        value = value or ""
        if not value:
            continue
        try:
            path = str(fonts / ("georgiab.ttf" if size > 50 else "georgia.ttf"))
            font = ImageFont.truetype(path, size)
            while draw.textlength(value, font=font) > 680:
                size -= 2
                font = ImageFont.truetype(path, size)
        except OSError:
            font = ImageFont.load_default(size=min(size, 40))
        draw.text((420, top), value, font=font, fill=(241, 230, 198), anchor="mt")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


# Calibrated against the approved illustration. Each contour gets its own foot hinge.
BEATLES_CUTS = (
    [(329,648),(351,617),(350,570),(366,543),(403,537),(430,555),(438,585),(431,621),(440,638),(459,648),(465,665),(453,686),(483,695),(492,761),(465,798),(463,867),(335,881),(336,758),(320,697)],
    [(56,777),(3,747),(9,727),(52,749),(105,778),(125,754),(111,738),(101,708),(108,677),(125,656),(172,649),(193,666),(203,702),(195,743),(181,762),(207,777),(234,803),(233,832),(209,857),(197,902),(193,964),(197,1037),(209,1053),(201,1069),(161,1068),(151,1046),(143,1068),(108,1068),(107,1050),(122,1032),(124,926),(112,858),(72,846),(58,819)],
    [(242,728),(260,694),(298,683),(331,689),(353,707),(365,740),(359,772),(345,796),(328,811),(357,834),(371,870),(413,866),(449,855),(469,867),(465,886),(419,909),(359,926),(356,951),(338,969),(340,1048),(359,1067),(360,1083),(312,1086),(303,1068),(300,1027),(293,1061),(287,1085),(254,1085),(249,1070),(265,1052),(266,974),(218,953),(211,928),(217,853),(248,812),(273,801),(246,775)],
    [(527,718),(532,687),(555,663),(594,660),(622,677),(640,706),(639,735),(628,761),(655,780),(696,810),(732,798),(758,798),(767,817),(748,839),(720,845),(703,866),(646,877),(629,919),(640,956),(652,1018),(651,1028),(681,1047),(669,1063),(615,1063),(603,1045),(589,976),(581,1032),(585,1050),(567,1076),(535,1073),(527,1058),(546,1036),(544,947),(520,914),(494,878),(498,827),(520,787),(550,771),(534,750)],
)


def group_layers(art, calibrated):
    if not calibrated:
        return [(art, 0, -.35, 1.42, 0)]
    original = cv2.resize(art, (768, 1376), interpolation=cv2.INTER_AREA)
    layers = []
    for idx, points in enumerate(BEATLES_CUTS):
        mask = np.zeros(original.shape[:2], np.uint8)
        cv2.fillPoly(mask, [np.asarray(points, dtype=np.int32)], 255, cv2.LINE_AA)
        # The warm backdrop is markedly lighter than the cardstock silhouettes.
        # Close inner holes so pale faces and the printed drum survive the cut.
        gray = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
        matte = np.uint8((gray < 182) & (mask > 100)) * 255
        matte = cv2.morphologyEx(matte, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        contours, _ = cv2.findContours(matte, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(matte, [c for c in contours if cv2.contourArea(c) >= 20], -1, 255, -1)
        matte = cv2.GaussianBlur(cv2.bitwise_and(mask, matte), (3, 3), .62)
        x, y, w, h = cv2.boundingRect(matte)
        layer = np.dstack((original[y:y+h, x:x+w], matte[y:y+h, x:x+w]))
        layers.append((layer, [0, -.57, -.16, .55][idx], [-.40, .15, .36, .11][idx],
                       [.78, .92, .95, .92][idx], [0, 3, 6, 4][idx]))
    return layers


def cover_scene(art, table, band, song, beat, count, calibrated, destination, insert=None, cover_texture=None):
    cover = record_cover(art, band, song) if cover_texture is None else cv2.resize(cover_texture, (840, 840))
    board = stock(720, 720, (190, 210, 222))
    backing = stock(720, 720, (113, 140, 123))
    layers = group_layers(art, calibrated)
    arrival_start = min(beat, count * .72)
    arrival_end = count - 3
    if cover_texture is not None and insert is not None:
        board = stock(720, 720, (157, 183, 209))
        backing = stock(720, 720, (61, 49, 41))
        height, width = insert.shape[:2]
        artwork = insert[round(height*.28):round(height*.58), round(width*.17):round(width*.83)]
        layers = [(artwork, 0, -.35, .86, 0)]

    def frame(n):
        # Hold the actual entrance frame briefly for a clean match into performance.
        if n >= arrival_end:
            return destination
        result = table.copy()
        opening_start = max(3, beat * .12)
        unfolding = fold_progress(n, opening_start, opening_start + max(4, beat * .73))
        angle = math.pi * unfolding
        push = fold_progress(n, beat, max(beat + 1, count - 4))
        scale = (685 - 193 * unfolding) * (1 + .60 * push)
        center = .50 * (1 - unfolding)

        def project(x, depth, z=0):
            return (WIDTH / 2 + scale * (x - center + .12 * depth),
                    HEIGHT * (.58 + .10 * push) + scale * (.71 * depth - .90 * z + .12 * x))

        right = [project(0, -.56), project(.98, -.56), project(.98, .56), project(0, .56)]
        left = [project(-.98, -.56), project(0, -.56), project(0, .56), project(-.98, .56)]
        shadow(result, right, 37)
        paper_panel(result, board, right)
        if unfolding > .50:
            shadow(result, left, 34)
            paper_panel(result, board, left, .95)
        extent, height = .98 * math.cos(angle), .98 * math.sin(angle)
        flap = [project(0,-.56), project(extent,-.56,height), project(extent,.56,height), project(0,.56)]
        if unfolding < .995 and abs(extent) > .035:
            paper_panel(result, cover if extent > 0 else backing, flap, .90 + .1 * abs(math.cos(angle)))
        for layer, x, d, h, delay in layers:
            start = beat * .57 + delay
            pose = fold_progress(n, start, max(start + 2, beat))
            if pose < .02:
                continue
            width = h * layer.shape[1] / layer.shape[0]
            y = h * math.cos(pose * math.pi / 2)
            z = h * math.sin(pose * math.pi / 2)
            foot = [project(x-width/2, d), project(x+width/2, d)]
            support = [project(x-width/2, d-.07), project(x+width/2, d-.07), foot[1], foot[0]]
            paper_panel(result, backing, support)
            quad = [project(x-width/2, d-y, z), project(x+width/2, d-y, z), foot[1], foot[0]]
            paper_panel(result, layer, quad)
        if n > arrival_start:
            progress = (n - arrival_start) / (arrival_end - arrival_start)
            result = cover_entrance(result, destination, progress, insert=insert)
        return result

    return frame


def cover_entrance(book, destination, progress, *, insert=None):
    """Approach the page, enter the scene and settle on the first stage frame."""
    if progress <= 0:
        return book
    if progress >= 1:
        return destination
    full = np.float32([(0, 0), (WIDTH - 1, 0), (WIDTH - 1, HEIGHT - 1), (0, HEIGHT - 1)])
    page_end = .56 if insert is not None else 1
    if progress < page_end:
        out = book.copy()
        flat = np.float32([(294, 1220), (810, 1190), (926, 1512), (186, 1540)])
        phase = progress / page_end
        p = fold_progress(phase, 0, 1)
        quad = flat * (1 - p) + full * p
        reveal = fold_progress(phase, 0, .38)
        quad[0] = quad[3] + (quad[0] - quad[3]) * reveal
        quad[1] = quad[2] + (quad[1] - quad[2]) * reveal
        if reveal > .015:
            shadow(out, quad, 23)
            paper_panel(out, destination if insert is None else insert, quad)
        return out

    # Keep moving into a full-screen insert. Swap artwork at the softest point
    # of the focus pull so unrelated characters never stay sharp at once.
    blend = fold_progress(progress, .70, .80)
    focus = fold_progress(progress, .62, .73) * (1 - fold_progress(progress, .77, .94))
    if blend >= 1 and focus <= .02:
        return destination
    if blend < 1:
        zoom = 1 + .14 * fold_progress(progress, page_end, .81)
        matrix = cv2.getRotationMatrix2D((WIDTH * .50, HEIGHT * .60), 0, zoom)
        approach = cv2.warpAffine(insert, matrix, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REPLICATE)
        out = cv2.addWeighted(approach, 1 - blend, destination, blend, 0)
    else:
        out = destination
    if focus > .02:
        soft = cv2.resize(out, (WIDTH // 2, HEIGHT // 2), interpolation=cv2.INTER_AREA)
        soft = cv2.GaussianBlur(soft, (0, 0), 13 * focus)
        out = cv2.resize(soft, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)
    return out


def turn_scene(before, after, beat, count):
    # Folded strips hide the match cut at full closure on the selected beat.
    curtain = stock(54, 960, (66, 83, 105))
    strips = 12

    def frame(n):
        output = (before if n < beat else after).copy()
        level = fold_progress(n, 0, beat) if n < beat else 1 - fold_progress(n, beat, count - 1)
        if level <= 0:
            return output
        width = WIDTH * level
        for i in range(strips):
            right = round(WIDTH - (i * width / strips))
            left = round(WIDTH - ((i + 1) * width / strips))
            top = 4 if i % 2 else 0
            if right > left:
                paper_panel(output, curtain, [(left, top), (right, 0), (right, HEIGHT-1),
                                               (left, HEIGHT-1-top)], .83 if i % 2 else 1.17)
        return output

    return frame
