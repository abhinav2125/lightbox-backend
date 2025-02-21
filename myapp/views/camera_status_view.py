import locale
import logging
import gphoto2 as gp
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from oauth2_provider.contrib.rest_framework import OAuth2Authentication

class CameraStatusView(APIView):
    # authentication_classes = [OAuth2Authentication, SessionAuthentication]  # Require OAuth2 token
    # permission_classes = [IsAuthenticated]  # Require authentication

    def get(self, request):
        try:
            # Set locale and configure logging
            locale.setlocale(locale.LC_ALL, '')
            logging.basicConfig(
                format='%(levelname)s: %(name)s: %(message)s', level=logging.WARNING)
            gp.check_result(gp.use_python_logging())

            # Initialize the camera and check its status
            try:
                camera = gp.Camera()
                camera.init()
                status_message = "Camera is connected and initialized."
                camera_exit = False
                status_bool = True

                # Fetch camera info (model, serial, etc.)
                camera_info = {}
                config = camera.get_config()
                
                model = gp.check_result(gp.gp_camera_get_summary(camera))
                camera_info['model'] = model.text.strip()

                # If more details are needed, access the configuration tree:
                serial_widget = config.get_child_by_name("serialnumber")
                if serial_widget:
                    camera_info['serial'] = serial_widget.get_value()

            except gp.GPhoto2Error as e:
                logging.error(f"Error initializing camera: {e}")
                status_message = "Camera is not connected or an error occurred."
                camera_exit = True
                status_bool = False
                camera_info = {}

            # Additional status checks can be added here if needed
            data = {
                'success': status_bool, 
                'msg': status_message,
                'camera_info': camera_info
            }

            # Release the camera if it was initialized
            if not camera_exit:
                camera.exit()

            return Response(data, status=status.HTTP_200_OK)
        except gp.GPhoto2Error as e:
            logging.error(f"gPhoto2 error: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            logging.error(traceback.format_exc())  # Log the stack trace for debugging
            return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
