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
from myapp.models import MountedDevice, LightPin
import time
from myapp.serializers import LightPinSerializer
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import sys
from datetime import datetime
import glob
import threading
import signal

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
        except Exception as e:
            logging.error(f"Error turning on light for pin {pin_number}: {e}")

    def turn_off_light(self, pin_number):
        try:
            subprocess.run(["pinctrl", "set", str(pin_number), "op", "dh"])
            logging.info(f"Light on pin {pin_number} turned off.")
        except Exception as e:
            logging.error(f"Error turning off light for pin {pin_number}: {e}")

    def turn_off_all_lights(self):
        try:
            pins = LightPin.objects.all()
            for pin in pins:
                self.turn_off_light(pin.pin_number)
            logging.info("All lights turned off.")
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

# Commented out previous LiveViewView implementation
"""
@method_decorator(csrf_exempt, name='dispatch')
class LiveViewView(APIView):
    def __init__(self):
        super().__init__()
        self.camera = None

    def get(self, request):
        global live_view_active
        with camera_lock:
            try:
                locale.setlocale(locale.LC_ALL, '')
                logging.basicConfig(
                    format='%(levelname)s: %(name)s: %(message)s', level=logging.DEBUG)
                gp.check_result(gp.use_python_logging())
                self.camera = gp.Camera()
                gp.check_result(gp.gp_camera_init(self.camera))
                logging.debug("Camera initialized successfully.")

                config = gp.check_result(gp.gp_camera_get_config(self.camera))
                OK, image_format = gp.gp_widget_get_child_by_name(config, 'imageformat')
                if OK >= gp.GP_OK:
                    value = gp.check_result(gp.gp_widget_get_value(image_format))
                    if 'raw' in value.lower():
                        logging.error("Cannot preview raw images")
                        self.camera.exit()
                        return Response({'error': 'Cannot preview raw images'}, status=status.HTTP_400_BAD_REQUEST)
                OK, capture_size_class = gp.gp_widget_get_child_by_name(config, 'capturesizeclass')
                if OK >= gp.GP_OK:
                    value = gp.check_result(gp.gp_widget_get_choice(capture_size_class, 2))
                    gp.check_result(gp.gp_widget_set_value(capture_size_class, value))
                    gp.check_result(gp.gp_camera_set_config(self.camera, config))

                live_view_active = True

                def generate():
                    global live_view_active
                    try:
                        while live_view_active:
                            start_time = time.time()
                            try:
                                camera_file = gp.check_result(gp.gp_camera_capture_preview(self.camera))
                                file_data = gp.check_result(gp.gp_file_get_data_and_size(camera_file))
                                yield (b'--frame\r\n'
                                       b'Content-Type: image/jpeg\r\n\r\n' + file_data + b'\r\n\r\n')
                                logging.debug(f"Frame generated in {time.time() - start_time:.3f} seconds")
                            except gp.GPhoto2Error as e:
                                logging.error(f"Error capturing live view frame: {e}")
                                yield (b'--frame\r\n'
                                       b'Content-Type: text/plain\r\n\r\n' + bytes(str(e), 'utf-8') + b'\r\n\r\n')
                    finally:
                        if self.camera:
                            gp.check_result(gp.gp_camera_exit(self.camera))
                            self.camera = None
                            live_view_active = False
                            logging.debug("Camera released.")

                response = StreamingHttpResponse(generate(), content_type="multipart/x-mixed-replace; boundary=frame")
                response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
                response['Pragma'] = 'no-cache'
                response['Expires'] = '0'
                response['Transfer-Encoding'] = 'chunked'
                return response
            except gp.GPhoto2Error as e:
                logging.error(f"gPhoto2 error: {e}")
                if self.camera:
                    self.camera.exit()
                    self.camera = None
                live_view_active = False
                return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            except Exception as e:
                logging.error(f"Unexpected error: {e}")
                if self.camera:
                    self.camera.exit()
                    self.camera = None
                live_view_active = False
                return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
"""
"""
@method_decorator(csrf_exempt, name='dispatch')
class LiveViewView(APIView):
    # Class variables to persist across requests
    camera = None
    httpd = None
    http_thread = None
    capture_thread = None

    def get_ip_address(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.1)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            logger.warning("Could not determine local IP address, using 127.0.0.1")
            return "127.0.0.1"

    class MJPGHandler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            global latest_frame_bytes, live_view_active
            parsed_path = urlparse(self.path)

            if parsed_path.path == '/api/v1/live-view/':
                self.send_response(200)
                self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=--jpgboundary')
                self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, pre-check=0, post-check=0, max-age=0')
                self.send_header('Connection', 'close')
                self.send_header('Pragma', 'no-cache')
                self.end_headers()
                try:
                    while live_view_active and not shutdown_event.is_set():
                        with frame_lock:
                            frame_to_send = latest_frame_bytes

                        if frame_to_send:
                            self.wfile.write(b"--jpgboundary\r\n")
                            self.send_header('Content-Type', 'image/jpeg')
                            self.send_header('Content-Length', str(len(frame_to_send)))
                            self.end_headers()
                            self.wfile.write(frame_to_send)
                            self.wfile.write(b'\r\n')
                            self.wfile.flush()
                        else:
                            time.sleep(0.01)

                        if self.wfile.closed:
                            break

                except (BrokenPipeError, ConnectionResetError):
                    logger.info(f"Client {self.client_address} disconnected.")
                except Exception as e:
                    logger.error(f"Error in MJPEG stream handler: {e}", exc_info=True)
                finally:
                    logger.info(f"MJPEG stream ended for client {self.client_address}.")

            else:
                self.send_error(404, "File not found")

    def init_camera(self):
        global camera
        with camera_lock:
            while not shutdown_event.is_set():
                try:
                    logger.info("Attempting to initialize camera...")
                    camera_list = list(gp.Camera.autodetect())
                    if not camera_list:
                        logger.warning(f"No camera detected. Retrying in {CAMERA_INIT_RETRY_DELAY}s...")
                        time.sleep(CAMERA_INIT_RETRY_DELAY)
                        continue

                    port = camera_list[0][1]
                    addr = camera_list[0][0]
                    logger.info(f"Found camera: {addr} on port {port}")

                    camera = gp.Camera()
                    port_info_list = gp.PortInfoList()
                    port_info_list.load()
                    idx = port_info_list.lookup_path(port)
                    camera.set_port_info(port_info_list[idx])
                    camera.init()
                    logger.info("Camera initialized successfully.")
                    return True
                except gp.GPhoto2Error as ex:
                    logger.error(f"GPhoto2Error during camera init: [{ex.code}] {ex.string}. Retrying in {CAMERA_INIT_RETRY_DELAY}s...")
                    if camera:
                        try:
                            camera.exit()
                        except gp.GPhoto2Error:
                            pass
                        camera = None
                    time.sleep(CAMERA_INIT_RETRY_DELAY)
                except Exception as e:
                    logger.error(f"Unexpected error during camera init: {e}. Retrying in {CAMERA_INIT_RETRY_DELAY}s...", exc_info=True)
                    if camera:
                        try:
                            camera.exit()
                        except gp.GPhoto2Error:
                            pass
                        camera = None
                    time.sleep(CAMERA_INIT_RETRY_DELAY)
            return False

    def capture_and_process_one_frame(self):
        global camera
        with camera_lock:
            if not camera:
                logger.warning("Camera not available for frame capture.")
                return None

            try:
                file_path = camera.capture_preview()
                camera_file = file_path
                file_data = camera_file.get_data_and_size()
                img_bytes_raw = bytes(file_data)

                img = Image.open(BytesIO(img_bytes_raw))
                if img.size != (WIDTH, HEIGHT) or img.format != 'JPEG':
                    img = img.convert('RGB')
                    img = img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
                    byte_io = BytesIO()
                    img.save(byte_io, format='JPEG', quality=JPEG_QUALITY)
                    return byte_io.getvalue()
                else:
                    return img_bytes_raw

            except gp.GPhoto2Error as ex:
                logger.error(f"GPhoto2Error capturing frame: [{ex.code}] {ex.string}")
                if ex.code in [gp.GP_ERROR_IO, gp.GP_ERROR_CAMERA_ERROR, gp.GP_ERROR_CORRUPTED_DATA, gp.GP_ERROR_TIMEOUT]:
                    logger.error("Serious camera error. Attempting to re-initialize camera.")
                    if camera:
                        try:
                            camera.exit()
                        except gp.GPhoto2Error:
                            pass
                        camera = None
                    self.init_camera()
                return None
            except Exception as ex:
                logger.error(f"Unexpected error processing frame: {ex}", exc_info=True)
                return None

    def capture_frames_continuously(self):
        global latest_frame_bytes, camera
        while not camera and not shutdown_event.is_set():
            logger.info("Waiting for camera to be initialized...")
            time.sleep(1)
        if shutdown_event.is_set():
            return

        logger.info("Starting continuous frame capture.")
        last_capture_time = time.monotonic()

        while live_view_active and not shutdown_event.is_set():
            if not camera:
                logger.warning("Camera not initialized. Attempting re-initialization...")
                if not self.init_camera():
                    time.sleep(CAMERA_INIT_RETRY_DELAY)
                    continue

            jpeg_frame_data = self.capture_and_process_one_frame()

            if jpeg_frame_data:
                with frame_lock:
                    latest_frame_bytes = jpeg_frame_data
                logger.info(f"Frame captured in {time.monotonic() - last_capture_time:.3f}s")
            else:
                time.sleep(FRAME_CAPTURE_RETRY_DELAY)

            current_time = time.monotonic()
            elapsed_time = current_time - last_capture_time
            wait_time = (1.0 / FPS) - elapsed_time
            if wait_time > 0:
                time.sleep(wait_time)
            last_capture_time = time.monotonic()

        logger.info("Frame capture thread stopped.")

    def start_http_server(self):
        global httpd
        class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
            daemon_threads = True
            allow_reuse_address = True

        server_address = ('', HTTP_PORT)
        httpd = ThreadingTCPServer(server_address, self.MJPGHandler)
        ip_address = self.get_ip_address()
        logger.info(f"Serving MJPEG stream at http://{ip_address}:{HTTP_PORT}/api/v1/live-view/")

        try:
            httpd.serve_forever()
        except Exception as e:
            if not shutdown_event.is_set():
                logger.error(f"HTTP server error: {e}", exc_info=True)
        finally:
            logger.info("HTTP server has shut down.")

    def get(self, request):
        global live_view_active, camera
        with camera_lock:
            try:
                if not live_view_active:
                    live_view_active = True
                    if not camera:
                        if not self.init_camera():
                            return Response({'error': 'Failed to initialize camera'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                    if not self.http_thread or not self.http_thread.is_alive():
                        self.http_thread = threading.Thread(target=self.start_http_server, name="HTTPServerThread", daemon=True)
                        self.http_thread.start()
                    if not self.capture_thread or not self.capture_thread.is_alive():
                        self.capture_thread = threading.Thread(target=self.capture_frames_continuously, name="FrameCaptureThread", daemon=True)
                        self.capture_thread.start()
                    return Response({'success': True, 'msg': 'Live view started'}, status=status.HTTP_200_OK)
                else:
                    return Response({'success': True, 'msg': 'Live view already running'}, status=status.HTTP_200_OK)
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                live_view_active = False
                return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def finalize(self):
        global camera, httpd, live_view_active
        shutdown_event.set()
        if self.capture_thread and self.capture_thread.is_alive():
            logger.info("Waiting for frame capture thread to finish...")
            self.capture_thread.join(timeout=5)
        if httpd:
            logger.info("Shutting down HTTP server...")
            httpd.shutdown()
            httpd.server_close()
            httpd = None
        if self.http_thread and self.http_thread.is_alive():
            logger.info("Waiting for HTTP server thread to finish...")
            self.http_thread.join(timeout=5)
        if camera:
            logger.info("Releasing camera...")
            try:
                camera.exit()
            except gp.GPhoto2Error:
                pass
            camera = None
        live_view_active = False
        logger.info("Live view resources cleaned up.")

@method_decorator(csrf_exempt, name='dispatch')
class StopLiveViewView(APIView):
    def post(self, request):
        global live_view_active
        with camera_lock:
            try:
                live_view_active = False
                LiveViewView().finalize()
                return Response({
                    "success": True,
                    "msg": "Live view stopped.",
                    "data": {}
                }, status=status.HTTP_200_OK)
            except Exception as e:
                logger.error(f"Error stopping live view: {e}")
                return Response({
                    "success": False,
                    "msg": "An unexpected error occurred.",
                    "data": {"error": str(e)}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
"""
# @method_decorator(csrf_exempt, name='dispatch')
# class HLSLiveViewView(APIView):
#     """Manage GStreamer HLS live view streaming."""
#     def post(self, request):
#         try:
#             logging.info("Starting GStreamer HLS live view")
#             # Ensure /tmp/hls exists
#             hls_dir = "/tmp/hls"
#             os.makedirs(hls_dir, exist_ok=True)
            
