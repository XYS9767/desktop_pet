"""Locate the paired violet irises and bend their texture toward the cursor."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QCursor, QImage


def eye_pair(image):
    # A small search image keeps the cost independent of the display DPI.
    small = image.scaled(96, 96, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = bytes(small.constBits())
    candidates = set()
    for y in range(22, 59):
        for x in range(19, 78):
            offset = 4*(y*96+x)
            r,g,b,a = pixels[offset:offset+4]
            if a>220 and 65<g<179 and b-r>26 and b-g>37 and r-g>3:
                candidates.add((x,y))
    blobs = []
    while candidates:
        stack = [candidates.pop()]
        points = []
        while stack:
            x,y = stack.pop()
            points.append((x,y))
            for pt in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if pt in candidates:
                    candidates.remove(pt)
                    stack.append(pt)
        if 4 <= len(points) <= 85:
            xs,ys = zip(*points)
            width,height = max(xs)-min(xs)+1,max(ys)-min(ys)+1
            if 2<=width<=12 and 2<=height<=12:
                blobs.append(((min(xs)+max(xs)+1)/2,(min(ys)+max(ys)+1)/2,width,height))
    best = None
    for left in blobs:
        for right in blobs:
            gap = right[0]-left[0]
            if not (8<=gap<=24 and abs(left[1]-right[1])<3):
                continue
            score = (abs(gap-14)+2*abs(left[1]-right[1])+abs(left[2]-right[2])+
                     abs(left[3]-right[3])+.25*abs(left[1]-42)+.35*abs(left[0]+right[0]-96))
            if best is None or score<best[0]:
                best=(score,(left,right))
    return best[1] if best and best[0]<17 else ()


def region(point):
    if point.y()<.56:
        return 'head'
    if point.x()<.31 or point.x()>.69:
        return 'wing'
    return 'body'


class Gaze:
    def __init__(self, pet):
        self.pet=pet
        self.position=QCursor.pos()
        self.frame_key=None
        self.eyes=()
        self.timer=QTimer(pet)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.poll)

    def sync(self):
        if self.pet.isVisible() and self.pet.settings.get('character','builtin')=='builtin':
            self.timer.start()
        else:
            self.timer.stop()

    def poll(self):
        position=QCursor.pos()
        if position!=self.position:
            self.position=position
            self.pet.update()

    def paint(self,painter,frame,target,canvas):
        if self.pet.settings.get('character','builtin')!='builtin' or target.isEmpty():
            return
        key=frame.cacheKey()
        if self.frame_key!=key:
            self.eyes=eye_pair(frame.toImage())
            self.frame_key=key
        if not self.eyes:
            return
        local=self.pet.mapFromGlobal(self.position)
        scaled=QPointF(canvas.x()+local.x()*canvas.width()/max(1,self.pet.width()),
                       canvas.y()+local.y()*canvas.height()/max(1,self.pet.height()))
        inverse,ok=self.pet.frame_transform(canvas).inverted()
        if not ok:
            return
        point=inverse.map(scaled)
        cx=sum(e[0] for e in self.eyes)/192
        cy=sum(e[1] for e in self.eyes)/192
        dx=(point.x()-target.x())/target.width()-cx
        dy=(point.y()-target.y())/target.height()-cy
        length=max(.20,math.hypot(dx,dy))
        for x,y,w,h in self.eyes:
            # Anchor the outside of each patch. Moving its inner rectangle
            # slides the original iris and highlights while preserving the lids.
            rx=min(5.8,max(3.8,w*.85))
            ry=min(4.3,max(2.6,h*.63))
            sx=(x-rx,x-.48*rx,x+.48*rx,x+rx)
            sy=(y-ry,y-.49*ry,y+.49*ry,y+ry)
            tx=(sx[0],sx[1]+dx/length*rx*.42,sx[2]+dx/length*rx*.42,sx[3])
            ty=(sy[0],sy[1]+dy/length*ry*.35,sy[2]+dy/length*ry*.35,sy[3])
            for row in range(3):
                for col in range(3):
                    src=QRectF(sx[col]*frame.width()/96,sy[row]*frame.height()/96,
                               (sx[col+1]-sx[col])*frame.width()/96,(sy[row+1]-sy[row])*frame.height()/96)
                    dst=QRectF(target.x()+tx[col]*target.width()/96,target.y()+ty[row]*target.height()/96,
                               (tx[col+1]-tx[col])*target.width()/96,(ty[row+1]-ty[row])*target.height()/96)
                    painter.drawPixmap(dst,frame,src)

