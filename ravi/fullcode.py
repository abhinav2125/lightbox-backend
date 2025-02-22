# myapp/views/capture_view_test.py

import locale
import logging
import gphoto2 as gp
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
# import subprocess  # Removed: No longer using subprocess
import os
from myapp.models import MountedDevice, LightPin
import time
# from myapp.serializers import LightPinSerializer #Unused import
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
# import sys # No longuer needed
from datetime import datetime
import requests #import requests to make HTTP requests to ollama
from PIL import Image #Import PIL to resize images
import base64 #import base64
import io #import io

class LightAndNfsMixin:
    def turn_on_light(self, pin_number):
        """Turn on the light for the given pin number."""
        try:
            # subprocess.run(["pinctrl", "set", str(pin_number), "op", "dl"]) # Removed.
            led = LED(pin_number) #Create a LED object
            led.on() #Turn on Light Emitting Diode
            led.close()
            logger.info(f"Light on pin {pin_number} turned on.")
        except Exception as e:
            logging.error(f"Error turning on light for pin {pin_number}: {e}")

    def turn_off_light(self, pin_number):
        """Turn off the light for the given pin number."""
        try:
           # subprocess.run(["pinctrl", "set", str(pin_number), "op", "dh"]) # Removed.
            led = LED(pin_number) #Create a LED object
            led.off() #Turn off Light Emitting Diode
            led.close()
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
                # Removed subprocess, replaced by exception handling.
                #Mounting done externally.
                if(not os.path.exists(mount_point)):
                    raise FileNotFoundError
                logging.info(f"NFS share {mount_point} mounted successfully.")
            except FileNotFoundError as e:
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

