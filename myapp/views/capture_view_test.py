import io
import locale
import logging
import gphoto2 as gp
from PIL import Image
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import subprocess
import os
import psutil
from myapp.models import MountedDevice, LightPin, LastActivity
import time
from myapp.serializers import LightPinSerializer
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import sys
from datetime import datetime, timedelta
import glob
import threading
import signal
from django.utils import timezone

# Global lock for camera access
camera_lock = threading.Lock()

# --- Logging Setup ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(threadName)s] - %(message)s',
    handlers=[
        logging.FileHandler('/tmp/django_camera.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# --- Stream Script Control ---
PID_FILE = "/tmp/live_view.pid"
STREAM_SCRIPT_PATH = "/home/pi/humza/lightbox_backend/myapp/liveview.py"  # Update with actual path
CAMERA_INIT_RETRIES = 3
CAMERA_INIT_RETRY_DELAY = 2
INACTIVITY_TIMEOUT = 60  # 1 minute in seconds

def stop_stream_script():
    """Stops the live view streaming script by PID or process name."""
    try:
        # Try PID file first
        if os.path.exists(PID_FILE):
            with open(PID_FILE, 'r') as f:
                pid = int(f.read().strip())
            if psutil.pid_exists(pid):
                logger.info(f"Sending SIGTERM to stream script with PID {pid}...")
                process = psutil.Process(pid)
                process.terminate()
                try:
                    process.wait(timeout=10)
                    logger.info("Stream script terminated successfully.")
                except psutil.TimeoutExpired:
                    logger.warning(f"Stream script (PID {pid}) did not terminate, sending SIGKILL...")
                    process.kill()
            else:
                logger.info(f"Process with PID {pid} not running.")
            if os.path.exists(PID_FILE):
                os.remove(PID_FILE)
                logger.info(f"Removed PID file: {PID_FILE}")
            return True

        # Fallback: Search for process by name
        logger.info("PID file not found, searching for live_view_stream.py process...")
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if 'liveview.py' in ' '.join(proc.info['cmdline']):
                    pid = proc.info['pid']
                    logger.info(f"Found stream script with PID {pid}, sending SIGTERM...")
                    proc.terminate()
                    proc.wait(timeout=10)
                    logger.info(f"Stream script (PID {pid}) terminated successfully.")
                    if os.path.exists(PID_FILE):
                        os.remove(PID_FILE)
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.TimeoutExpired) as e:
                logger.warning(f"Error terminating process {proc.info['pid']}: {e}")
                if isinstance(e, psutil.TimeoutExpired):
                    proc.kill()
                    logger.info(f"Forcibly killed stream script (PID {proc.info['pid']}).")
        logger.info("No stream script process found.")
        return True
    except Exception as e:
        logger.error(f"Error stopping stream script: {e}", exc_info=True)
        return False

def start_stream_script():
    """Starts the live view streaming script."""
    try:
        if os.path.exists(PID_FILE):
            with open(PID_FILE, 'r') as f:
                pid = int(f.read().strip())
            if psutil.pid_exists(pid):
                logger.info(f"Stream script already running with PID {pid}.")
                return True
            else:
                logger.info("Stale PID file found, removing...")
                os.remove(PID_FILE)

        logger.info("Starting stream script...")
        process = subprocess.Popen(
            ["python3", STREAM_SCRIPT_PATH],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True
        )
        time.sleep(2)  # Give the script time to start
        if process.poll() is None:
            logger.info(f"Stream script started with PID {process.pid}.")
            return True
        else:
            stdout, stderr = process.communicate()
            logger.error(f"Stream script failed to start: {stderr.decode()}")
            return False
    except Exception as e:
        logger.error(f"Error starting stream script: {e}", exc_info=True)
        return False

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

class LightAndNfsMixin:
    def turn_on_light(self, pin_number):
        try:
            subprocess.run(["pinctrl", "set", str(pin_number), "op", "dl"])
            logging.info(f"Light on pin {pin_number} turned on.")
            LastActivity.objects.update_or_create(
                id=1, defaults={'last_activity_time': timezone.now()}
            )
        except Exception as e:
            logging.error(f"Error turning on light for pin {pin_number}: {e}")

    def turn_off_light(self, pin_number):
        try:
            subprocess.run(["pinctrl", "set", str(pin_number), "op", "dh"])
            logging.info(f"Light on pin {pin_number} turned off.")
            LastActivity.objects.update_or_create(
                id=1, defaults={'last_activity_time': timezone.now()}
            )
        except Exception as e:
            logging.error(f"Error turning off light for pin {pin_number}: {e}")

    def turn_off_all_lights(self):
        try:
            pins = LightPin.objects.all()
            for pin in pins:
                self.turn_off_light(pin.pin_number)
            logging.info("All lights turned off.")
            LastActivity.objects.update_or_create(
                id=1, defaults={'last_activity_time': timezone.now()}
            )
        except Exception as e:
            logging.error(f"Error turning off all lights: {e}")

    def mount_nfs(self, mount_point):
        if not os.path.ismount(mount_point):
            try:
                subprocess.run(["sudo", "mount", "-t", "nfs", f"{self.NAS_IP}:{self.NFS_SHARE}", mount_point], check=True)
                logging.info(f"NFS share {mount_point} mounted successfully.")
            except subprocess.CalledProcessError as e:
                logging.error(f"Failed to mount NFS share: {e}")
                raise

    def get_next_image_number(self, mount_point):
        self.CAPTURE_DIR = 'capture'
        capture_dir = os.path.join(mount_point, self.CAPTURE_DIR)
        try:
            if not os.path.exists(capture_dir):
                os.makedirs(capture_dir)
            files = [f for f in os.listdir(capture_dir) if f.startswith('image') and f.endswith('.arw')]
            numbers = []
            for f in files:
                try:
                    num = int(f.split('_')[0][5:])
                    numbers.append(num)
                except ValueError:
                    continue
            next_image_number = max(numbers) + 1 if numbers else 30
            return next_image_number
        except Exception as e:
            logging.error(f"Error determining next image number: {e}")
            return str(e)

class CaptureImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    def post(self, request):
        with camera_lock:
            try:
                # Stop the streaming script
                if not stop_stream_script():
                    return Response({
                        "success": False,
                        "msg": "Failed to stop live view stream.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                locale.setlocale(locale.LC_ALL, '')
                logging.basicConfig(
                    format='%(levelname)s: %(name)s: %(message)s', level=logging.WARNING)
                gp.check_result(gp.use_python_logging())
                self.turn_off_all_lights()
                mount_point = request.data.get('mount_point')
                if not mount_point:
                    return Response({
                        "success": False,
                        "msg": "mount_point is required.",
                        "data": {}
                    }, status=status.HTTP_400_BAD_REQUEST)

                try:
                    device = MountedDevice.objects.get(path=mount_point)
                except MountedDevice.DoesNotExist:
                    return Response({
                        "success": False,
                        "msg": f"mount_point {mount_point} is not found in the database.",
                        "data": {}
                    }, status=status.HTTP_404_NOT_FOUND)
                
                image_suffix = request.data.get('description')
                if not image_suffix:
                    return Response({
                        "success": False,
                        "msg": "image_suffix is required.",
                        "data": {}
                    }, status=status.HTTP_400_BAD_REQUEST)

                self.turn_on_light_by_description(image_suffix)
                self.mount_nfs(mount_point)

                camera = init_camera_with_retries()
                if not camera:
                    return Response({
                        "success": False,
                        "msg": "Failed to initialize camera.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                config_data = request.data.get('config', {})
                if config_data:
                    config = camera.get_config()
                    self.set_camera_config(config, config_data)
                    camera.set_config(config)

                current_image_number = self.get_next_image_number(mount_point)
                image_filename = f"image{current_image_number}_{image_suffix}.arw"
                image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

                camera.trigger_capture()
                event_type, event_data = camera.wait_for_event(1000)
                if event_type == gp.GP_EVENT_FILE_ADDED:
                    camera_file_path = event_data
                    camera_file = camera.file_get(camera_file_path.folder, camera_file_path.name, gp.GP_FILE_TYPE_NORMAL)
                    camera_file.save(image_filepath)
                    file_info = {
                        "success": True,
                        "msg": "Image captured.",
                        "data": {
                            "filename": image_filename,
                            "path": mount_point + self.CAPTURE_DIR
                        }
                    }
                else:
                    file_info = {
                        "success": False,
                        "msg": "No file was captured.",
                        "data": {}
                    }

                try:
                    camera.exit()
                    logger.info("Camera released after capture.")
                except gp.GPhoto2Error as e:
                    logger.error(f"Error releasing camera: {e}")

                self.turn_off_all_lights()

                # Restart the streaming script
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream, but capture succeeded.")

                return Response(file_info, status=status.HTTP_200_OK)
            except gp.GPhoto2Error as e:
                logging.error(f"gPhoto2 error: {e}")
                return Response({
                    "success": False,
                    "msg": str(e),
                    "data": {}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            except Exception as e:
                logging.error(f"Unexpected error: {e}")
                return Response({
                    "success": False,
                    "msg": "An unexpected error occurred.",
                    "data": {"error": str(e)}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            finally:
                # Ensure stream is restarted even on error
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream after error.")

    def turn_on_light_by_description(self, description):
        try:
            light_pin = LightPin.objects.get(description=description)
            self.turn_on_light(light_pin.pin_number)
            logging.info(f"Light with description '{description}' turned on.")
        except LightPin.DoesNotExist:
            logging.error(f"No light found with description '{description}'.")
        except Exception as e:
            logging.error(f"Error turning on light with description '{description}': {e}")

    def set_camera_config(self, config, config_data):
        for key, value in config_data.items():
            try:
                child = config.get_child_by_name(key)
                child.set_value(value)
                logging.info(f"Set {key} to {value}")
            except gp.GPhoto2Error as e:
                logging.error(f"Error setting {key} to {value}: {e}")

class CaptureBatchImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"
    
    def get_next_group_number(self, mount_point):
        """Find the highest group number from existing files and increment it."""
        pattern = os.path.join(mount_point + self.CAPTURE_DIR, "*_*.arw")
        existing_files = glob.glob(pattern)
        max_group = 0
        for file in existing_files:
            filename = os.path.basename(file)
            try:
                group_num = int(filename.split('_')[0])
                max_group = max(max_group, group_num)
            except (ValueError, IndexError):
                continue
        return max_group + 1

    # def get_next_group_number(self, mount_point):
    #     if not os.path.isdir(mount_point + self.CAPTURE_DIR):
    #         raise ValueError(f"Directory {mount_point + self.CAPTURE_DIR} does not exist")
    #     pattern = os.path.join(mount_point + self.CAPTURE_DIR, "*_*.arw")
    #     existing_files = glob.glob(pattern)
    #     max_group = 0
    #     for file in existing_files:
    #         filename = os.path.basename(file)
    #         try:
    #             group_num = int(filename.split('_')[0])
    #             max_group = max(max_group, group_num)
    #         except (ValueError, IndexError):
    #             continue
    #     return max_group + 1

    def post(self, request):
        with camera_lock:
            captured_images = []
            try:
                # Stop the streaming script
                if not stop_stream_script():
                    return Response({
                        "success": False,
                        "msg": "Failed to stop live view stream.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                locale.setlocale(locale.LC_ALL, '')
                mount_point = request.data.get('mount_point')
                if not mount_point:
                    return Response({
                        "success": False,
                        "msg": "mount_point is required.",
                        "data": {}
                    }, status=status.HTTP_400_BAD_REQUEST)

                try:
                    MountedDevice.objects.get(path=mount_point)
                except MountedDevice.DoesNotExist:
                    return Response({
                        "success": False,
                        "msg": f"mount_point {mount_point} is not found in the database.",
                        "data": {}
                    }, status=status.HTTP_404_NOT_FOUND)

                self.mount_nfs(mount_point)
                camera = init_camera_with_retries()
                if not camera:
                    return Response({
                        "success": False,
                        "msg": "Failed to initialize camera.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                config = camera.get_config()
                config_data = request.data.get('config', {})
                if config_data:
                    self.set_camera_config(config, config_data)
                    camera.set_config(config)

                self.turn_off_all_lights()

                first_photo = True
                image_count = 1
                group_number = request.data.get('group_number') or request.session.get('group_number')
                if not group_number:
                    group_number = self.get_next_group_number(mount_point)
                group_prefix = f"{group_number:02d}"

                pins = LightPin.objects.all()

                for pin in pins:
                    self.turn_off_all_lights()
                    self.turn_on_light(pin.pin_number)

                    if first_photo:
                        os.system("gphoto2 --set-config /main/capturesettings/focusmode=1")
                    else:
                        os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")

                    image_captured = False
                    retries = 3
                    for attempt in range(retries):
                        try:
                            camera.trigger_capture()
                        except gp.GPhoto2Error as e:
                            logging.warning(f"Capture attempt {attempt + 1} failed for pin {pin.description}: {e}")
                            continue

                        while True:
                            event_type, event_data = camera.wait_for_event(500)
                            if event_type == gp.GP_EVENT_FILE_ADDED:
                                image_filename = f"{group_prefix}_{pin.description}.arw"
                                image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

                                try:
                                    camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                                    camera_file.save(image_filepath)
                                    camera.file_delete(event_data.folder, event_data.name)
                                    if os.path.exists(image_filepath):
                                        captured_images.append(image_filename)
                                        image_captured = True
                                    else:
                                        logging.error(f"Failed to save image: {image_filepath}")
                                except gp.GPhoto2Error as e:
                                    logging.error(f"Failed to save image for pin {pin.description}: {e}")
                                break
                            else:
                                logging.warning("No image event detected, retrying...")
                                continue

                        if image_captured:
                            break

                    if not image_captured:
                        logging.error(f"Failed to capture image for pin {pin.description} after {retries} attempts")

                    if first_photo:
                        os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")
                        first_photo = False

                    image_count += 1
                    self.turn_off_light(pin.pin_number)

                try:
                    camera.exit()
                    logger.info("Camera released after batch capture.")
                except gp.GPhoto2Error as e:
                    logger.error(f"Error releasing camera: {e}")

                if 'group_number' in request.session:
                    del request.session['group_number']

                # Restart the streaming script
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream, but capture succeeded.")

                return Response({
                    "success": True,
                    "msg": "Batch image capture completed and images downloaded.",
                    "data": {"captured_files": captured_images}
                }, status=status.HTTP_200_OK)

            except gp.GPhoto2Error as e:
                logging.error(f"gPhoto2 error: {e}")
                return Response({
                    "success": False,
                    "msg": str(e),
                    "data": {}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            except Exception as e:
                logging.error(f"Unexpected error: {e}")
                return Response({
                    "success": False,
                    "msg": "An unexpected error occurred.",
                    "data": {"error": str(e)}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            finally:
                # Ensure stream is restarted even on error
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream after error.")

@method_decorator(csrf_exempt, name='dispatch')
class CaptureLabelImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    # def get_next_group_number(self, mount_point):
    #     if not os.path.isdir(mount_point + self.CAPTURE_DIR):
    #         raise ValueError(f"Directory {mount_point + self.CAPTURE_DIR} does not exist")
    #     pattern = os.path.join(mount_point + self.CAPTURE_DIR, "*_*.arw")
    #     existing_files = glob.glob(pattern)
    #     max_group = 0
    #     for file in existing_files:
    #         filename = os.path.basename(file)
    #         try:
    #             group_num = int(filename.split('_')[0])
    #             max_group = max(max_group, group_num)
    #         except (ValueError, IndexError):
    #             continue
    #     return max_group + 1
    def get_next_group_number(self, mount_point):
        """Find the highest group number from existing files and increment it."""
        pattern = os.path.join(mount_point + self.CAPTURE_DIR, "*_*.arw")
        existing_files = glob.glob(pattern)
        max_group = 0
        for file in existing_files:
            filename = os.path.basename(file)
            try:
                group_num = int(filename.split('_')[0])
                max_group = max(max_group, group_num)
            except (ValueError, IndexError):
                continue
        return max_group + 1

    def post(self, request):
        with camera_lock:
            try:
                # Stop the streaming script
                if not stop_stream_script():
                    return Response({
                        "success": False,
                        "msg": "Failed to stop live view stream.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                locale.setlocale(locale.LC_ALL, '')
                mount_point = request.data.get('mount_point')
                if not mount_point:
                    return Response({
                        "success": False,
                        "msg": "mount_point is required.",
                        "data": {}
                    }, status=status.HTTP_400_BAD_REQUEST)

                try:
                    MountedDevice.objects.get(path=mount_point)
                except MountedDevice.DoesNotExist:
                    return Response({
                        "success": False,
                        "msg": f"mount_point {mount_point} is not found in the database.",
                        "data": {}
                    }, status=status.HTTP_404_NOT_FOUND)

                self.mount_nfs(mount_point)
                camera = init_camera_with_retries()
                if not camera:
                    return Response({
                        "success": False,
                        "msg": "Failed to initialize camera.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                self.turn_off_all_lights()

                pins = LightPin.objects.filter(description="1-top")
                if pins.exists():
                    pin_number = pins.first().pin_number
                else:
                    return Response({
                        "success": False,
                        "msg": f"pin for 1-top is not found.",
                        "data": {}
                    }, status=status.HTTP_404_NOT_FOUND)

                self.turn_off_all_lights()
                self.turn_on_light(pin_number)
                time.sleep(0.5)

                group_number = self.get_next_group_number(mount_point)
                group_prefix = f"{group_number:02d}"

                image_filename = f"{group_prefix}_label.arw"
                image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

                os.system("gphoto2 --set-config /main/capturesettings/focusmode=1")
                camera.trigger_capture()
                while True:
                    event_type, event_data = camera.wait_for_event(1000)
                    if event_type == gp.GP_EVENT_FILE_ADDED:
                        camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                        camera_file.save(image_filepath)
                        camera.file_delete(event_data.folder, event_data.name)
                        break
                    else:
                        print("No image event detected, retrying...")

                os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")
                try:
                    camera.exit()
                    logger.info("Camera released after label capture.")
                except gp.GPhoto2Error as e:
                    logger.error(f"Error releasing camera: {e}")

                request.session['group_number'] = group_number

                # Restart the streaming script
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream, but capture succeeded.")

                return Response({
                    "success": True,
                    "msg": "Label image captured.",
                    "data": {"group_number": group_number, "image": image_filename}
                }, status=status.HTTP_200_OK)

            except gp.GPhoto2Error as e:
                logging.error(f"gPhoto2 error: {e}")
                return Response({
                    "success": False,
                    "msg": str(e),
                    "data": {}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            except Exception as e:
                logging.error(f"Unexpected error: {e}")
                return Response({
                    "success": False,
                    "msg": "An unexpected error occurred.",
                    "data": {"error": str(e)}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            finally:
                # Ensure stream is restarted even on error
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream after error.")

@method_decorator(csrf_exempt, name='dispatch')
class CaptureSheerImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    def post(self, request):
        with camera_lock:
            try:
                # Stop the streaming script
                if not stop_stream_script():
                    return Response({
                        "success": False,
                        "msg": "Failed to stop live view stream.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                locale.setlocale(locale.LC_ALL, '')
                mount_point = request.data.get('mount_point')
                if not mount_point:
                    return Response({
                        "success": False,
                        "msg": "mount_point is required.",
                        "data": {}
                    }, status=status.HTTP_400_BAD_REQUEST)

                try:
                    device = MountedDevice.objects.get(path=mount_point)
                except MountedDevice.DoesNotExist:
                    return Response({
                        "success": False,
                        "msg": f"mount_point {mount_point} is not found in the database.",
                        "data": {}
                    }, status=status.HTTP_404_NOT_FOUND)

                self.mount_nfs(mount_point)
                camera = init_camera_with_retries()
                if not camera:
                    return Response({
                        "success": False,
                        "msg": "Failed to initialize camera.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                config = camera.get_config()
                config_data = request.data.get('config', {})
                if config_data:
                    self.set_camera_config(config, config_data)
                    camera.set_config(config)

                self.turn_off_all_lights()

                os.system("gphoto2 --set-config /main/capturesettings/focusmode=1")
                camera.trigger_capture()
                while True:
                    event_type, event_data = camera.wait_for_event(1000)
                    if event_type == gp.GP_EVENT_FILE_ADDED:
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        image_filename = f"{timestamp}_Sheer-10.arw"
                        image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)
                        camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                        camera_file.save(image_filepath)
                        camera.file_delete(event_data.folder, event_data.name)
                        break
                    else:
                        print("No image event detected, retrying...")

                os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")
                try:
                    camera.exit()
                    logger.info("Camera released after sheer capture.")
                except gp.GPhoto2Error as e:
                    logger.error(f"Error releasing camera: {e}")

                # Restart the streaming script
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream, but capture succeeded.")

                return Response({
                    "success": True,
                    "msg": "Sheer image capture completed and image downloaded.",
                    "data": {"captured_file": image_filename}
                }, status=status.HTTP_200_OK)

            except gp.GPhoto2Error as e:
                logging.error(f"gPhoto2 error: {e}")
                return Response({
                    "success": False,
                    "msg": str(e),
                    "data": {}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            except Exception as e:
                logging.error(f"Unexpected error: {e}")
                return Response({
                    "success": False,
                    "msg": "An unexpected error occurred.",
                    "data": {"error": str(e)}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            finally:
                # Ensure stream is restarted even on error
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream after error.")

@method_decorator(csrf_exempt, name='dispatch')
class ExecuteCameraCommandsView(APIView):
    def post(self, request):
        with camera_lock:
            try:
                # Stop the streaming script
                if not stop_stream_script():
                    return Response({
                        "success": False,
                        "msg": "Failed to stop live view stream.",
                        "data": {}
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

                logging.info("Executing gphoto2 camera commands")
                commands = [
                    ["gphoto2", "--set-config", "/main/actions/autofocus=1"],
                    ["gphoto2", "--set-config", "/main/other/d2c1=1"],
                    ["gphoto2", "--set-config", "/main/actions/autofocus=0"]
                ]
                for cmd in commands:
                    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                    logging.info(f"Executed command: {' '.join(cmd)}, Output: {result.stdout}")

                # Restart the streaming script
                if not start_stream_script():
                    logger.warning("Failed to restart live view stream, but command execution succeeded.")

                return Response({
                    "success": True,
                    "msg": "Camera commands executed successfully.",
                    "data": {}
                }, status=status.HTTP_200_OK)
            except subprocess.CalledProcessError as e:
                logging.error(f"Error executing gphoto2 command: {e.stderr}")
                return Response({
                    "success": False,
                    "msg": f"Failed to execute camera commands: {e.stderr}",
                    "data": {}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            except Exception as e:
                logging.error(f"Unexpected error: {e}")
                return Response({
                    "success": False,
                    "msg": "An unexpected error occurred.",
                    "data": {"error": str(e)}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


