import io
import locale
import logging
import gphoto2 as gp
from PIL import Image
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse
import time

class LiveViewView(APIView):
    def get(self, request):
        try:
            # Set locale and configure logging
            locale.setlocale(locale.LC_ALL, '')
            logging.basicConfig(
                format='%(levelname)s: %(name)s: %(message)s', level=logging.DEBUG)
            gp.check_result(gp.use_python_logging())

            try:
                # Initialize the camera
                camera = gp.Camera()
                gp.check_result(gp.gp_camera_init(camera))
                logging.debug("Camera initialized successfully.")
            except gp.GPhoto2Error as e:
                logging.error(f"Error initializing camera: {e}")
                return Response({'error': 'Camera is not connected or an error occurred during initialization.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Configure the camera
            config = gp.check_result(gp.gp_camera_get_config(camera))
            OK, image_format = gp.gp_widget_get_child_by_name(config, 'imageformat')
            if OK >= gp.GP_OK:
                value = gp.check_result(gp.gp_widget_get_value(image_format))
                if 'raw' in value.lower():
                    logging.error("Cannot preview raw images")
                    return Response({'error': 'Cannot preview raw images'}, status=status.HTTP_400_BAD_REQUEST)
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
                            yield (b'--frame\r\n'
                                   b'Content-Type: text/plain\r\n\r\n' + bytes(str(e), 'utf-8') + b'\r\n\r\n')
                finally:
                    # Ensure the camera is released properly
                    gp.check_result(gp.gp_camera_exit(camera))
                    logging.debug("Camera released.")

            return StreamingHttpResponse(generate(), content_type="multipart/x-mixed-replace; boundary=frame")

        except gp.GPhoto2Error as e:
            logging.error(f"gPhoto2 error: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