class CaptureImageView(APIView, LightAndNfsMixin):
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
                    "msg": "The 'mount_point' parameter is required",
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
                    "msg": "The 'image_suffix' parameter is required.",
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
                try:
                    camera_file.save(image_filepath)
                    file_info = {
                    "success": True,
                    "msg": "Image captured and saved successfully.",
                    "data": {
                        "filename": image_filename,
                        "path": mount_point + self.CAPTURE_DIR
                        }
                    }

                except gp.GPhoto2Error as e:
                    file_info = {
                    "success": False,
                    "msg": f"Failed to save image to disk: {e}",
                    "data": {},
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
class CaptureBatchImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"

    def post(self, request):
        try:
            # Set locale and configure logging
            locale.setlocale(locale.LC_ALL, '')
            # return Response({
            #         "success": False,
            #         "msg": "batch working bruh",
            #         "data": {}
            #     }, status=status.HTTP_400_BAD_REQUEST)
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
                time.sleep(0.5)
                # time.sleep(0.5)   # Add delay to ensure the light is on
                if first_photo:
                    # os.system("gphoto2 --set-config /main/capturesettings/focusmode=1")  # Enable AF
                    set_focus_mode(camera, 1) # Focus mode 1 is auto focus
                    first_photo = False
                #else:
                #    os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")  # Disable AF (Use MF)
                # Capture the image
                camera.trigger_capture()
                # time.sleep(1)
                # Wait for the event to confirm capture
                while True:
                    event_type, event_data = camera.wait_for_event(1000)
                    if event_type == gp.GP_EVENT_FILE_ADDED:
                        # captured_images.append(event_data)
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        image_filename = f"{timestamp}_{pin.description}.arw"
                        image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

                        # Retrieve and save image
                        camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                        camera_file.save(image_filepath)
                        try:
                            camera.file_delete(event_data.folder, event_data.name)  #delete from camera sd card
                            logging.info(f"Deleted image {event_data.name} from camera.")
                        except gp.GPhoto2Error as e:
                            #Log the error but continue, don't break loop
                            logging.error(f"Error deleting image from camera: {e}")
                        # logging.info(f"Captured image stored on camera: {event_data.folder}/{event_data.name}")
                        break
                    else:
                        print("No image event detected, retrying...") 
                        # logging.warning(f"No file added event detected, retrying...")

                if first_photo:
                   # os.system("gphoto2 --set-config /main/capturesettings/focusmode=0")  # Switch to MF
                    set_focus_mode(camera, 0) # Focus mode 0 is manual focus.
                    first_photo = False
                
                image_count += 1
                # Turn off the light after capturing the image
                self.turn_off_light(pin.pin_number)
           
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
            # subprocess.run(["pinctrl", "set", str(pin_number), "op", "dl"])
            led = LED(pin_number)  # Create an LED object for the specified pin
            led.on()  # Turn the LED on (set GPIO pin high)
            logging.info(f"Light on pin {pin_number} turned on.")
        except Exception as e:
            logging.error(f"Error turning on light for pin {pin_number}: {e}")


    def turn_off_light(self, pin_number):
        """Turn off the light for the given pin number."""
        try:
            # subprocess.run(["pinctrl", "set", str(pin_number), "op", "dh"])
            led = LED(pin_number)
            led.off()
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

@method_decorator(csrf_exempt, name='dispatch')  # Disable CSRF for this API
class CaptureLabelImageView(APIView, LightAndNfsMixin):
    CAPTURE_DIR = "/capture"
    NAS_IP = "192.168.1.200"
    NFS_SHARE = "volume2/lightbox"
    OLLAMA_URL = "http://192.168.1.73:11434/api/generate"  # Replace with your Ollama API endpoint

    def post(self, request):
        # ... (existing code for setting up camera, handling mount point, etc.) ...
        try:
            # Set locale and configure logging
            locale.setlocale(locale.LC_ALL, '')
            logging.basicConfig(
                format='%(levelname)s: %(name)s: %(message)s', level=logging.WARNING)
            gp.check_result(gp.use_python_logging())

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

            # Optionally set camera configurations from request data
            config_data = request.data.get('config', {})
            if config_data:
                config = camera.get_config()
                self.set_camera_config(config, config_data)
                camera.set_config(config)

            self.turn_off_all_lights()

            # Turn on the top light (assuming it's named '1-top')
            try:
                top_light = LightPin.objects.get(name="Label")  # Case-sensitive!
                self.turn_on_light(top_light.pin_number)
            except LightPin.DoesNotExist:
                camera.exit() #Need to exit or camera is left in a bad state.
                return Response({"success": False, "msg": "LightPin with name '1-top' not found."}, status=status.HTTP_400_BAD_REQUEST)
            time.sleep(0.5)
            os.system("gphoto2 --set-config /main/capturesettings/focusmode=1") #Focus


            # Capture the image
            camera.trigger_capture()
            
            # Wait for the event to confirm capture
            while True:
                event_type, event_data = camera.wait_for_event(1000)
                if event_type == gp.GP_EVENT_FILE_ADDED:
                    current_image_number = self.get_next_image_number(mount_point) # Need to find next file number
                    image_filename = f"image{current_image_number}_label.arw"
                    image_filepath = os.path.join(mount_point + self.CAPTURE_DIR, image_filename)

                    # Retrieve and save image
                    camera_file = camera.file_get(event_data.folder, event_data.name, gp.GP_FILE_TYPE_NORMAL)
                    camera_file.save(image_filepath)
                    try:
                        camera.file_delete(event_data.folder, event_data.name)
                    except gp.GPhoto2Error as e:
                        logging.error(f"Error handling camera file: {e}")
                    break # Exit while loop after successful capture

            os.system("gphoto2 --set-config /main/capturesettings/focusmode=0") # Switch to MF
            # Turn off lights after capture
            self.turn_off_all_lights()

            # Process the image with Ollama
            style_name = self.process_image_with_ollama(image_filepath)

            #Rename files with label:
            if style_name:
                new_filename = f"{style_name}.arw"
                new_filepath = os.path.join(mount_point + self.CAPTURE_DIR, new_filename)
                try:
                    os.rename(image_filepath, new_filepath)
                    image_filepath = new_filepath # Set the file path to the new file path after rename
                    image_filename = new_filename
                    msg = f"Image captured and renamed to {new_filename}."
                except OSError as e:
                    logging.error(f"Error renaming file: {e}")
                    return Response({"success": False, "msg": f"Error renaming file: {e}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            else:
                msg = "Image captured, but failed to get style name from Ollama."
            
            camera.exit()

            return Response({
                "success": True,
                "msg": msg,
                "data": {
                    "filename": image_filename, #Return filename so the html can be updated.
                    "path": mount_point + self.CAPTURE_DIR,
                    "style_name": style_name,  # Include style name in response
                }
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

    def set_camera_config(self, config, config_data):
        """Sets the camera configuration parameters from the provided data."""
        for key, value in config_data.items():
            try:
                child = config.get_child_by_name(key)
                child.set_value(value)
                logging.info(f"Set {key} to {value}")
            except gp.GPhoto2Error as e:
                logging.error(f"Error setting {key} to {value}: {e}")

    def process_image_with_ollama(self, image_path):
        """Sends the captured image to Ollama for processing and returns the style name."""
        try:
            # Resize and convert the image to base64
            with Image.open(image_path) as img:
                # Resize the image (adjust width and height as needed)
                img.thumbnail((600, 400))
                buffered = io.BytesIO()
                img.save(buffered, format="JPEG")  # Use JPEG for smaller size
                img_str = base64.b64encode(buffered.getvalue()).decode()

            # Prepare the request data for Ollama (adjust model and format as needed)
            data = {
                "model": "llava",  # Replace with your Ollama model name
                "format": "json",
                "stream": False,
                "prompt": "Read the label. Return the style name, exclude the company name that may appear on the first line of the label.",
                "images": [img_str], # Send base64 encoded image data
                "options": {"temperature": 0.0,
                "top_p": 0.1} # Ollama settings, adjust as needed.

            }
            # Make the POST request to Ollama
            response = requests.post(self.OLLAMA_URL, json=data, timeout=90) # Added timeout
            response.raise_for_status()  # Raise an exception for bad status codes

            # Parse the JSON response and extract the style name
            response_json = response
