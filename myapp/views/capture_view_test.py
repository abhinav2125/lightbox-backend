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
from myapp.models import MountedDevice, LightPin
import time
from myapp.serializers import LightPinSerializer
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import sys
from datetime import datetime
import glob
from django.http import StreamingHttpResponse
from django.conf import settings
import signal
import threading

# Global lock for camera access and live view flag
camera_lock = threading.Lock()
live_view_active = False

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

                camera = gp.Camera()
                camera.init()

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

    def get_next_group_number(self, mount_point):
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
        with camera_lock:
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

                camera.exit()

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

@method_decorator(csrf_exempt, name='dispatch')
class CaptureLabelImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    def get_next_group_number(self, mount_point):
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
        with camera_lock:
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
                camera.exit()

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

@method_decorator(csrf_exempt, name='dispatch')
class CaptureSheerImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    def post(self, request):
        with camera_lock:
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
                    device = MountedDevice.objects.get(path=mount_point)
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

@method_decorator(csrf_exempt, name='dispatch')
class ExecuteCameraCommandsView(APIView):
    def post(self, request):
        with camera_lock:
            try:
                logging.info("Executing gphoto2 camera commands")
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
                            try:
                                camera_file = gp.check_result(gp.gp_camera_capture_preview(self.camera))
                                file_data = gp.check_result(gp.gp_file_get_data_and_size(camera_file))
                                yield (b'--frame\r\n'
                                       b'Content-Type: image/jpeg\r\n\r\n' + file_data + b'\r\n\r\n')
                            except gp.GPhoto2Error as e:
                                logging.error(f"Error capturing live view frame: {e}")
                                yield (b'--frame\r\n'
                                       b'Content-Type: text/plain\r\n\r\n' + bytes(str(e), 'utf-8') + b'\r\n\r\n')
                            # Minimize sleep to allow quick exit
                            if live_view_active:
                                time.sleep(0.01)
                    finally:
                        if self.camera:
                            gp.check_result(gp.gp_camera_exit(self.camera))
                            self.camera = None
                            live_view_active = False
                            logging.debug("Camera released.")

                return StreamingHttpResponse(generate(), content_type="multipart/x-mixed-replace; boundary=frame")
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

@method_decorator(csrf_exempt, name='dispatch')
class StopLiveViewView(APIView):
    def post(self, request):
        global live_view_active
        with camera_lock:
            try:
                live_view_active = False
                return Response({
                    "success": True,
                    "msg": "Live view stopped.",
                    "data": {}
                }, status=status.HTTP_200_OK)
            except Exception as e:
                logging.error(f"Error stopping live view: {e}")
                return Response({
                    "success": False,
                    "msg": "An unexpected error occurred.",
                    "data": {"error": str(e)}
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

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
