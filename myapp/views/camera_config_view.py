import locale
import logging
import gphoto2 as gp
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.views.generic import TemplateView
from django.views.generic.base import RedirectView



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

            config_name = request.GET.get('config_name')

            if config_name:
                try:
                    specific_config = config.get_child_by_name(config_name)
                    specific_value = specific_config.get_value()
                    widget_type = specific_config.get_type()

                    choices = None
                    if widget_type in [gp.GP_WIDGET_RANGE, gp.GP_WIDGET_MENU, gp.GP_WIDGET_RADIO]:
                        try:
                            choices = [specific_config.get_choice(i) for i in range(specific_config.count_choices())]
                        except gp.GPhoto2Error as e:
                            logging.error(f"Error getting choices for {config_name}: {e}")

                    data = {
                        'success': True,
                        'msg': "Camera Configuration(s) fetched successfully.",
                        'data': {
                            'name': config_name,
                            'value': specific_value,
                            'type': widget_type,
                            'choices': choices
                        }
                    }
                    return Response(data, status=status.HTTP_200_OK)
                except gp.GPhoto2Error as e:
                    logging.error(f"Error finding or getting value for {config_name}: {e}")
                    camera.exit()
                    return Response({'error': f'Configuration {config_name} not found or inaccessible.'}, status=status.HTTP_404_NOT_FOUND)

            else:
                # Get all settings
                settings = self.get_all_settings(config)
                data = {'success': True,
                        'msg': "Camera Configuration(s) fetched successfully.",
                        'data': settings}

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
                widget_type = child.get_type()
                setting = {
                    'label': child.get_label(),
                    'name': child.get_name(),
                    'value': None,
                    'type': widget_type,
                    'range': None
                }
                try:
                    # Get the current value of the setting
                    setting['value'] = child.get_value()

                    # Fetch the range or valid options if available
                    if widget_type in [gp.GP_WIDGET_RANGE, gp.GP_WIDGET_MENU, gp.GP_WIDGET_RADIO]:
                        try:
                            setting['range'] = [child.get_choice(i) for i in range(child.count_choices())]
                        except gp.GPhoto2Error as e:
                            logging.error(f"Error getting choices for {child.get_name()}: {e}")

                except gp.GPhoto2Error as e:
                    logging.error(f"Error getting value for {child.get_name()}: {e}")
                
                settings.append(setting)
                
                # Recursively get sub-settings if there are children
                if child.count_children() > 0:
                    settings.extend(self.get_all_settings(child, depth + 1))
        except gp.GPhoto2Error as e:
            logging.error(f"Error accessing configuration settings: {e}")
            raise
        return settings

"""
class SetCameraConfigView(APIView):
    def post(self, request):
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

            # Extract parameter and value from the request
            param_name = request.data.get('param_name')
            param_value = request.data.get('param_value')

            if not param_name or not param_value:
                return Response({'error': 'param_name and param_value are required.'},
                                status=status.HTTP_400_BAD_REQUEST)

            # Find the configuration parameter by name
            try:
                setting = config.get_child_by_name(param_name)
            except gp.GPhoto2Error as e:
                logging.error(f"Error finding parameter {param_name}: {e}")
                camera.exit()
                return Response({'error': f'Parameter {param_name} not found.'},
                                status=status.HTTP_404_NOT_FOUND)

            # Attempt to set the new value
            try:
                setting.set_value(param_value)
		

                camera.set_config(config)
                logging.info(f"Set {param_name} to {param_value}")
                camera.exit()
                return Response({'message': f'{param_name} set to {param_value}'},
                                status=status.HTTP_200_OK)
            except gp.GPhoto2Error as e:
                logging.error(f"Error setting value for {param_name}: {e}")
                camera.exit()
                return Response({'error': f'Could not set {param_name} to {param_value}: {str(e)}'},
                                status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': 'An unexpected error occurred.'},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

"""

