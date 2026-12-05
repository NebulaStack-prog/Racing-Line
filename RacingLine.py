from __future__ import annotations

import bisect
import math
import random
import sys
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageTk

W, H = 960, 540
QUALITY = ("PERFORMANCE", "BALANCED", "HIGH")
TARGET_FPS = 60
HORIZON = 205
FOCAL = 540.0
CAM_HEIGHT = 2.9
CAM_BACK = 5.9
ROAD_HALF = 6.8
LAPS = 3
MAX_SPEED = 89.0
STEP = 4.0
RED = (246, 40, 58)
WHITE = (231, 236, 244)
MUTED = (140, 155, 172)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def mix(a, b, t):
    return a + (b - a) * t


def blend(a, b, t):
    t = clamp(t, 0, 1)
    return (int(a[0]+(b[0]-a[0])*t), int(a[1]+(b[1]-a[1])*t), int(a[2]+(b[2]-a[2])*t))


def fmt(seconds):
    if seconds is None:
        return '--:--.---'
    ms = int(max(0, seconds) * 1000)
    return f'{ms//60000:02d}:{ms//1000%60:02d}.{ms%1000:03d}'


class Track:

    def __init__(self):
        pts = [(0, 0), (0, 530), (300, 930), (840, 990), (1160, 660),
               (1050, 260), (1260, -180), (920, -630), (390, -620), (-155, -340)]
        raw = []
        for i in range(len(pts)):
            a, b, c, d = [pts[(i+j) % len(pts)] for j in (-1, 0, 1, 2)]
            for k in range(160):
                t = k / 160
                raw.append(tuple(.5 * (2*b[j] + (-a[j]+c[j])*t +
                    (2*a[j]-5*b[j]+4*c[j]-d[j])*t*t +
                    (-a[j]+3*b[j]-3*c[j]+d[j])*t*t*t) for j in range(2)))
        raw.append(raw[0])
        distances = [0.0]
        for a,b in zip(raw,raw[1:]):
            distances.append(distances[-1]+math.dist(a,b))
        self.length = distances[-1]
        self.count = math.ceil(self.length / STEP)
        self.step = self.length/self.count
        self.points = []
        for i in range(self.count):
            s=i*self.step
            j=bisect.bisect_right(distances,s)-1
            t=(s-distances[j])/(distances[j+1]-distances[j])
            self.points.append(tuple(mix(raw[j][k],raw[j+1][k],t) for k in range(2)))
        self.directions=[]
        for i in range(self.count):
            a,b=self.points[i-1],self.points[(i+1)%self.count]
            self.directions.append(math.atan2(b[0]-a[0],b[1]-a[1]))
        self.curves=[]
        for i in range(self.count):
            delta=self.directions[(i+2)%self.count]-self.directions[i-2]
            self.curves.append(math.atan2(math.sin(delta),math.cos(delta))/(4*self.step))

    def sample(self,s):
        u=(s%self.length)/self.step
        i=int(u)%self.count; j=(i+1)%self.count; t=u-int(u)
        a,b=self.points[i],self.points[j]
        h1,h2=self.directions[i],self.directions[j]
        dh=math.atan2(math.sin(h2-h1),math.cos(h2-h1))
        return mix(a[0],b[0],t),mix(a[1],b[1],t),h1+dh*t

    def curvature(self,s):
        u=(s%self.length)/self.step; i=int(u)%self.count
        return mix(self.curves[i],self.curves[(i+1)%self.count],u-int(u))


@dataclass
class Rival:
    name: str
    s: float
    lane: float
    color: tuple
    pace: float
    speed: float = 0.0
    finish: float | None = None


