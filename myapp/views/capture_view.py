# myapp/views/capture_image_view.py

import locale
import logging
import gphoto2 as gp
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

# --- Stream Script Control ---
PID_FILE = "/tmp/live_view.pid"
STREAM_SCRIPT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "liveview.py")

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
        logger.info("PID file not found, searching for liveview.py process...")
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

class CaptureImageView(APIView):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    def post(self, request):
        try:
            # Set locale and configure logging
            locale.setlocale(locale.LC_ALL, '')
            logging.basicConfig(
                format='%(levelname)s: %(name)s: %(message)s', level=logging.WARNING)
            gp.check_result(gp.use_python_logging())
            self.turn_off_all_lights()
            # Get mount_point from user input and check if it exists in the database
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
            
            # Get the image suffix from request data
            image_suffix = request.data.get('description')
            if not image_suffix:
                return Response({
                    "success": False,
                    "msg": "image_suffix is required.",
                    "data": {}
                }, status=status.HTTP_400_BAD_REQUEST)

            # Check if the image_suffix exists in the LightPin table
            #try:
                #light_pin = LightPin.objects.get(description=image_suffix)
                #serializer = LightPinSerializer(light_pin)
                #return Response({"success": True, "data": serializer.data}, status=status.HTTP_200_OK)
            #except LightPin.DoesNotExist:
                #return Response({
                    #"success": False,
                    #"msg": f"image_suffix {image_suffix} is not found in the LightPin table.",
                    #"data": {}
                #}, status=status.HTTP_404_NOT_FOUND)
            self.turn_on_light_by_description(image_suffix)
            # Ensure the NFS share is mounted
            self.mount_nfs(mount_point)

            # Initialize the camera
            camera = gp.Camera()
            camera.init()

            # Optionally set camera configurations from request data
            config_data = request.data.get('config', {})
            if config_data:
                config = camera.get_config()
                self.set_camera_config(config, config_data)
                camera.set_config(config)

            # Determine the next image number and prepare the filename
            current_image_number = self.get_next_image_number(mount_point)
    
            image_filename = f"image{current_image_number}_{image_suffix}.arw"
            self.CAPTURE_DIR = '/capture'
            image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)
            

            # Capture the image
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

            # Release the camera
            camera.exit()
            self.turn_off_all_lights()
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
        
    def turn_off_all_lights(self):
        """Turn off all lights."""
        try:
            pins = LightPin.objects.all()
            for pin in pins:
                self.turn_off_light(pin.pin_number)
            logging.info("All lights turned off.")
        except Exception as e:
            logging.error(f"Error turning off all lights: {e}")

    def mount_nfs(self, mount_point):
        """Ensure the NFS share is mounted."""
        if not os.path.ismount(mount_point):
            try:
                subprocess.run(["sudo", "mount", "-t", "nfs", f"{self.NAS_IP}:{self.NFS_SHARE}", mount_point], check=True)
                logging.info(f"NFS share {mount_point} mounted successfully.")
            except subprocess.CalledProcessError as e:
                logging.error(f"Failed to mount NFS share: {e}")
                raise

    def get_next_image_number(self, mount_point):
        """Determine the next image number by checking existing files."""
        self.CAPTURE_DIR = 'capture'
        capture_dir = os.path.join(mount_point, self.CAPTURE_DIR)
        #return capture_dir
        try:
            # Ensure the capture directory exists
            if not os.path.exists(capture_dir):
                os.makedirs(capture_dir)
        
            # List all image files in the directory
            files = [f for f in os.listdir(capture_dir) if f.startswith('image') and f.endswith('.arw')]
            # Extract numbers from the filenames
            numbers = []
            for f in files:
                try:
                    num = int(f.split('_')[0][5:])
                    numbers.append(num)
                except ValueError:
                    # Skip files that don't match the expected format
                    continue
        
            # Determine the next image number
            next_image_number = max(numbers) + 1 if numbers else 30
            return next_image_number
        except Exception as e:
            logging.error(f"Error determining next image number: {e}")
            return str(e)

    def set_camera_config(self, config, config_data):
        """Sets the camera configuration parameters from the provided data."""
        for key, value in config_data.items():
            try:
                child = config.get_child_by_name(key)
                child.set_value(value)
                logging.info(f"Set {key} to {value}")
            except gp.GPhoto2Error as e:
                logging.error(f"Error setting {key} to {value}: {e}")
    def turn_on_light_by_description(self, description):
        """Turn on a light based on the description provided in the LightPin table."""
        try:
            light_pin = LightPin.objects.get(description=description)
            self.turn_on_light(light_pin.pin_number)
            logging.info(f"Light with description '{description}' turned on.")
        except LightPin.DoesNotExist:
            logging.error(f"No light found with description '{description}'.")
        except Exception as e:
            logging.error(f"Error turning on light with description '{description}': {e}")

