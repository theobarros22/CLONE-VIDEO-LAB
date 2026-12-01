"""Animate the approved record-sleeve, Abbey Road, and concert keyframes."""

import argparse
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ART = HERE / "beatles-abbey-art"
sys.path.insert(0, str(ROOT / "scripts"))
from auto_performance import analyze_samples, decode_audio, phonetic_cues, separate_vocals
from paper_motion import fold_progress as hinge

WIDTH, HEIGHT, FPS, TOTAL = 1080, 1920, 12, 216
OUTPUT_FPS = 24
SIZE = (WIDTH, HEIGHT)
SR = 16000
REST = np.float32([(68,607),(466,574),(537,746),(77,767)])


def load(name):
    source = cv2.imread(str(ART / name), cv2.IMREAD_COLOR)
    if source is None or source.shape[:2] != (HEIGHT, WIDTH):
        raise ValueError(f"Quadro 1080 × 1920 ausente: {name}")
    return source


def ease(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def step(frame, start, end):
    return ease((frame - start) / (end - start))


def path(points):
    return np.float32(points) * 2


def mask(shape, points):
    alpha = np.zeros(shape[:2], np.uint8)
    cv2.fillPoly(alpha, [np.rint(points).astype(np.int32)], 255, cv2.LINE_AA)
    return alpha


def compose(canvas, source, alpha, x, y):
    h, w = source.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x+w, canvas.shape[1]), min(y+h, canvas.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    src = np.s_[y0-y:y1-y, x0-x:x1-x]
    area = canvas[y0:y1, x0:x1]
    a = alpha[src].astype(np.float32)[..., None] / 255
    area[:] = np.rint(source[src] * a + area * (1-a))


def quad_texture(image, points, size):
    w, h = size
    transform = cv2.getPerspectiveTransform(points, np.float32([(0,0),(w-1,0),(w-1,h-1),(0,h-1)]))
    return cv2.warpPerspective(image, transform, size, flags=cv2.INTER_CUBIC)


def panel(out, texture, quad, light=1):
    x, y, w, h = cv2.boundingRect(quad)
    x0, y0, x1, y1 = max(x,0), max(y,0), min(x+w,WIDTH), min(y+h,HEIGHT)
    if x1 <= x0 or y1 <= y0:
        return
    sh, sw = texture.shape[:2]
    local = quad - np.float32([x0,y0])
    matrix = cv2.getPerspectiveTransform(np.float32([(0,0),(sw-1,0),(sw-1,sh-1),(0,sh-1)]), local)
    if texture.shape[2] == 4:
        a = texture[...,3:4].astype(np.float32)/255
        warped = cv2.warpPerspective(np.concatenate([texture[...,:3]*a,a],axis=2),matrix,(x1-x0,y1-y0))
        dst = out[y0:y1,x0:x1]
        dst[:] = np.rint(np.clip(warped[...,:3]*light + dst*(1-warped[...,3:4]),0,255))
        return
    layer = cv2.warpPerspective(texture, matrix, (x1-x0,y1-y0), borderMode=cv2.BORDER_REPLICATE)
    if light != 1:
        layer = cv2.convertScaleAbs(layer, alpha=light)
    alpha = mask(layer.shape, local)
    compose(out, layer, alpha, x0, y0)


def matte(image, points, pad=18):
    points = path(points)
    x, y, w, h = cv2.boundingRect(points)
    x0, y0 = max(0,x-pad), max(0,y-pad)
    x1, y1 = min(WIDTH,x+w+pad), min(HEIGHT,y+h+pad)
    cut = image[y0:y1,x0:x1].copy()
    alpha = mask(cut.shape, points - [x0,y0])
    return cut, alpha, x0, y0


def remove_parts(image, parts):
    clean = image.copy()
    for cut, alpha, x, y in parts:
        h, w = alpha.shape
        interior = cv2.dilate(np.uint8(alpha > 64) * 255, np.ones((3,3), np.uint8))
        clean[y:y+h,x:x+w] = cv2.inpaint(clean[y:y+h,x:x+w], interior, 6, cv2.INPAINT_TELEA)
    return clean


def rotate_part(out, part, pivot, angle, dx=0, dy=0):
    cut, alpha, x, y = part
    h, w = alpha.shape
    matrix = cv2.getRotationMatrix2D((pivot[0]*2-x,pivot[1]*2-y), angle, 1)
    src = cv2.warpAffine(cut, matrix, (w,h), borderMode=cv2.BORDER_REPLICATE)
    a = cv2.warpAffine(alpha, matrix, (w,h))
    compose(out, src, a, x+round(dx), y+round(dy))


def set_plate(image):
    upper = cv2.resize(image[:352], (WIDTH,1290), interpolation=cv2.INTER_CUBIC)
    wood = cv2.resize(image[1558:], (WIDTH,HEIGHT-1290), interpolation=cv2.INTER_CUBIC)
    for line in range(18):
        ratio = (line+1)/18
        wood[line] = cv2.addWeighted(wood[line], ratio, upper[-1], 1-ratio, 0)
    return np.concatenate([upper,wood])


def contact_shadow(image, x, y, scale, strength):
    shadow = np.zeros((HEIGHT//4,WIDTH//4), np.uint8)
    cv2.ellipse(shadow, (round(x/4),round(y/4)), (round(scale/4),11), -6, 0, 360,
                round(strength), -1, cv2.LINE_AA)
    shadow = 255 - cv2.resize(cv2.GaussianBlur(shadow,(0,0),6),SIZE)
    cv2.multiply(image, cv2.merge([shadow]*3), dst=image, scale=1/255)


POPUP_CUTS = (
    ([(242,388),(247,360),(260,349),(286,346),(304,353),(312,373),(310,397),
      (302,409),(315,416),(325,421),(332,392),(337,390),(337,405),(329,430),
      (358,411),(391,416),(399,423),(385,433),(349,434),(350,467),(362,501),
      (365,557),(351,592),(316,597),(302,576),(239,565),(222,510),(223,457),
      (210,435),(185,428),(179,418),(190,403),(218,402),(238,411)],(269,643,124,144,39)),
    ([(70,452),(86,433),(104,427),(126,433),(143,450),(145,478),(137,501),(128,513),
      (142,526),(155,550),(162,580),(154,608),(147,622),(139,636),(141,709),
      (150,727),(144,739),(118,737),(111,729),(101,743),(73,743),(69,733),
      (74,714),(78,643),(75,609),(61,574),(43,546),(28,528),(0,516),(0,495),
      (14,488),(31,501),(57,518),(74,519),(84,510),(72,495),(68,475)],(156,731,103,177,42)),
    ([(166,485),(179,463),(198,452),(228,453),(246,468),(251,489),(247,519),
      (240,536),(229,544),(243,560),(253,584),(286,585),(314,573),(329,578),
      (330,594),(315,608),(279,618),(257,627),(250,650),(246,676),(247,715),
      (253,741),(247,754),(218,754),(211,742),(203,757),(177,757),(174,745),
      (182,725),(180,692),(181,662),(155,643),(146,624),(150,593),(170,561),
      (185,546),(173,531),(165,513)],(270,746,109,184,45)),
    ([(373,463),(386,443),(407,437),(433,441),(451,458),(455,485),(449,507),
      (438,520),(457,533),(473,540),(497,539),(522,533),(535,542),(532,555),
      (509,574),(477,587),(455,605),(441,625),(448,670),(455,703),(468,722),
      (482,733),(473,745),(444,743),(433,733),(411,744),(379,743),(377,732),
      (386,717),(391,666),(384,620),(361,596),(354,564),(365,538),(389,520),
      (376,502),(372,484)],(410,725,112,175,43)),
)


class Gatefold:
    def __init__(self, sleeve, book, stage):
        self.sleeve = quad_texture(sleeve, path([(23,251),(435,185),(520,635),(94,714)]), (840,840))
        self.plate = set_plate(sleeve)
        self.book = book
        self.base = matte(book, [(68,585),(273,503),(476,595),(538,746),(77,767)], 0)
        self.left_points = path([(9,331),(266,269),(273,503),(75,595)])
        self.right_points = path([(266,269),(532,343),(475,592),(273,503)])
        self.left = quad_texture(book, self.left_points, (490,570))
        self.right = quad_texture(book, self.right_points, (490,570))
        self.stock = book[1092:1151,343:711].copy()
        grain = np.random.default_rng(61).normal(0, 2.0, (510,510,1))
        self.backing = np.uint8(np.clip(np.array([36,52,41])+grain,0,255))
        self.figures = []
        for points, pose in POPUP_CUTS:
            cut, alpha, _, _ = matte(stage,points,0)
            self.figures.append((np.dstack([cut,alpha]),pose))

    def fall(self, n):
        out = self.plate.copy()
        falling = np.float32([(23,251),(435,185),(520,635),(94,714)])
        if n <= 8:
            q = (falling + [0,-390*(1-(n/8)**2)]).astype(np.float32)
        else:
            u = step(n,8,12)
            q = falling * (1-u) + REST * u
            if 12 < n < 17:
                bounce = 8 * math.exp(-(n-12)*.32) * math.sin((n-12)*math.pi/5)
                q[:,1] -= bounce
        contact_shadow(out,558,1485,390,54+85*step(n,5,12))
        panel(out,self.sleeve,q*2)
        return out

    def open(self, n):
        out = self.plate.copy()
        contact_shadow(out,579,1495,405,96)
        compose(out,*self.base)
        opening = hinge(n,18,37)
        angle = opening * math.pi * .92
        axis = REST[:2]
        closed_edge = REST[[3,2]]
        moving_edge = axis + (closed_edge-axis)*math.cos(angle) + [0,-226*math.sin(angle)]
        cover = np.float32([axis[0],axis[1],moving_edge[1],moving_edge[0]]) * 2
        signed_area = cv2.contourArea(cover, oriented=True)
        if signed_area < -200 and opening < 1:
            if opening > .73:
                behind = out.copy()
                panel(behind,self.backing,cover,.84)
                gone = hinge(opening,.73,1)
                out = cv2.addWeighted(out,gone,behind,1-gone,0)
            else:
                panel(out,self.backing,cover,.84)
        for texture, original, progress in (
                (self.left,self.left_points,hinge(n,21,39)),
                (self.right,self.right_points,hinge(n,24,41))):
            # The lower edge is the hinge. The top travels along the arc of a stiff card.
            raised = original.copy()
            u = math.sin(progress*math.pi/2)
            raised[0] = original[3] + (original[0]-original[3]) * u + (0,76*(1-u))
            raised[1] = original[2] + (original[1]-original[2]) * u + (0,76*(1-u))
            if u > .03:
                panel(out,texture,raised,.82+.18*u)
        if signed_area > 200:
            if n == 18:
                return self.fall(17)
            panel(out,self.sleeve,cover,1-.38*opening)
        if n >= 40:
            out = self.book.copy()
            floor = path([(72,615),(470,601),(529,743),(81,763)])
            flatten = hinge(n,40,43)
            if flatten > .02:
                front = floor[:2] + (floor[[3,2]] - floor[:2]) * flatten
                panel(out,self.stock,np.float32([floor[0],floor[1],front[1],front[0]]),.98)
            for figure,(x,y,w,h,entry) in self.figures:
                if y > 650 and flatten < .96:
                    continue
                raised = step(n,entry,entry+8)
                height = h*(.08+.92*math.sin(raised*math.pi/2))
                lay = (1-raised)*.18*w
                quad = path([(x-w/2+lay,y-height),(x+w/2+lay,y-height-5),
                             (x+w/2,y-2),(x-w/2,y)])
                contact_shadow(out,x*2,y*2,w*.86,36)
                panel(out,figure,quad)
            return push(out, 1+.045*step(n,40,55), (.50,.64))
        return out


WALKERS = (
    ([(27,517),(39,491),(59,483),(78,489),(94,509),(86,532),(74,549),(80,582),(102,619),
      (107,629),(96,637),(78,630),(69,621),(120,712),(134,709),(143,715),(129,732),(113,734),
      (72,667),(43,720),(51,735),(47,743),(20,745),(6,733),(4,712),(29,658),(39,611),(35,563)],(57,623)),
    ([(178,517),(183,495),(205,484),(223,492),(232,512),(224,533),(215,544),(217,559),
      (237,606),(247,617),(248,630),(235,633),(226,624),(222,654),(261,719),(266,725),(247,739),
      (227,735),(207,693),(189,669),(168,720),(185,727),(178,737),(152,735),(138,725),
      (143,703),(159,663),(173,625),(174,581),(186,544)],(193,641)),
    ([(305,525),(310,505),(327,495),(347,495),(360,506),(363,527),(350,550),(351,568),
      (356,595),(371,626),(379,639),(372,647),(359,645),(343,627),(342,648),(370,713),
      (393,717),(403,731),(391,741),(367,739),(354,728),(324,680),(301,718),(304,734),
      (294,742),(267,740),(265,725),(277,700),(293,674),(297,640),(300,608),(301,569),(313,548)],(320,650)),
    ([(436,521),(448,495),(470,483),(488,490),(503,505),(501,527),(487,542),(481,558),
      (484,610),(477,637),(506,688),(528,719),(539,727),(539,742),(508,748),(493,740),
      (468,703),(454,665),(432,705),(416,730),(428,738),(431,747),(408,751),(387,741),
      (386,728),(402,702),(425,663),(426,626),(428,592),(432,561),(438,544)],(448,641)),
)


LEGS = (
    ([(39,619),(61,628),(56,672),(42,720),(53,738),(17,748),(4,733),(8,710),(27,666)],
     [(54,624),(72,629),(94,672),(122,713),(141,709),(146,722),(116,741),(103,723),(73,674),(51,651)]),
    ([(173,626),(196,639),(187,670),(171,715),(188,728),(178,740),(138,737),(137,717),(149,683)],
     [(192,632),(216,633),(220,650),(263,718),(266,730),(248,743),(226,739),(208,695),(182,666)]),
    ([(293,638),(324,644),(315,677),(298,720),(305,734),(292,746),(267,742),(265,725),(279,690)],
     [(315,639),(343,643),(350,676),(370,714),(394,716),(405,732),(385,745),(364,740),(348,720),(323,680)]),
    ([(420,630),(452,638),(450,665),(432,697),(414,731),(432,741),(427,756),(394,748),(383,738),(395,710)],
     [(441,631),(478,634),(480,654),(505,687),(526,720),(539,725),(539,747),(508,750),(491,739),(471,716),(448,676)]),
)


def push(image, scale, anchor):
    matrix = cv2.getRotationMatrix2D((WIDTH*anchor[0], HEIGHT*anchor[1]), 0, scale)
    return cv2.warpAffine(image, matrix, SIZE, borderMode=cv2.BORDER_REPLICATE)


class Abbey:
    def __init__(self,image):
        self.actors = []
        originals = []
        for (points,pivot),legs in zip(WALKERS,LEGS):
            part = matte(image,points,34)
            cut, alpha, x, y = part
            legs_alpha = [cv2.bitwise_and(alpha,mask(alpha.shape,path(leg)-[x,y])) for leg in legs]
            body_alpha = cv2.subtract(alpha,cv2.max(*legs_alpha))
            self.actors.append(((cut,body_alpha,x,y),[(cut,a,x,y) for a in legs_alpha],pivot))
            originals.append(part)
        self.road = remove_parts(image,originals)

    def frame(self, n):
        drift = step(n,56,74)
        out = self.road.copy()
        for index,(body,legs,pivot) in enumerate(self.actors):
            phase = (n-56)*math.pi/4 + index*.54
            stride = math.sin(phase)*step(n,58,61)
            bob = -abs(stride)*8
            for direction,leg in zip((-1,1),legs):
                rotate_part(out,leg,pivot,direction*stride*7.2,drift*44,bob)
            rotate_part(out,body,pivot,stride*1.65,drift*44,bob)
        mat = np.float32([[1,0,-40*drift],[0,1,0]])
        return cv2.warpAffine(out,mat,SIZE,borderMode=cv2.BORDER_REPLICATE)


def booklet_passage(book, crossing, n):
    """The approved street artwork enters as a printed page in the album."""
    if n >= 60:
        return crossing
    out = book.copy()
    flat = path([(136,624),(380,616),(437,740),(104,754)])
    full = path([(0,0),(540,0),(540,960),(0,960)])
    p = hinge(n,50,60)
    page = flat*(1-p)+full*p
    reveal = hinge(n,50,56)
    if reveal < 1:
        page[0] = page[3]+(page[0]-page[3])*reveal
        page[1] = page[2]+(page[1]-page[2])*reveal
    if reveal > .01:
        shadow_page = page+np.float32([9,14])*(1-p)
        cv2.fillConvexPoly(out,np.rint(shadow_page).astype(np.int32),(39,31,26),cv2.LINE_AA)
        panel(out,crossing,page,.91+.09*p)
    return out


def stripe_passage(before, after, n):
    if n < 69:
        out = before.copy()
        close = hinge(n,64,69)
    else:
        out = after.copy()
        close = 1-hinge(n,69,74)
    if close <= 0:
        return out
    starts = (
        [(0,664),(66,663),(0,845),(-70,846)],
        [(153,663),(261,662),(239,893),(130,893)],
        [(294,662),(366,663),(465,894),(359,894)],
        [(465,663),(540,663),(611,860),(544,860)],
    )
    stripe = before[1640:1744,375:450].copy()
    for i,corners in enumerate(starts):
        p = close ** (1 + i*.20)
        a,b = WIDTH*i/4-3,WIDTH*(i+1)/4+3
        full = np.float32([(a,-24),(b,-24),(b,HEIGHT+10),(a,HEIGHT+10)])
        quad = path(corners)*(1-p)+full*p
        bow = 34*math.sin(p*math.pi)
        quad[:2,1] += [bow,-bow]
        off = np.float32([13,20]) * math.sin(p*math.pi)
        if p < 1:
            cv2.fillConvexPoly(out,np.rint(quad+off).astype(np.int32),(49,39,31),cv2.LINE_AA)
        panel(out,stripe,quad,.86+.10*(i%2)+.04*p)
        if p < .99:
            cv2.line(out,tuple(np.rint(quad[0]).astype(int)),tuple(np.rint(quad[1]).astype(int)),
                     (186,215,235),2,cv2.LINE_AA)
    return out


class Concert:
    JOINTS = (
        ([(106,562),(116,561),(124,562),(131,568),(131,575),(125,580),(116,581),(109,575)],(111,567),0),
        ([(191,607),(201,606),(210,609),(214,616),(210,623),(201,627),(193,622),(189,615)],(192,614),1),
        ([(392,556),(399,554),(408,555),(414,560),(415,568),(408,573),(399,574),(394,570)],(393,565),2),
        ([(309,434),(318,428),(333,391),(336,390),(338,393),(324,429),(325,438),(319,447),(310,445),(307,438)],(311,442),3),
        ([(253,455),(262,451),(269,455),(303,469),(302,472),(268,466),(261,469),(254,466)],(255,461),4),
    )
    MOUTHS = ((108,493,5.4,7),(212,520,6.2,7.5),(412,499,6.0,7.2))

    def __init__(self,image):
        self.parts = [(matte(image,points,62 if idx >= 3 else 28),pivot,idx) for points,pivot,idx in self.JOINTS]
        self.clean = remove_parts(image,[part for part,_,_ in self.parts])
        m = np.zeros((HEIGHT,WIDTH),np.uint8)
        for cx,cy,rx,ry in self.MOUTHS:
            cv2.ellipse(m,(cx*2,cy*2),(math.ceil(rx*2+4),math.ceil(ry*2+4)),0,0,360,255,-1)
        self.clean = cv2.inpaint(self.clean,m,6,cv2.INPAINT_TELEA)

    def frame(self,n,attacks,shapes,camera_time=None):
        out = self.clean.copy()
        bass = pulse(attacks["bumbo"],n)
        snare = pulse(attacks["caixa"],n)
        guitar = pulse(attacks["cordas"],n)
        movement = min(1,(bass+guitar)*.73)
        for part,pivot,idx in self.parts:
            if idx < 3:
                angle = [17,-19,16][idx]*movement*math.cos((n+idx)*math.pi/2)
            else:
                angle = 31*(snare if idx == 3 else -bass) - (3 if idx == 3 else -2)
            rotate_part(out,part,pivot,angle)
        for i,(cx,cy,rx,ry) in enumerate(self.MOUTHS):
            shape = shapes[max(0,n-(i%2))]
            if shape in ("A","X"):
                cv2.line(out,(round((cx-2.3)*2),cy*2),(round((cx+2.3)*2),cy*2),(48,45,101),3,cv2.LINE_AA)
            else:
                width,height = {"B":(.82,.35),"C":(.82,.68),"D":(1,1),"E":(.72,.68),"F":(.51,.57)}.get(shape,(.75,.60))
                cv2.ellipse(out,(cx*2,cy*2),(max(1,round(rx*width*2)),max(1,round(ry*height*2))),0,0,360,(48,43,103),-1,cv2.LINE_AA)
        cue = n if camera_time is None else camera_time
        if 91 <= cue < 140:
            zoom = 1 + .092*hinge(cue,96,110)*(1-hinge(cue,127,139))
            return push(out,zoom,(.55,.32))
        if 141 <= cue < 185:
            zoom = 1+.072*hinge(cue,144,156)*(1-hinge(cue,173,184))
            return push(out,zoom,(.37,.32))
        return out


def pulse(track,n):
    return max((track.get(n-i,0)*(1-i/4) for i in range(4)),default=0)


def audio_plan(music, vocal_path):
    events = analyze_samples(decode_audio(music,TOTAL/FPS),SR,FPS,"beatles")
    attacks = {name:{} for name in ("bumbo","caixa","cordas")}
    for event in events:
        param = event["param"]
        if event["tipo"] == "impacto":
            attacks[param["instrumento"]][event["t0"]] = param["intensidade"]
    shapes = ["X"] * TOTAL
    if vocal_path is not None and vocal_path.is_file():
        marks = phonetic_cues(vocal_path,TOTAL/FPS,FPS,"beatles") or []
        for mark in marks:
            shapes[mark["t0"]:mark["t1"]] = [mark["param"]["visema"]]*(mark["t1"]-mark["t0"])
        return attacks, shapes, "voz separada + visemas estimados Rhubarb"
    # Keep this fallback explicit: it reads the mix, so it cannot identify phonemes.
    signal = decode_audio(music,TOTAL/FPS)
    rms = np.array([np.sqrt(np.mean(chunk**2)) for chunk in np.array_split(signal,TOTAL)])
    for n,value in enumerate(rms):
        if value > np.percentile(rms,31):
            shapes[n] = "D" if value > np.percentile(rms,72) else ["B","C","E"][n%3]
    return attacks,shapes,"energia musical, sem identificação fonética"


def foley(file):
    rate = 48000
    track = np.zeros(TOTAL*rate//FPS,np.float32)
    rng = np.random.default_rng(44)
    for frame,dur,gain,frequency in [(12,.17,.070,85),(24,.28,.023,230),(38,.10,.030,385),
                                     (56,.13,.023,380),(69,.22,.030,326)]:
        size = round(rate*dur)
        t = np.arange(size)/rate
        release = np.exp(-t/(dur*.24))*np.minimum(t/.005,1)
        noise = rng.normal(0,1,size)*.25+np.sin(t*2*np.pi*frequency)*.60
        start = frame*rate//FPS
        track[start:start+size] += noise*release*gain
    with wave.open(str(file),"wb") as out:
        out.setparams((1,2,rate,0,"NONE","not compressed"))
        out.writeframes(np.int16(np.clip(track,-1,1)*32767).tobytes())


def render(output, music, sounds, voice):
    attacks, shapes, method = audio_plan(music, voice)
    master = load("03-beatles-palco.png")
    gatefold = Gatefold(load("01-capa-caindo.png"),load("02-liverpool-londres.png"),master)
    abbey = Abbey(load("04-abbey-road.png"))
    concert = Concert(master)
    foley(sounds)
    command = ["ffmpeg","-v","error","-nostdin","-n","-f","rawvideo","-pix_fmt","bgr24",
        "-s",f"{WIDTH}x{HEIGHT}","-r",str(OUTPUT_FPS),"-i","-","-i",str(music),
        "-i",str(sounds),"-filter_complex","[1:a]volume=0.95[m];[m][2:a]amix=inputs=2:normalize=0:duration=first,afade=t=out:st=17.65:d=0.35[a]",
        "-map","0:v:0","-map","[a]","-t","18","-pix_fmt","yuv420p","-c:v","libx264",
        "-preset","veryfast","-crf","17","-c:a","aac","-ar","48000","-b:a","224k","-movflags","+faststart",str(output)]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as ff:
        try:
            for k in range(TOTAL*OUTPUT_FPS//FPS):
                t = k*FPS/OUTPUT_FPS
                n = int(t)
                if t < 18:
                    frame = gatefold.fall(t)
                elif t < 50:
                    frame = gatefold.open(t)
                elif t < 60:
                    frame = booklet_passage(gatefold.open(t),abbey.frame(max(56,n)),t)
                elif t < 64:
                    frame = abbey.frame(n)
                elif t < 74:
                    frame = stripe_passage(abbey.frame(n), concert.frame(n,attacks,shapes,t),t)
                else:
                    frame = concert.frame(n,attacks,shapes,t)
                ff.stdin.write(frame.tobytes())
        finally:
            ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("Falha no render do clipe")
    print(f"Exportado: {output.name}; 24 fps, performance em dois; mix: {method}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, default=ROOT / "docs/gallery/10_beatles_9x16_marionete_amostra_40s.mp4")
    parser.add_argument("--output", type=Path, required=True)
    voices = parser.add_mutually_exclusive_group()
    voices.add_argument("--voz", type=Path, help="Stem vocal de 18 s já alinhado ao trecho.")
    voices.add_argument("--separar-voz", action="store_true", help="Separar a voz localmente com o rea-video.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Escolha um arquivo de saída novo.")
    with tempfile.TemporaryDirectory(prefix="beatles-abbey-") as directory:
        temp = Path(directory)
        music = temp / "trecho.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-ss", "3.333333333", "-i", str(args.audio),
                        "-map", "0:a:0", "-t", "18", "-c:a", "pcm_s16le", str(music)],
                       check=True, timeout=120)
        voice = args.voz
        if args.separar_voz:
            stem_dir = temp / "voz"
            stem_dir.mkdir()
            voice = separate_vocals(music, 18, stem_dir)
        render(args.output, music, temp / "papel.wav", voice)


if __name__ == "__main__":
    main()