class Race:
    def __init__(self, track):
        self.track=track
        self.best=None
        self.reset()

    def reset(self):
        self.s=0.; self.lane=0.; self.speed=0.; self.steer=0.
        self.elapsed=0.; self.lap_start=0.; self.last=None
        self.lap=1; self.countdown=3.; self.finished=False
        self.finish_time=None; self.boost=100.; self.impact=0.
        names=['KELL','MORI','ARDEN','VEGA','KIM','NOVA','RAY']
        colors=[(205,55,60),(50,115,220),(232,181,57),(160,166,178),
                (48,180,158),(148,84,199),(225,113,44)]
        self.rivals=[Rival(n,18+i*11,(-1 if i%2 else 1)*2.1,colors[i],
                           72+i*1.35) for i,n in enumerate(names)]

    def rank(self):
        return 1+sum((r.finish is not None and (self.finish_time is None or r.finish<self.finish_time)) or
                     (r.finish is None and self.finish_time is None and r.s>self.s) for r in self.rivals)

    def update(self,dt,keys):
        if self.finished: return
        if self.countdown>0:
            self.countdown=max(0,self.countdown-dt); return
        self.elapsed+=dt
        throttle=bool({'up','w'} & keys); brake=bool({'down','s'} & keys)
        turn=int(bool({'right','d'} & keys))-int(bool({'left','a'} & keys))
        off=abs(self.lane)>ROAD_HALF-0.8
        boosting=throttle and 'shift_l' in keys and self.boost>0 and not off
        vmax=MAX_SPEED+(10 if boosting else 0)
        if throttle:
            self.speed+=((14 if boosting else 10.5)*(1-.70*self.speed/vmax))*dt
        else: self.speed-= (2.1+.065*self.speed)*dt
        if brake: self.speed-=22*dt
        if off: self.speed-= (10+.17*self.speed)*dt
        self.speed=clamp(self.speed,0,vmax)
        self.boost=clamp(self.boost+(-26 if boosting else 7)*dt,0,100)
        self.steer=mix(self.steer,turn,min(1,dt*7))

        curve=self.track.curvature(self.s+8)
        self.lane+=(self.steer*(1.9+.105*self.speed)-curve*self.speed**2*.075)*dt if self.speed>0.5 else 0
        self.impact=max(0,self.impact-dt)
        if abs(self.lane)>ROAD_HALF+2.1:
            self.lane=math.copysign(ROAD_HALF+2.1,self.lane)
            if self.speed>15 and self.impact==0:
                self.speed*=.68; self.impact=.35
        prev=self.s
        self.s+=self.speed*dt
        for i,r in enumerate(self.rivals):
            if r.finish is not None: continue
            c=abs(self.track.curvature(r.s+20))
            target=max(39,r.pace/(1+85*c))
            r.speed+=clamp(target-r.speed,-12*dt,8.5*dt)
            r.s+=r.speed*dt
            target_lane=clamp(2.2*math.sin(r.s*.002+i*1.8),-4.3,4.3)
            r.lane=mix(r.lane,target_lane,min(1,dt*.65))
            if r.s>=self.track.length*LAPS:
                r.s=self.track.length*LAPS; r.finish=self.elapsed
            gap=r.s-self.s
            if -3.2<gap<3.2 and abs(r.lane-self.lane)<1.9 and self.impact==0:
                self.speed=min(self.speed*.79,r.speed*.93); self.impact=.65
                self.lane+=.55 if self.lane>=r.lane else -.55
        old_lap=int(prev/self.track.length); new_lap=int(self.s/self.track.length)
        if new_lap>old_lap:

            fraction=clamp(((old_lap+1)*self.track.length-prev)/max(self.s-prev,1e-8),0,1)
            crossing=self.elapsed-dt+dt*fraction
            self.last=crossing-self.lap_start; self.lap_start=crossing
            self.best=self.last if self.best is None else min(self.best,self.last)
            if new_lap>=LAPS:
                self.finished=True; self.finish_time=crossing
                self.elapsed=crossing; self.s=self.track.length*LAPS
            self.lap=min(LAPS,new_lap+1)


@lru_cache(maxsize=64)
def font(size,bold=False):
    for name in (['arialbd.ttf','DejaVuSans-Bold.ttf'] if bold else ['arial.ttf','DejaVuSans.ttf']):
        try: return ImageFont.truetype(name,size)
        except OSError: pass
    return ImageFont.load_default(size=size)


def txt(d,xy,s,size=16,color=WHITE,bold=False,anchor=None):
    d.text(xy,str(s),font=font(size,bold),fill=color,anchor=anchor)


def poly(d,points,color):
    d.polygon([(round(x),round(y)) for x,y in points],fill=color)