#             # Start the GStreamer HLS script
#             cmd = ["python3", os.path.join(os.path.dirname(__file__), "gstreamer_hls.py")]
#             process = subprocess.Popen(
#                 cmd,
#                 stdout=subprocess.PIPE,
#                 stderr=subprocess.PIPE,
#                 text=True,
#                 preexec_fn=os.setsid
#             )
#             request.session['hls_pid'] = os.getpgid(process.pid)
            
#             # Wait briefly to check if the process started and created the playlist
#             time.sleep(2)
#             playlist_path = os.path.join(hls_dir, "playlist.m3u8")
#             if process.poll() is not None or not os.path.exists(playlist_path):
#                 error_output = process.stderr.read() if process.stderr else "Unknown error"
#                 logging.error(f"GStreamer process failed: {error_output}")
#                 return Response({
#                     "success": False,
#                     "msg": f"Failed to start live view: {error_output}",
#                     "data": {}
#                 }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

#             # Return the HLS playlist URL
#             hls_url = "http://192.168.1.211:8080/playlist.m3u8"
#             return Response({
#                 "success": True,
#                 "msg": "HLS live view started successfully.",
#                 "data": {"hls_url": hls_url}
#             }, status=status.HTTP_200_OK)

#         except Exception as e:
#             logging.error(f"Unexpected error: {e}")
#             return Response({
#                 "success": False,
#                 "msg": "An unexpected error occurred.",
#                 "data": {"error": str(e)}
#             }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

