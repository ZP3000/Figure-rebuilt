"""Opt-in attached-label box refinement; no identity inference or auto-accept."""
from __future__ import annotations

from PIL import Image

from panel_labels import token_label


def split_character_boxes(lines, height):
    """Convert Tesseract bottom-left half-open coordinates to top-left."""
    characters = []
    for line in lines.splitlines():
        fields = line.split()
        if len(fields) != 6 or len(fields[0]) != 1:
            return []
        char,left,bottom,right,top,page = fields
        try:
            l,b,r,t,p = map(int,(left,bottom,right,top,page))
        except ValueError:
            return []
        if p != 0 or not (0 <= l < r and 0 <= b < t <= height):
            return []
        characters.append((char,[l,height-t,r,height-b]))
    return characters


def confirmed_marker_box(token, characters, width):
    """Require the same complete token, not an isolated matching letter."""
    parsed = token_label(token)
    if not parsed or parsed[1] != "attached":
        return None
    expected = "".join(token.strip().split())
    seen = "".join(c for c,_ in characters)
    if seen.casefold() != expected.casefold():
        return None
    marker = "".join(token.strip()[:parsed[2]].split())
    points = [b for _,b in characters[:len(marker)]]
    tail = [b for _,b in characters[len(marker):]]
    if not points or not tail or any(b[2] > width for _, b in characters):
        return None
    box = [min(b[0] for b in points),min(b[1] for b in points),
           max(b[2] for b in points),max(b[3] for b in points)]
    if box[2] > min(b[0] for b in tail):
        return None
    return box


def refine(image, word_box, token, timeout=3):
    """Refine on a small word crop; no override when character evidence differs."""
    import math
    import pytesseract
    x,y,r,b = map(int, word_box)
    if not (0 <= x < r <= image.width and 0 <= y < b <= image.height):
        return None
    scale = max(1,min(6,math.ceil(72/(b-y))))
    crop = image.crop((x,y,r,b)).convert("L")
    view = crop.resize((crop.width*scale,crop.height*scale),Image.Resampling.LANCZOS)
    try:
        result = pytesseract.image_to_boxes(view,config="--psm 7",timeout=timeout)
    except RuntimeError:
        return None
    box = confirmed_marker_box(token, split_character_boxes(result,view.height),view.width)
    if box is None:
        return None
    return [x+math.floor(box[0]/scale), y+math.floor(box[1]/scale),
            x+math.ceil(box[2]/scale), y+math.ceil(box[3]/scale)]
