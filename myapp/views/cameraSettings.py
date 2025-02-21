
import locale
import logging
import gphoto2 as gp
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

class CameraSettingsView(APIView):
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
            # Get the camera configuration
            config = camera.get_config()

            # Check for a query parameter to decide which data to return
            if 'all' in request.GET:
                # Get all settings
                settings = self.get_all_settings(config)
                data = {'camera_settings': settings}
            else:
                # Example: Get ISO setting
                iso_config = config.get_child_by_name('iso')
                iso_value = iso_config.get_value()
                data = {
                    'camera_config': {
                        'iso': iso_value
                    }
                }

            # Release the camera
            camera.exit()

            return Response(data, status=status.HTTP_200_OK)
        except gp.GPhoto2Error as e:
            logging.error(f"gPhoto2 error: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def get_all_settings(self, config, depth=0):
        settings = []
        try:
            for child in config.get_children():
                setting = {
                    'label': child.get_label(),
                    'name': child.get_name(),
                    'value': None,
                    'type': child.get_type()
                }
                try:
                    setting['value'] = child.get_value()
                except gp.GPhoto2Error as e:
                    logging.error(f"Error getting value for {child.get_name()}: {e}")
                settings.append(setting)
                if child.count_children() > 0:
                    settings.extend(self.get_all_settings(child, depth + 1))
        except gp.GPhoto2Error as e:
            logging.error(f"Error accessing configuration settings: {e}")
            raise
        return settings