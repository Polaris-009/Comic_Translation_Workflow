import cv2
import numpy as np
from PIL import Image

def erase_isolated_ink(region, thresh=150, bg=None, safe_border=1):
    # Component connectivity is measured on black ink, not JPEG grey noise.
    # A one-pixel dilation then includes antialiased edges of isolated letters.
    a=np.asarray(region).copy();gray=a.mean(axis=2)
    dark=(gray<150).astype(np.uint8)
    _,labels,stats,_=cv2.connectedComponentsWithStats(dark,8)
    border=np.unique(np.concatenate((labels[0,:],labels[-1,:],labels[:,0],labels[:,-1])))
    protected=np.isin(labels,border[border!=0])
    isolated=(labels!=0)&~protected
    kernel=np.ones((3,3),np.uint8)
    erase=cv2.dilate(isolated.astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)
    protect=cv2.dilate(protected.astype(np.uint8),kernel).astype(bool)
    erase &= ~protect
    if bg is None:
        bright=a[gray>210];bg=np.median(bright,axis=0).astype(int).tolist() if len(bright) else [255,255,255]
    a[erase]=bg
    return Image.fromarray(a),erase
