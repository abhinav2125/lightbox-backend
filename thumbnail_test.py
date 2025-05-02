import rawpy
from PIL import Image
import os
import logging

logging.basicConfig(level=logging.INFO)

image_path = "/mnt/synology/capture/10_2-front.arw"
thumbnail_path = "/mnt/synology/capture/thumbnails/10_2-front_thumb.jpg"

os.makedirs(os.path.dirname(thumbnail_path), exist_ok=True)
try:
    # Read RAW file using rawpy
    with rawpy.imread(image_path) as raw:
        rgb = raw.postprocess()
    # Convert to PIL Image
    img = Image.fromarray(rgb)
    img.thumbnail((100, 100))
    img.save(thumbnail_path, 'JPEG', quality=90)
    logging.info(f"Thumbnail saved to {thumbnail_path}")
except Exception as e:
    logging.error(f"Error generating thumbnail: {e}")