@method_decorator(csrf_exempt, name='dispatch')  # Disable CSRF for this API
class CaptureBatchImageView(APIView):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    # def post(self, request):
    #     try:
    #         # Set locale and configure logging
    #         locale.setlocale(locale.LC_ALL, '')
    #         logging.basicConfig(
    #             format='%(levelname)s: %(name)s: %(message)s', level=logging.WARNING)
    #         gp.check_result(gp.use_python_logging())

    #         # Get mount_point from user input and check if it exists in the database
    #         mount_point = request.data.get('mount_point')
    #         if not mount_point:
    #             return Response({
    #                 "success": False,
    #                 "msg": "mount_point is required.",
    #                 "data": {}
    #             }, status=status.HTTP_400_BAD_REQUEST)

    #         try:
    #             device = MountedDevice.objects.get(path=mount_point)
    #         except MountedDevice.DoesNotExist:
    #             return Response({
    #                 "success": False,
    #                 "msg": f"mount_point {mount_point} is not found in the database.",
    #                 "data": {}
    #             }, status=status.HTTP_404_NOT_FOUND)

    #         # Ensure the NFS share is mounted
    #         self.mount_nfs(mount_point)

    #         # Initialize the camera
    #         camera = gp.Camera()
    #         camera.init()

    #         # Optionally set camera configurations from request data
    #         config_data = request.data.get('config', {})
    #         if config_data:
    #             config = camera.get_config()
    #             self.set_camera_config(config, config_data)
    #             camera.set_config(config)

    #         # Turn off all lights before starting the capture process
    #         self.turn_off_all_lights()

    #         # Get the next image number
    #         current_image_number = self.get_next_image_number(mount_point)

    #         # Retrieve all light pins and capture images
    #         pins = LightPin.objects.all()
    #         for pin in pins:

    #             # Ensure all lights are off before turning on the next light
    #             self.turn_off_all_lights()
    #             time.sleep(0.5)  # Add delay to ensure lights are off

    #             # Turn on the light for the current pin
    #             self.turn_on_light(pin.pin_number)
    #             time.sleep(0.5)  # Add delay to ensure the light is on
    #             self.CAPTURE_DIR = '/capture'
    #             # Prepare the filename for the image
    #             image_filename = f"image{current_image_number}_{pin.description}.arw"
    #             image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

    #             # Capture the image
    #             camera.trigger_capture()
                

    #             while True:
    #                 event_type, event_data = camera.wait_for_event(10000)
    #                 if event_type == gp.GP_EVENT_FILE_ADDED:
                        
    #                     camera_file_path = event_data
                        
    #                     camera_file = camera.file_get(camera_file_path.folder, camera_file_path.name, gp.GP_FILE_TYPE_NORMAL)
    #                     #return Response({"success": False,"msg": "asd","data": image_filepath}, status=status.HTTP_400_BAD_REQUEST)
    #                     camera_file.save(image_filepath)
    #                     logging.info(f"Captured {image_filename}")
                        
    #                     break
    #                 else:
    #                     logging.warning(f"No file added event detected, retrying...")

    #             # Turn off the light after capturing the image
    #             self.turn_off_light(pin.pin_number)

    #         # Release the camera
    #         camera.exit()

    #         return Response({
    #             "success": True,
    #             "msg": "Batch image capture completed.",
    #             "data": {
    #                 "image_number": current_image_number
    #             }
    #         }, status=status.HTTP_200_OK)

    #     except gp.GPhoto2Error as e:
    #         logging.error(f"gPhoto2 error: {e}")
    #         return Response({
    #             "success": False,
    #             "msg": str(e),
    #             "data": {}
    #         }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    #     except Exception as e:
    #         logging.error(f"Unexpected error: {e}")
    #         return Response({
    #             "success": False,
    #             "msg": "An unexpected error occurred.",
    #             "data": {"error": str(e)}
    #         }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def post(self, request):
        try:
            # Set locale and configure logging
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

            # Ensure the NFS share is mounted
            self.mount_nfs(mount_point)

            # Initialize the camera
            camera = gp.Camera()
            camera.init()

            # Set camera to save images on the memory card
            config = camera.get_config()
            # capture_target = config.get_child_by_name("capturetarget")
            # capture_target.set_value("card+sdram")  # Ensure images are saved on the camera
            # camera.set_config(config)

            # Optionally set additional configurations from request data
            config_data = request.data.get('config', {})
            if config_data:
                self.set_camera_config(config, config_data)
                camera.set_config(config)

            # Turn off all lights before starting the capture process
            self.turn_off_all_lights()

            captured_images = []  # Store captured image metadata
            first_photo = True
            image_count = 1
            # Retrieve all light pins and capture images
            pins = LightPin.objects.all()
            for pin in pins:
                # Ensure all lights are off before turning on the next light
                self.turn_off_all_lights()
                # time.sleep(0.5)  # Add delay to ensure lights are off

                # Turn on the light for the current pin
                self.turn_on_light(pin.pin_number)
                # time.sleep(0.5)   # Add delay to ensure the light is on
                if first_photo:
                    os.system("gphoto2 --set-config /main/capturesettings/focusmode=1")  # Enable AF
                else:
                    os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")  # Disable AF (Use MF)
                # Capture the image
                camera.trigger_capture()
                # time.sleep(1)
                # Wait for the event to confirm capture
                while True:
                    event_type, event_data = camera.wait_for_event(1000)
                    if event_type == gp.GP_EVENT_FILE_ADDED:
                        # captured_images.append(event_data)
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        image_filename = f"{timestamp}_{image_count}.arw"
                        image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

                        # Retrieve and save image
                        camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                        camera_file.save(image_filepath)
                        camera.file_delete(event_data.folder, event_data.name)
                        # logging.info(f"Captured image stored on camera: {event_data.folder}/{event_data.name}")
                        break
                    else:
                        print("No image event detected, retrying...") 
                        # logging.warning(f"No file added event detected, retrying...")

                if first_photo:
                    os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")  # Switch to MF
                    first_photo = False
                
                image_count += 1
                # Turn off the light after capturing the image
                self.turn_off_light(pin.pin_number)
            """
            for image in captured_images:
                try:
                    # Define save path
                    image_filename = os.path.basename(image.name)
                    image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

                    # Retrieve and save image
                    camera_file = camera.file_get(image.folder, image.name, gp.GP_FILE_TYPE_NORMAL)
                    camera_file.save(image_filepath)
                    # logging.info(f"Downloaded {image_filename} to {image_filepath}")

                    # # Delete the file from the camera after saving (optional)
                    # camera.file_delete(image.folder, image.name)

                except Exception as e:
                    logging.error(f"Error downloading {image.name}: {e}")
"""
            # Release the camera
            camera.exit()

            return Response({
                "success": True,
                "msg": "Batch image capture completed and images downloaded.",
                "data": {"captured_files": [img.name for img in captured_images]}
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

    def turn_on_light(self, pin_number):
        """Turn on the light for the given pin number."""
        try:
            subprocess.run(["pinctrl", "set", str(pin_number), "op", "dl"])
            logging.info(f"Light on pin {pin_number} turned on.")
        except Exception as e:
            logging.error(f"Error turning on light for pin {pin_number}: {e}")

    def turn_off_light(self, pin_number):
        """Turn off the light for the given pin number."""
        try:
            subprocess.run(["pinctrl", "set", str(pin_number), "op", "dh"])
            logging.info(f"Light on pin {pin_number} turned off.")
        except Exception as e:
            logging.error(f"Error turning off light for pin {pin_number}: {e}")

    def turn_off_all_lights(self):
        """Turn off all lights."""
        try:
            pins = LightPin.objects.all()
            for pin in pins:
                self.turn_off_light(pin.pin_number)
            logging.info("All lights turned off.")
        except Exception as e:
            logging.error(f"Error turning off all lights: {e}")

    def mount_nfs(self, mount_point):
        """Ensure the NFS share is mounted."""
        if not os.path.ismount(mount_point):
            try:
                subprocess.run(["sudo", "mount", "-t", "nfs", f"{self.NAS_IP}:{self.NFS_SHARE}", mount_point], check=True)
                logging.info(f"NFS share {mount_point} mounted successfully.")
            except subprocess.CalledProcessError as e:
                logging.error(f"Failed to mount NFS share: {e}")
                raise

    def get_next_image_number(self, mount_point):
        """Determine the next image number by checking existing files."""
        self.CAPTURE_DIR = 'capture'
        capture_dir = os.path.join(mount_point, self.CAPTURE_DIR)
        try:
            # Ensure the capture directory exists
            if not os.path.exists(capture_dir):
                os.makedirs(capture_dir)

            # List all image files in the directory
            files = [f for f in os.listdir(capture_dir) if f.startswith('image') and f.endswith('.arw')]
            # Extract numbers from the filenames
            numbers = []
            for f in files:
                try:
                    num = int(f.split('_')[0][5:])
                    numbers.append(num)
                except ValueError:
                    # Skip files that don't match the expected format
                    continue

            # Determine the next image number
            next_image_number = max(numbers) + 1 if numbers else 30
            return next_image_number
        except Exception as e:
            logging.error(f"Error determining next image number: {e}")
            return str(e)