@lru_cache(maxsize=16)
def car_sprite(color,player=False):

    im=Image.new('RGBA',(300,176)); d=ImageDraw.Draw(im)

    d.ellipse((18,117,282,172),fill=(0,0,0,130))
    d.polygon([(128,139),(172,139),(197,175),(103,175)],fill=(130,12,25,55))
    dark=blend(color,(5,7,10),.73); light=blend(color,(220,230,240),.43)

    for x in (43,220):
        d.rounded_rectangle((x,39,x+37,91),radius=8,fill=(9,11,15),outline=(70,78,87),width=2)
        d.line((x+9,43,x+9,85),fill=(43,50,59),width=2)
    d.polygon([(59,86),(125,60),(175,60),(241,86),(221,112),(79,112)],fill=(20,25,32),outline=(86,97,111))
    d.polygon([(126,15),(174,15),(193,74),(217,120),(183,145),(117,145),(83,120),(107,74)],fill=dark,outline=light,width=2)
    d.polygon([(139,18),(161,18),(174,62),(166,103),(134,103),(126,62)],fill=blend(color,(5,7,10),.48))
    d.ellipse((131,33,169,66),fill=(4,7,12),outline=(124,133,145),width=2)
    d.ellipse((143,39,157,53),fill=(185,190,199))
    d.arc((124,27,176,72),180,360,fill=(136,147,160),width=4)

    for x in (21,223):
        d.rounded_rectangle((x,80,x+56,151),radius=13,fill=(9,11,15),outline=(83,92,103),width=2)
        for k in range(4):
            xx=x+10+k*9; d.line((xx,88,xx-3,141),fill=(32+k*4,37+k*4,44+k*4),width=2)
        d.arc((x+4,84,x+52,149),75,290,fill=RED if player else color,width=2)
    d.polygon([(79,105),(110,87),(190,87),(221,105),(202,145),(98,145)],fill=dark,outline=(103,112,123),width=2)
    d.polygon([(99,127),(201,127),(190,151),(110,151)],fill=(9,12,16),outline=(65,73,83))
    for x in range(117,192,15): d.line((x,132,x-3,148),fill=(84,91,100),width=2)

    d.polygon([(68,60),(232,60),(226,83),(74,83)],fill=(9,12,18),outline=light,width=2)
    d.polygon([(66,57),(76,60),(77,106),(65,102)],fill=(16,20,27),outline=(110,120,132))
    d.polygon([(224,60),(234,57),(235,102),(223,106)],fill=(16,20,27),outline=(110,120,132))
    d.line((79,63,222,63),fill=color,width=3)
    d.line((108,83,115,103),fill=(115,124,136),width=4)
    d.line((192,83,185,103),fill=(115,124,136),width=4)
    if player: txt(d,(150,72),'N E S T I M S',12,WHITE,True,'mm')
    else: d.line((102,73,198,73),fill=color,width=4)
    d.rounded_rectangle((139,118,161,139),radius=3,fill=(112,8,18),outline=(250,50,62),width=2)
    for y in range(121,137,5):
        for x in (143,149,155): d.rectangle((x,y,x+2,y+2),fill=(255,190,183))
    d.line((91,113,115,103),fill=light,width=2); d.line((209,113,185,103),fill=light,width=2)
    return im


@lru_cache(maxsize=256)
def scaled_rival(color, width):
    height=max(3, int(width*176/300))
    return car_sprite(color).resize((width,height),Image.Resampling.BILINEAR)


@lru_cache(maxsize=128)
def player_sprite(width, angle):
    sprite=car_sprite((110,122,142),True).resize((width,int(width*176/300)),Image.Resampling.BILINEAR)
    if angle:
        sprite=sprite.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
    return sprite


