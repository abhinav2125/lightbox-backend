import locale
import logging
import gphoto2 as gp
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import subprocess
import os
from myapp.models import MountedDevice, LightPin
import time
from myapp.serializers import LightPinSerializer
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import sys
from datetime import datetime
import glob
import signal
from django.conf import settings

class LightAndNfsMixin:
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

    def get_next_group_number(self, mount_point):
        """Find the highest group number from existing files and increment it."""
        if not os.path.isdir(mount_point + self.CAPTURE_DIR):
            raise ValueError(f"Directory {mount_point + self.CAPTURE_DIR} does not exist")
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
        captured_images = []
        try:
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
            camera = gp.Camera()
            camera.init()

            config = camera.get_config()
            config_data = request.data.get('config', {})
            if config_data:
                self.set_camera_config(config, config_data)
                camera.set_config(config)

            self.turn_off_all_lights()

            first_photo = True
            image_count = 1
            # Use group number from request or session, fall back to generating new
            group_number = request.data.get('group_number') or request.session.get('group_number')
            if not group_number:
                group_number = self.get_next_group_number(mount_point)
            group_prefix = f"{group_number:02d}"

            pins = LightPin.objects.all()

            for pin in pins:
                self.turn_off_all_lights()
                self.turn_on_light(pin.pin_number)

                if first_photo:
                    os.system("gphoto2 --set-config /main/capturesettings/focusmode=1")  # Switch to AF
                else:
                    os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")  # Switch to MF
                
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

            camera.exit()

            # Clear session group number to prevent reuse
            if 'group_number' in request.session:
                del request.session['group_number']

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


@method_decorator(csrf_exempt, name='dispatch')  # Disable CSRF for this API
class CaptureLabelImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    def get_next_group_number(self, mount_point):
        """Find the highest group number from existing files and increment it."""
        if not os.path.isdir(mount_point + self.CAPTURE_DIR):
            raise ValueError(f"Directory {mount_point + self.CAPTURE_DIR} does not exist")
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

        
        try:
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
            camera = gp.Camera()
            camera.init()

            
            # Turn off all lights before starting the capture process
            self.turn_off_all_lights()
            
            pins = LightPin.objects.filter(description="1-top")
            if pins.exists():
                pin_number = pins.first().pin_number  # Get the pin_number of the first match
            else:
                return Response({
                    "success": False,
                    "msg": f"pin for 1-top is not found.",
                    "data": {}
                }, status=status.HTTP_404_NOT_FOUND)

            self.turn_off_all_lights()
            self.turn_on_light(pin_number)
            time.sleep(0.5)
            # Generate group number
            group_number = self.get_next_group_number(mount_point)
            group_prefix = f"{group_number:02d}"
            
            image_filename = f"{group_prefix}_label.arw"
            image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

            # Capture label image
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
            # self.turn_off_light(pin_number)
            camera.exit()

            # Store group number in session or return it
            request.session['group_number'] = group_number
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


@method_decorator(csrf_exempt, name='dispatch')  # Disable CSRF for this API
class CaptureSheerImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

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

            # Optionally set additional configurations from request data
            config_data = request.data.get('config', {})
            if config_data:
                self.set_camera_config(config, config_data)
                camera.set_config(config)

            # Turn off all lights before starting the capture process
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
            camera.exit()

            return Response({
                "success": True,
                "msg": "Label image capture completed and image downloaded.",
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

@method_decorator(csrf_exempt, name='dispatch')
class ExecuteCameraCommandsView(APIView):
    """Execute specific gphoto2 commands to control camera settings."""
    def post(self, request):
        try:
            # Log the start of the command execution
            logging.info("Executing gphoto2 camera commands")

            # Execute the gphoto2 commands in sequence
            commands = [
                ["gphoto2", "--set-config", "/main/actions/autofocus=1"],
                ["gphoto2", "--set-config", "/main/other/d2c1=1"],
                ["gphoto2", "--set-config", "/main/actions/autofocus=0"]
            ]

            for cmd in commands:
                result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                logging.info(f"Executed command: {' '.join(cmd)}, Output: {result.stdout}")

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

@method_decorator(csrf_exempt, name='dispatch')
class LiveViewCameraView(APIView):
    """Start and manage the camera live view using gphoto2."""
    def post(self, request):
        try:
            # Log the start of live view
            logging.info("Starting camera live view")

            # Define the output file for the live view stream
            live_view_dir = os.path.join(settings.STATIC_ROOT, 'live_view')
            if not os.path.exists(live_view_dir):
                os.makedirs(live_view_dir)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            live_view_file = f"live_view_{timestamp}.mjpg"
            live_view_path = os.path.join(live_view_dir, live_view_file)
            live_view_url = f"{settings.STATIC_URL}live_view/{live_view_file}"

            # Start gphoto2 live view (capture-movie)
            cmd = ["gphoto2", "--capture-movie", f"--filename={live_view_path}"]
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                preexec_fn=os.setsid  # Create a new process group for easier termination
            )

            # Store process ID in session for stopping later
            request.session['live_view_pid'] = os.getpgid(process.pid)

            # Wait briefly to ensure the process starts
            time.sleep(1)
            if process.poll() is not None:
                error_output = process.stderr.read() if process.stderr else "Unknown error"
                logging.error(f"Live view process failed: {error_output}")
                return Response({
                    "success": False,
                    "msg": f"Failed to start live view: {error_output}",
                    "data": {}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            return Response({
                "success": True,
                "msg": "Live view started successfully.",
                "data": {"live_view_url": live_view_url}
            }, status=status.HTTP_200_OK)

        except subprocess.CalledProcessError as e:
            logging.error(f"Error starting live view: {e.stderr}")
            return Response({
                "success": False,
                "msg": f"Failed to start live view: {e.stderr}",
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({
                "success": False,
                "msg": "An unexpected error occurred.",
                "data": {"error": str(e)}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def delete(self, request):
        """Stop the live view process."""
        try:
            pid = request.session.get('live_view_pid')
            if not pid:
                return Response({
                    "success": False,
                    "msg": "No live view process found.",
                    "data": {}
                }, status=status.HTTP_400_BAD_REQUEST)

            # Send SIGTERM to the process group
            os.killpg(pid, signal.SIGTERM)
            logging.info(f"Live view process {pid} terminated")

            # Clear the session
            if 'live_view_pid' in request.session:
                del request.session['live_view_pid']

            return Response({
                "success": True,
                "msg": "Live view stopped successfully.",
                "data": {}
            }, status=status.HTTP_200_OK)

        except OSError as e:
            logging.error(f"Error stopping live view: {e}")
            return Response({
                "success": False,
                "msg": f"Failed to stop live view: {str(e)}",
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({
                "success": False,
                "msg": "An unexpected error occurred.",
                "data": {"error": str(e)}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