class SetCameraConfigView(APIView):
    def post(self, request):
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

            # Extract parameter and value from the request
            param_name = request.data.get('param_name')
            param_value = request.data.get('param_value')

            if not param_name or not param_value:
                return Response({'error': 'param_name and param_value are required.'},
                                status=status.HTTP_400_BAD_REQUEST)

            # Find the configuration parameter by name
            try:
                setting = config.get_child_by_name(param_name)

            except gp.GPhoto2Error as e:
                logging.error(f"Error finding parameter {param_name}: {e}")
                camera.exit()
                return Response({'error': f'Parameter {param_name} not found.'},
                                status=status.HTTP_404_NOT_FOUND)

            # Attempt to set the new value
            try:
                setting.set_value(param_value)
                camera.set_config(config)
                logging.info(f"Set {param_name} to {param_value}")
            except gp.GPhoto2Error as e:
                logging.error(f"Error setting value for {param_name}: {e}")
                camera.exit()
                return Response({'error': f'Could not set {param_name} to {param_value}: {str(e)}'},
                                status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Fetch the updated configuration parameter
            updated_config = config.get_child_by_name(param_name)
            updated_value = updated_config.get_value()
            widget_type = updated_config.get_type()
            choices = None
            if widget_type in [gp.GP_WIDGET_RANGE, gp.GP_WIDGET_MENU, gp.GP_WIDGET_RADIO]:
                try:
                    choices = [updated_config.get_choice(i) for i in range(updated_config.count_choices())]
                except gp.GPhoto2Error as e:
                    logging.error(f"Error getting choices for {param_name}: {e}")

            # Prepare the response data
            data = {
                'success': True,
                'msg': "Camera Configuration(s) fetched successfully.",
                'data': {
                    'name': param_name,
                    'value': updated_value,
                    'type': widget_type,
                    'choices': choices
                }
            }
            camera.exit()
            return Response(data, status=status.HTTP_200_OK)

        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': 'An unexpected error occurred.'},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class BatchSetCameraConfigView(APIView):
    def post(self, request):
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

            # Extract the list of configurations from the request
            config_requests = request.data.get('request')

            if not config_requests or not isinstance(config_requests, list):
                return Response({'error': 'A list of configurations is required in the request.'},
                                status=status.HTTP_400_BAD_REQUEST)

            response_data = []
            for config_request in config_requests:
                param_name = config_request.get('param_name')
                param_value = config_request.get('param_value')

                if not param_name or param_value is None:
                    response_data.append({
                        'config': param_name,
                        'success': False,
                        'msg': 'Both config and value are required.'
                    })
                    continue

                # Find the configuration parameter by name
                try:
                    setting = config.get_child_by_name(param_name)
                except gp.GPhoto2Error as e:
                    logging.error(f"Error finding parameter {param_name}: {e}")
                    response_data.append({
                        'config': param_name,
                        'success': False,
                        'msg': f'Parameter {param_name} not found.'
                    })
                    continue

                # Attempt to set the new value
                try:
                    setting.set_value(param_value)
                    camera.set_config(config)
                    logging.info(f"Set {param_name} to {param_value}")

                    # Fetch the updated configuration parameter
                    updated_value = setting.get_value()
                    widget_type = setting.get_type()
                    choices = None
                    if widget_type in [gp.GP_WIDGET_RANGE, gp.GP_WIDGET_MENU, gp.GP_WIDGET_RADIO]:
                        try:
                            choices = [setting.get_choice(i) for i in range(setting.count_choices())]
                        except gp.GPhoto2Error as e:
                            logging.error(f"Error getting choices for {param_name}: {e}")

                    response_data.append({
                        'config': param_name,
                        'success': True,
                        'msg': f'{param_name} set to {param_value}',
                        'data': {
                            'name': param_name,
                            'value': updated_value,
                            'type': widget_type,
                            'choices': choices
                        }
                    })
                except gp.GPhoto2Error as e:
                    logging.error(f"Error setting value for {param_name}: {e}")
                    response_data.append({
                        'config': param_name,
                        'success': False,
                        'msg': f'Could not set {param_name} to {param_value}: {str(e)}'
                    })

            # Release the camera
            camera.exit()

            return Response({'request_results': response_data}, status=status.HTTP_200_OK)

        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            return Response({'error': f'An unexpected error occurred: {str(e)}'},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class CameraControlView(RedirectView):
    url = '/'
    permanent = False

class CameraControlViewTest(TemplateView):
    template_name = 'camera_control_test.html'