class View:
    def __init__(self,track):
        self.track=track; self.t=0.; self.fps=0.; self.show_fps=True
        self.quality=0; self._hud_key=None; self._hud_image=None; self._hud_time=-1.
        self.render_ms=0.; self.display_ms=0.
        rng=random.Random(44)
        self.rain=[(rng.random()*W,rng.random()*H,rng.uniform(170,500),rng.uniform(7,25)) for _ in range(160)]
        self.sky=self.make_sky()
        xs=[p[0] for p in track.points]; ys=[p[1] for p in track.points]
        self.map_bounds=(min(xs),min(ys),max(xs),max(ys))
        self.map_points=[self.map_xy(*p) for p in track.points[::5]]

    def make_sky(self):
        im=Image.new('RGB',(W,H),(9,14,22)); d=ImageDraw.Draw(im)
        for y in range(HORIZON+1):
            d.line((0,y,W,y),fill=blend((4,7,14),(39,50,69),y/HORIZON))
        rng=random.Random(7)

        x=0
        while x<W:
            bw=rng.randint(12,40); bh=rng.randint(15,100); top=HORIZON-bh
            d.rectangle((x,top,x+bw,HORIZON),fill=(13,20,31),outline=(36,46,61))
            if bh>70: d.line((x+bw//2,top,x+bw//2,top-12),fill=(91,102,122))
            for wx in range(x+4,x+bw-2,7):
                for wy in range(top+7,HORIZON-3,10):
                    if rng.random()<.30: d.rectangle((wx,wy,wx+2,wy+3),fill=rng.choice([(73,99,129),(116,118,102),(43,64,91)]))
            x+=bw+3
        return im

    def map_xy(self,x,y):
        x0,y0,x1,y1=self.map_bounds
        scale=min(128/(x1-x0),84/(y1-y0))
        return 93+(x-(x0+x1)/2)*scale,460-(y-(y0+y1)/2)*scale

    def frame(self,race,mode='race',dt=0.033):
        self.t+=dt
        im=self.sky.copy(); d=ImageDraw.Draw(im)
        cam_s=race.s-CAM_BACK
        cx,cz,heading=self.track.sample(cam_s)

        sh,ch=math.sin(heading),math.cos(heading)
        cx+=ch*race.lane; cz-=sh*race.lane

        stations={}
        projected={}
        def proj(s,lateral=0,height=0):
            key=(s,lateral,height)
            if key in projected: return projected[key]
            station=stations.get(s)
            if station is None:
                x,z,a=self.track.sample(s)
                dx,dz=x-cx,z-cz
                station=(dx*ch-dz*sh,dx*sh+dz*ch,math.cos(a-heading),-math.sin(a-heading))
                stations[s]=station
            xx,zz,nx,nz=station
            xx+=nx*lateral; zz+=nz*lateral
            if zz<=.65: result=None
            else:
                scale=FOCAL/zz
                result=(W/2+xx*scale,HORIZON+(CAM_HEIGHT-height)*scale,zz)
            projected[key]=result
            return result

        d.rectangle((0,HORIZON,W,H),fill=(14,21,28))
        first=math.floor((cam_s+3)/STEP)*STEP
        if first<=cam_s+2: first+=STEP
        segments=[]; s=first; previous_depth=0
        while s<cam_s+850:
            center=proj(s)
            if center is None: s+=STEP; continue
            if center[2]<previous_depth-.1: break
            previous_depth=center[2]
            ps=[proj(s,lat) for lat in (-ROAD_HALF-3,-ROAD_HALF-.5,-ROAD_HALF, -ROAD_HALF/3,ROAD_HALF/3,ROAD_HALF,ROAD_HALF+.5,ROAD_HALF+3)]
            if any(p is None for p in ps): s+=STEP; continue
            segments.append((s,ps,center))

            distance=s-cam_s
            if self.quality==0:
                stride=STEP if distance<48 else STEP*2 if distance<120 else STEP*4 if distance<300 else STEP*6
            elif self.quality==1:
                stride=STEP if distance<80 else STEP*2 if distance<200 else STEP*4 if distance<500 else STEP*5
            else:
                stride=STEP if distance<120 else STEP*2 if distance<300 else STEP*3 if distance<520 else STEP*4
            s+=stride

        if segments:
            near=cam_s+1.6
            ps=[proj(near,lat) for lat in (-ROAD_HALF-3,-ROAD_HALF-.5,-ROAD_HALF,-ROAD_HALF/3,ROAD_HALF/3,ROAD_HALF,ROAD_HALF+.5,ROAD_HALF+3)]
            c=proj(near)
            if c and all(p is not None for p in ps): segments.insert(0,(near,ps,c))
        fog=(36,47,63)
        rivals=[]
        for r in race.rivals:
            if r.finish is not None: continue

            gap=r.s-race.s
            if -1<gap<760:
                p=proj(r.s,r.lane)
                if p and p[2]>3: rivals.append((r.s,p,r))
        rivals.sort(reverse=True,key=lambda v:v[0]); ri=0
        def draw_rival(p,r):
            x,y,z=p; w=int(FOCAL*2.7/z)
            if w<4 or x<-w or x>W+w: return

            w=min(260,max(4,4*round(w/4))); sprite=scaled_rival(r.color,w)
            h=sprite.height
            im.paste(sprite,(int(x-w/2),int(y-h*.85)),sprite)
        for i in range(len(segments)-2,-1,-1):
            sa,a,ac=segments[i]; sb,b,bc=segments[i+1]
            f=clamp(ac[2]/650,0,1); alt=int(sa//STEP)%2
            def strip(l,r,color): poly(d,[a[l][:2],a[r][:2],b[r][:2],b[l][:2]],blend(color,fog,f*.85))
            strip(0,1,(23,32,39) if alt else (19,27,33)); strip(6,7,(23,32,39) if alt else (19,27,33))
            strip(2,5,(44,50,59) if alt else (41,47,56))
            kerb=(198,203,209) if int(sa//8)%2==0 else (157,31,43)
            strip(1,2,kerb); strip(5,6,kerb)

            for idx in (2,5):
                d.line((a[idx][0],a[idx][1],b[idx][0],b[idx][1]),fill=blend((184,197,213),fog,f),width=max(1,int(80/ac[2])))
            if int(sa//12)%2==0 and (self.quality!=0 or ac[2]<160):
                d.line((a[3][0],a[3][1],b[3][0],b[3][1]),fill=blend((67,78,93),fog,f),width=max(1,int(29/ac[2])))
                d.line((a[4][0],a[4][1],b[4][0],b[4][1]),fill=blend((79,89,102),fog,f),width=max(1,int(30/ac[2])))

            if sa%self.track.length<8 or sb%self.track.length<sa%self.track.length:
                for j in range(12):
                    u=j/12; v=(j+1)/12
                    points=[(mix(a[2][0],a[5][0],u),mix(a[2][1],a[5][1],u)),(mix(a[2][0],a[5][0],v),mix(a[2][1],a[5][1],v)),(mix(b[2][0],b[5][0],v),mix(b[2][1],b[5][1],v)),(mix(b[2][0],b[5][0],u),mix(b[2][1],b[5][1],u))]
                    poly(d,points,(211,217,225) if (j+alt)%2==0 else (24,28,34))

            for side in (-1,1):
                if self.quality==0 and ac[2]>350: continue
                lat=side*(ROAD_HALF+1.3)
                low1,low2=proj(sa,lat),proj(sb,lat)
                high1,high2=proj(sa,lat,1.05),proj(sb,lat,1.05)
                if all(p is not None for p in (low1,low2,high1,high2)):
                    poly(d,[low1[:2],low2[:2],high2[:2],high1[:2]],blend((48,58,70),fog,f))
                    d.line((*high1[:2],*high2[:2]),fill=blend((117,132,147),fog,f),width=max(1,int(28/ac[2])))
                    if int(sa//STEP)%5==0: d.line((*low1[:2],*high1[:2]),fill=blend((165,177,188),fog,f),width=1)
                lamp_s=math.ceil(sa/(18*STEP))*(18*STEP)
                if lamp_s<sb and ac[2]>8:
                    foot,top=proj(lamp_s,side*(ROAD_HALF+2.8)),proj(lamp_s,side*(ROAD_HALF+2.8),7.8)
                    if foot and top:
                        d.line((*foot[:2],*top[:2]),fill=blend((108,124,145),fog,f),width=max(1,int(62/ac[2])))
                        radius=clamp(int(140/ac[2]),1,12); x,y=top[:2]
                        d.ellipse((x-radius*2,y-radius*2,x+radius*2,y+radius*2),fill=blend((91,114,144),fog,f))
                        d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=blend((244,247,255),fog,f*.5))
            while ri<len(rivals) and rivals[ri][0]>=sa:
                draw_rival(rivals[ri][1],rivals[ri][2]); ri+=1
        while ri<len(rivals):
            draw_rival(rivals[ri][1],rivals[ri][2]); ri+=1

        p=proj(race.s,race.lane)
        if p:
            x,y,z=p; w=int(clamp(FOCAL*2.85/z,190,295)); h=int(w*176/300)
            w=min(296,max(190,2*round(w/2))); h=int(w*176/300)
            sprite=player_sprite(w,round(-race.steer*5)/2)
            im.paste(sprite,(int(x-sprite.width/2),int(y-h*.83)),sprite)

        d=ImageDraw.Draw(im,'RGBA')
        for rx,ry,vel,length in self.rain[:(48,96,160)[self.quality]]:
            y=(ry+self.t*(vel+race.speed*1.7))%H
            x=(rx-self.t*42-race.steer*12)%W
            d.line((x,y,x-5,y+length),fill=(159,187,218,58),width=1)

        key=(mode,race.lap,race.rank(),math.ceil(race.countdown),race.impact>0,
             abs(race.lane)>ROAD_HALF-.8,self.show_fps,self.quality)
        now=time.monotonic()
        if self._hud_image is None or key!=self._hud_key or now-self._hud_time>=.1:
            self._hud_image=Image.new('RGBA',(W,H))
            self.hud(self._hud_image,race,mode)
            self._hud_key=key; self._hud_time=now
        im.paste(self._hud_image,(0,0),self._hud_image)
        return im

    def hud(self,im,r,mode):
        d=ImageDraw.Draw(im,'RGBA')
        d.rectangle((0,0,W,52),fill=(5,8,13,220)); d.line((0,52,W,52),fill=(70,84,104,200))
        txt(d,(20,12),'NESTIMS',18,WHITE,True); txt(d,(W//2,25),'RACING  LINE',25,WHITE,True,'mm')
        txt(d,(W-20,25),'NIGHT CIRCUIT  /  WET',12,MUTED,True,'rm')
        d.rounded_rectangle((16,64,171,182),radius=9,fill=(6,10,15,212),outline=(73,88,108,180))
        txt(d,(28,73),'POSITION',11,MUTED,True); txt(d,(28,90),f'P{r.rank()}',39,WHITE,True)
        txt(d,(156,115),'/ 8',16,MUTED,False,'rm'); txt(d,(28,145),f'LAP  {r.lap} / {LAPS}',18,WHITE,True)
        d.rounded_rectangle((W-203,64,W-16,184),radius=9,fill=(6,10,15,212),outline=(73,88,108,180))
        txt(d,(W-190,75),'RACE TIME',11,MUTED,True); txt(d,(W-190,90),fmt(r.elapsed),24,WHITE,True)
        txt(d,(W-190,125),'BEST',11,MUTED); txt(d,(W-28,125),fmt(r.best),14,WHITE,False,'rt')
        txt(d,(W-190,149),'LAP',11,MUTED); txt(d,(W-28,149),fmt(r.elapsed-r.lap_start),14,WHITE,False,'rt')
        d.rounded_rectangle((16,395,170,524),radius=10,fill=(6,10,15,220),outline=(73,88,108,180))
        txt(d,(28,405),'CIRCUIT',10,MUTED,True)
        d.line(self.map_points+[self.map_points[0]],fill=(109,124,145),width=3,joint='curve')
        for rival in r.rivals:
            x,y,_=self.track.sample(rival.s); x,y=self.map_xy(x,y); d.ellipse((x-2,y-2,x+2,y+2),fill=(*rival.color,255))
        x,y,_=self.track.sample(r.s); x,y=self.map_xy(x,y); d.ellipse((x-4,y-4,x+4,y+4),fill=RED,outline=WHITE)
        d.rounded_rectangle((W-205,394,W-16,524),radius=10,fill=(6,10,15,225),outline=(73,88,108,180))
        txt(d,(W-188,405),'SPEED',11,MUTED,True); txt(d,(W-188,424),f'{round(r.speed*3.6):03d}',49,WHITE,True)
        txt(d,(W-28,460),'KM/H',13,MUTED,True,'rm'); gear=0 if r.speed<1 else min(8,1+int(r.speed*3.6/42))
        txt(d,(W-188,495),f'GEAR  {gear if gear else "N"}',15,WHITE,True)
        d.rectangle((W-100,496,W-28,504),fill=(42,48,57)); d.rectangle((W-100,496,W-100+72*clamp(r.speed/MAX_SPEED,0,1),504),fill=RED)
        d.rounded_rectangle((335,484,625,523),radius=8,fill=(6,10,15,225),outline=(73,88,108,180))
        txt(d,(347,493),'BOOST',10,MUTED,True)
        for i in range(12):
            x=403+i*16; d.polygon([(x,496),(x+13,496),(x+9,512),(x-4,512)],fill=RED if r.boost>i*100/12 else (48,54,64))
        if self.show_fps:
            txt(d,(W//2,110),f'{self.fps:.0f} FPS  /  {QUALITY[self.quality]}',12,MUTED,True,'mt')
            txt(d,(W//2,127),f'RENDER {self.render_ms:.1f} ms  /  DISPLAY {self.display_ms:.1f} ms',10,MUTED,False,'mt')
        if r.impact>0: txt(d,(W//2,65),'CONTACT',14,RED,True,'mt')
        if abs(r.lane)>ROAD_HALF-.8: txt(d,(W//2,86),'OFF TRACK',14,(255,188,85),True,'mt')
        if mode=='race' and r.countdown>0: txt(d,(W//2,H//2-20),str(math.ceil(r.countdown)),96,WHITE,True,'mm')
        if mode in ('menu','pause','finish'):
            d.rectangle((0,53,W,H),fill=(3,5,10,202))
            title={'menu':'RACING LINE','pause':'PAUSED','finish':'RACE COMPLETE'}[mode]
            txt(d,(W//2,139),title,53,WHITE,True,'mm')
            d.line((W//2-122,177,W//2+122,177),fill=RED,width=4)
            if mode=='menu':
                txt(d,(W//2,205),'NESTIMS  /  PROJECT 26',13,MUTED,True,'mm')
                txt(d,(W//2,245),'NIGHT CIRCUIT   ·   3 LAPS   ·   8 DRIVERS',19,WHITE,True,'mm')
                txt(d,(W//2,284),'W / UP  accelerate     S / DOWN  brake',14,WHITE,False,'mm')
                txt(d,(W//2,306),'A / D or arrows  steer     LEFT SHIFT  boost',14,WHITE,False,'mm')
                txt(d,(W//2,328),'P pause   R restart   F2 quality   F3 FPS   F11 fullscreen',13,MUTED,False,'mm')
            elif mode=='finish':
                txt(d,(W//2,222),f'P{r.rank()} / 8',39,WHITE,True,'mm')
                txt(d,(W//2,279),f'TOTAL  {fmt(r.elapsed)}    BEST  {fmt(r.best)}',19,WHITE,False,'mm')
            else: txt(d,(W//2,259),'P or Enter to resume  /  R to restart',19,WHITE,False,'mm')
            d.rounded_rectangle((W//2-145,366,W//2+145,412),radius=8,fill=RED)
            txt(d,(W//2,389),'ENTER  /  '+('START RACE' if mode=='menu' else 'RESUME' if mode=='pause' else 'RACE AGAIN'),17,WHITE,True,'mm')
            txt(d,(W//2,450),'RACING LINE  v0.1.3  |  ARCADE PROTOTYPE',11,MUTED,True,'mm')


def viewport_size(width, height):

    width, height = max(1, width), max(1, height)

    if abs(width - height * W / H) <= 1:
        return width, height
    scale = min(width / W, height / H)
    return max(1, round(W * scale)), max(1, round(H * scale))


class App:
    def __init__(self):
        import tkinter as tk
        self.root=tk.Tk(); self.root.title('Racing Line | NESTIMS')
        self.root.geometry(f'{W}x{H}'); self.root.minsize(640,360)
        self.root.configure(bg='black'); self.canvas=tk.Canvas(self.root,bg='black',highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.item=self.canvas.create_image(0,0,anchor='center')
        self.photo=None; self._display_size=None; self._viewport=None
        self.track=Track(); self.race=Race(self.track); self.view=View(self.track)
        self.keys=set(); self.mode='menu'; self.fullscreen=False; self.last=time.monotonic()
        self.root.bind('<KeyPress>',self.press); self.root.bind('<KeyRelease>',self.release)
        self.root.bind('<FocusOut>',self.blur)
        self.root.protocol('WM_DELETE_WINDOW',self.root.destroy)
        self.root.after(10,self.tick)

    def blur(self,event):
        self.keys.clear()
        if self.mode=='race': self.mode='pause'

    def press(self,event):
        k=event.keysym.lower(); fresh=k not in self.keys; self.keys.add(k)
        if not fresh:return
        if k=='escape':
            if self.fullscreen: self.fullscreen=False; self.root.attributes('-fullscreen',False)
            elif self.mode=='race': self.mode='pause'
            else: self.root.destroy()
        elif k=='f11':
            self.fullscreen=not self.fullscreen; self.root.attributes('-fullscreen',self.fullscreen)
        elif k=='f2': self.view.quality=(self.view.quality+1)%len(QUALITY)
        elif k=='f3': self.view.show_fps=not self.view.show_fps
        elif k=='return':
            if self.mode in ('menu','finish'): self.race.reset(); self.mode='race'
            elif self.mode=='pause': self.mode='race'
        elif k=='p':
            if self.mode=='race':self.mode='pause'
            elif self.mode=='pause':self.mode='race'
        elif k=='r': self.race.reset(); self.mode='race'
        elif k=='m': self.mode='menu'; self.race.reset()

    def release(self,event): self.keys.discard(event.keysym.lower())

    def tick(self):
        now=time.monotonic(); wall_dt=now-self.last; dt=min(.25,wall_dt); self.last=now
        if wall_dt>0: self.view.fps=mix(self.view.fps,1/wall_dt,.12)
        if self.mode=='race':
            # Fixed-sized substeps keep collision and steering stable during slow frames.
            steps=max(1,math.ceil(dt/.02))
            for _ in range(steps): self.race.update(dt/steps,self.keys)
            if self.race.finished:self.mode='finish'
        render_start=time.monotonic()
        im=self.view.frame(self.race,self.mode,dt if self.mode!='pause' else 0)
        self.view.render_ms=mix(self.view.render_ms,(time.monotonic()-render_start)*1000,.12)
        display_start=time.monotonic()
        ww,hh=max(1,self.canvas.winfo_width()),max(1,self.canvas.winfo_height())

        size=viewport_size(ww,hh)
        if size!=(W,H):
            im=im.resize(size,Image.Resampling.NEAREST if self.view.quality==0 else Image.Resampling.BILINEAR)
        if self._display_size!=size or self.photo is None:
            self.photo=ImageTk.PhotoImage(im)
            self.canvas.itemconfigure(self.item,image=self.photo)
            self._display_size=size
        else:
            self.photo.paste(im)
        if self._viewport!=(ww,hh):
            self.canvas.coords(self.item,ww//2,hh//2)
            self._viewport=(ww,hh)

        self.root.update_idletasks()
        self.view.display_ms=mix(self.view.display_ms,(time.monotonic()-display_start)*1000,.12)
        self.root.after(max(1,round(1000/TARGET_FPS-(time.monotonic()-now)*1000)),self.tick)

    def run(self): self.root.mainloop()


def self_test():
    assert viewport_size(1366,768)==(1366,768)
    assert viewport_size(1920,1080)==(1920,1080)
    assert viewport_size(1280,1024)==(1280,720)
    assert viewport_size(640,360)==(640,360)
    assert viewport_size(0,0)==(1,1)
    track=Track(); assert track.length>3000
    assert math.dist(track.sample(0)[:2],track.sample(track.length)[:2])<1e-6
    race=Race(track); view=View(track)
    assert race.rank()==8
    view.frame(race,'menu').save(Path(__file__).with_name('RacingLine_v0.1.3_preview.png'))
    for _ in range(300):race.update(.02,{'w'})
    assert race.speed>0 and race.s>0 and race.countdown==0
    for _ in range(100):race.update(.02,{'w','shift_l'})
    assert race.boost<100

    for i in range(16):
        race.s=track.length*i/16;race.lane=math.sin(i)*4
        assert view.frame(race).size==(W,H)
    race.s=track.length*LAPS-1;race.lap=LAPS;race.speed=60;race.update(.03,{'w'})
    assert race.finished and race.best is not None
    assert view.frame(race,'finish').size==(W,H)
    for quality in range(len(QUALITY)):
        view.quality=quality
        assert view.frame(race,'race').size==(W,H)
        assert view._hud_key[-1]==quality
    race.reset();assert not race.finished and race.speed==0
    print(f'Self-test passed. Circuit: {track.length:.0f} m. Preview saved.')


if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:App().run()
