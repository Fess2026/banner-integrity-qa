"""Generate fully synthetic, rights-cleared fixtures, no brands or live offers."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import json
import argparse


def create_demo(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    product = Image.new("RGBA", (120, 200))
    d = ImageDraw.Draw(product)
    d.rounded_rectangle((10, 5, 109, 199), 10, fill="#d9b67c")
    d.rectangle((19, 70, 100, 143), fill="#15364a")
    d.text((29, 94), "SAMPLE", fill="white")
    d.rectangle((20, 20, 99, 37), fill="#403b33")
    product.save(folder/"product.png")
    banner = Image.new("RGB",(600,600),"#e9e4d8")
    draw = ImageDraw.Draw(banner)
    draw.rectangle((0, 0, 600, 260), fill="#d6e1e7")
    draw.ellipse((110, 410, 320, 460),fill="#b2a99a")
    banner.paste(product,(160,240),product)
    draw.rectangle((340,320,585,470),fill="#173748")
    font=ImageFont.load_default(size=36)
    draw.text((355,340),"DEMO ONLY",fill="#ffffff", font=font)
    draw.text((355,393),"100 → 60",fill="#ffffff", font=font)
    glyph_bbox=draw.textbbox((0,0),"100 → 60",font=font)
    glyph_height=glyph_bbox[3]-glyph_bbox[1]
    banner.save(folder/"banner.png")
    spec = {"banner":"banner.png","size":[600,600],
            "product":{"reference":"product.png","rect":[160,240,280,440],"channel_tolerance":0},
            "text_regions":[{"name":"price","rect":[340,320,585,470],
                "foreground":"#ffffff","background":"#173748","glyph_height_px":glyph_height,
                "mobile_width":360,"min_mobile_glyph_px":12}],
            "prices":{"old":"100","new":"60","discount_percent":40,"valid_until":"2099-12-31"}}
    (folder/"manifest.json").write_text(json.dumps(spec,indent=2)+"\n")
    return folder/"manifest.json"


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    print(create_demo(parser.parse_args().folder))
