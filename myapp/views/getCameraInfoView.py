# myapp/views/getCameraInfoView.py
import locale
import logging
import gphoto2 as gp
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

class CameraInfoView(APIView):
    def get(self, request):
        try:
            # Set locale and configure logging
            locale.setlocale(locale.LC_ALL, '')
            logging.basicConfig(
                format='%(levelname)s: %(name)s: %(message)s', level=logging.WARNING)
            gp.check_result(gp.use_python_logging())

            # Initialize the camera
            camera = gp.Camera()
            camera.init()

            # Get camera summary information
            camera_info = str(camera.get_summary())
            
            # Get camera configuration
            config_list = gp.check_result(gp.gp_camera_list_config(camera))
            settings = self.get_configurations(config_list)

            # Release the camera
            camera.exit()

            # Prepare the response data
            data = {
                'camera_summary': camera_info,
                'settings': settings
            }

            return Response(data, status=status.HTTP_200_OK)
        except gp.GPhoto2Error as e:
            logging.error(f"gPhoto2 error: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def get_configurations(self, config_list):
        settings = {}
        for n in range(len(config_list)):
            try:
                name = config_list.get_name(n)
                value = config_list.get_value(n)
                settings[name] = value
            except gp.GPhoto2Error as e:
                logging.warning(f"Error retrieving config item {n}: {e}")
        return settings