#     def delete(self, request):
#         try:
#             pid = request.session.get('hls_pid')
#             if not pid:
#                 return Response({
#                     "success": False,
#                     "msg": "No HLS live view process found.",
#                     "data": {}
#                 }, status=status.HTTP_400_BAD_REQUEST)

#             # Terminate the process group
#             os.killpg(pid, signal.SIGTERM)
#             logging.info(f"GStreamer HLS process {pid} terminated")
#             if 'hls_pid' in request.session:
#                 del request.session['hls_pid']

#             # Clean up /tmp/hls
#             hls_dir = "/tmp/hls"
#             for file in glob.glob(os.path.join(hls_dir, "*")):
#                 os.remove(file)

#             return Response({
#                 "success": True,
#                 "msg": "HLS live view stopped successfully.",
#                 "data": {}
#             }, status=status.HTTP_200_OK)

#         except Exception as e:
#             logging.error(f"Unexpected error: {e}")
#             return Response({
#                 "success": False,
#                 "msg": "An unexpected error occurred.",
#                 "data": {"error": str(e)}
#             }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)



# @method_decorator(csrf_exempt, name='dispatch')
# class GStreamerLiveViewView(APIView):
#     """Start and manage GStreamer live view streaming."""
#     def post(self, request):
#         try:
#             logging.info("Starting GStreamer live view")
#             live_view_dir = os.path.join(settings.STATIC_ROOT, 'live_view')
#             if not os.path.exists(live_view_dir):
#                 os.makedirs(live_view_dir)
            
