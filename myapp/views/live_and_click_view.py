import io
import locale
import logging
import gphoto2 as gp
import time
from PIL import Image
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import os

# Set locale and configure logging
locale.setlocale(locale.LC_ALL, '')
logging.basicConfig(
    format='%(levelname)s: %(name)s: %(message)s', level=logging.DEBUG)
gp.check_result(gp.use_python_logging())

class LiveViewView(APIView):
    """
    API Endpoint to provide a live stream from the camera.
    """

    def get(self, request):
        try:
            # Initialize the camera
            camera = gp.Camera()
            gp.check_result(gp.gp_camera_init(camera))
            logging.debug("Camera initialized successfully.")

            # Configure the camera
            config = gp.check_result(gp.gp_camera_get_config(camera))
            OK, capture_size_class = gp.gp_widget_get_child_by_name(config, 'capturesizeclass')
            if OK >= gp.GP_OK:
                value = gp.check_result(gp.gp_widget_get_choice(capture_size_class, 2))
                gp.check_result(gp.gp_widget_set_value(capture_size_class, value))
                gp.check_result(gp.gp_camera_set_config(camera, config))

            def generate():
                try:
                    while True:
                        try:
                            # Capture live view frame
                            camera_file = gp.check_result(gp.gp_camera_capture_preview(camera))
                            file_data = gp.check_result(gp.gp_file_get_data_and_size(camera_file))
                            yield (b'--frame\r\n'
                                   b'Content-Type: image/jpeg\r\n\r\n' + file_data + b'\r\n\r\n')
                            time.sleep(0.1)  # Adjust the sleep duration based on performance
                        except gp.GPhoto2Error as e:
                            logging.error(f"Error capturing live view frame: {e}")
                            break
                finally:
                    gp.check_result(gp.gp_camera_exit(camera))
                    logging.debug("Camera released.")

            return StreamingHttpResponse(generate(), content_type="multipart/x-mixed-replace; boundary=frame")

        except gp.GPhoto2Error as e:
            logging.error(f"gPhoto2 error: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@method_decorator(csrf_exempt, name='dispatch')
class CaptureImageView(APIView):
    """
    API Endpoint to capture an image.
    """

    def post(self, request):
        try:
            camera = gp.Camera()
            gp.check_result(gp.gp_camera_init(camera))

            # Capture the image
            file_path = camera.capture(gp.GP_CAPTURE_IMAGE)
            target_path = f"captured_images/{file_path.name}"

            # Ensure the directory exists
            os.makedirs("captured_images", exist_ok=True)

            camera_file = camera.file_get(file_path.folder, file_path.name, gp.GP_FILE_TYPE_NORMAL)
            camera_file.save(target_path)

            gp.check_result(gp.gp_camera_exit(camera))

            return Response({'message': 'Image captured successfully!', 'image_url': target_path},
                            status=status.HTTP_200_OK)

        except gp.GPhoto2Error as e:
            logging.error(f"Error capturing image: {e}")
            return Response({'error': 'Failed to capture image.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
