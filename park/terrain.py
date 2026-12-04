"""Shared, piecewise-planar elevation surface for the mountain park."""
import math

WIDTH, DEPTH = 96, 72
LEFT, BOTTOM = -WIDTH//2, -DEPTH//2
CANAL_LEVEL = .49
CROSSINGS = (18., 33.)


def smoothstep(a, b, value):
    t = min(1.,max(0.,(value-a)/(b-a)))
    return t*t*(3-2*t)


def bank_center(x):
    return -.85+1.33*math.sin((x-11)*.151)


def bank_width(x):
    return 2.12+.55*math.cos((x-13)*.28)


def hill(x,y,cx,cy,rx,ry,height):
    return height*max(0.,1.-((x-cx)/rx)**2-((y-cy)/ry)**2)**2


def design_height(x,y):
    base = max(0.,min(38.,y+17.))*.064
    quarry = hill(x,y,-20,16,15.5,13.5,2.85)
    wood = hill(x,y,-40,12,8.5,13,1.60)
    south = hill(x,y,-15,-25,12.5,8.4,1.34)
    bench = hill(x,y,31,22,10,8.2,1.59)
    cut = 0.
    if x>10:
        along = smoothstep(10.,15.5,x)
        across = 1.-smoothstep(bank_width(x)*.62,bank_width(x)+1.35,abs(y-bank_center(x)))
        deck = min(smoothstep(1.28,2.45,abs(x-crossing)) for crossing in CROSSINGS)
        cut = along*across*deck*1.13
    return round(base+quarry+wood+south+bench-cut,5)


GRID = tuple(tuple(design_height(x,y) for x in range(LEFT,LEFT+WIDTH+1))
             for y in range(BOTTOM,BOTTOM+DEPTH+1))


def ground(x,y):
    xx = min(WIDTH,max(0.,x-LEFT))
    yy = min(DEPTH,max(0.,y-BOTTOM))
    i,j = min(WIDTH-1,int(xx)),min(DEPTH-1,int(yy))
    u,v = xx-i,yy-j
    za,zb = GRID[j][i],GRID[j][i+1]
    zc,zd = GRID[j+1][i],GRID[j+1][i+1]
    if v<=u:
        return za+(zb-za)*u+(zd-zb)*v
    return za+(zd-zc)*u+(zc-za)*v


def wet(x,y):
    return x>=11. and abs(y-bank_center(x))<5. and ground(x,y)<CANAL_LEVEL


def height_data():
    return {"origin":[LEFT,BOTTOM],"width":WIDTH,"depth":DEPTH,
            "z":[height for row in GRID for height in row],"canalLevel":CANAL_LEVEL}