#             playlist_path = os.path.join(live_view_dir, 'playlist.m3u8')
#             segment_path = os.path.join(live_view_dir, 'segment%d.ts')
#             live_view_url = f"{settings.STATIC_URL}live_view/playlist.m3u8"

#             cmd = [
#                 "gst-launch-1.0",
#                 "v4l2src", "device=/dev/video0",
#                 "!", "video/x-raw,width=640,height=480,framerate=30/1",
#                 "!", "videoconvert",
#                 "!", "x264enc", "tune=zerolatency", "bitrate=1000", "speed-preset=ultrafast",
#                 "!", "h264parse",
#                 "!", "hlssink2", f"location={segment_path}", f"playlist-location={playlist_path}", "target-duration=2"
#             ]
#             process = subprocess.Popen(
#                 cmd,
#                 stdout=subprocess.PIPE,
#                 stderr=subprocess.PIPE,
#                 text=True,
#                 preexec_fn=os.setsid
#             )
#             request.session['live_view_pid'] = os.getpgid(process.pid)

#             time.sleep(1)
#             if process.poll() is not None:
#                 error_output = process.stderr.read() if process.stderr else "Unknown error"
#                 logging.error(f"GStreamer process failed: {error_output}")
#                 return Response({
#                     "success": False,
#                     "msg": f"Failed to start live view: {error_output}",
#                     "data": {}
#                 }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

#             return Response({
#                 "success": True,
#                 "msg": "Live view started successfully.",
#                 "data": {"live_view_url": live_view_url}
#             }, status=status.HTTP_200_OK)

#         except Exception as e:
#             logging.error(f"Unexpected error: {e}")
#             return Response({
#                 "success": False,
#                 "msg": "An unexpected error occurred.",
#                 "data": {"error": str(e)}
#             }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

#     def delete(self, request):
#         try:
#             pid = request.session.get('live_view_pid')
#             if not pid:
#                 return Response({
#                     "success": False,
#                     "msg": "No live view process found.",
#                     "data": {}
#                 }, status=status.HTTP_400_BAD_REQUEST)

#             os.killpg(pid, signal.SIGTERM)
#             logging.info(f"GStreamer process {pid} terminated")
#             if 'live_view_pid' in request.session:
#                 del request.session['live_view_pid']

#             return Response({
#                 "success": True,
#                 "msg": "Live view stopped successfully.",
#                 "data": {}
#             }, status=status.HTTP_200_OK)

#         except Exception as e:
#             logging.error(f"Unexpected error: {e}")
#             return Response({
#                 "success": False,
#                 "msg": "An unexpected error occurred.",
#                 "data": {"error": str(e)}
#             }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
