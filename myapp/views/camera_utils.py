import threading
import logging
import time
import gphoto2 as gp

# Global lock for camera access - shared across all camera views
camera_lock = threading.Lock()

CAMERA_INIT_RETRIES = 3
CAMERA_INIT_RETRY_DELAY = 2

logger = logging.getLogger(__name__)


def init_camera_with_retries():
    """Initializes the camera with retries."""
    for attempt in range(CAMERA_INIT_RETRIES):
        try:
            camera = gp.Camera()
            camera.init()
            logger.info("Camera initialized successfully.")
            return camera
        except gp.GPhoto2Error as ex:
            logger.error(f"Camera init attempt {attempt + 1}/{CAMERA_INIT_RETRIES} failed: [{ex.code}] {ex.string}")
            if attempt < CAMERA_INIT_RETRIES - 1:
                time.sleep(CAMERA_INIT_RETRY_DELAY)
        except Exception as e:
            logger.error(f"Unexpected error during camera init attempt {attempt + 1}: {e}")
            if attempt < CAMERA_INIT_RETRIES - 1:
                time.sleep(CAMERA_INIT_RETRY_DELAY)
    logger.error("Failed to initialize camera after all retries.")
    return None
