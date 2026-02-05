import locale
import logging
import traceback
import gphoto2 as gp
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from myapp.views.camera_utils import camera_lock, init_camera_with_retries

logger = logging.getLogger(__name__)


class CameraStatusView(APIView):
    def get(self, request):
        with camera_lock:
            try:
                locale.setlocale(locale.LC_ALL, '')
                gp.check_result(gp.use_python_logging())

                camera = init_camera_with_retries()
                if not camera:
                    return Response({
                        'success': False,
                        'msg': 'Camera is not connected or an error occurred.',
                        'camera_info': {}
                    }, status=status.HTTP_200_OK)

                try:
                    camera_info = {}
                    config = camera.get_config()

                    model = gp.check_result(gp.gp_camera_get_summary(camera))
                    camera_info['model'] = model.text.strip()

                    try:
                        serial_widget = config.get_child_by_name("serialnumber")
                        if serial_widget:
                            camera_info['serial'] = serial_widget.get_value()
                    except gp.GPhoto2Error:
                        pass

                    data = {
                        'success': True,
                        'msg': 'Camera is connected and initialized.',
                        'camera_info': camera_info
                    }
                    return Response(data, status=status.HTTP_200_OK)
                finally:
                    try:
                        camera.exit()
                    except gp.GPhoto2Error as e:
                        logger.error(f"Error releasing camera: {e}")

            except gp.GPhoto2Error as e:
                logger.error(f"gPhoto2 error: {e}")
                return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                logger.error(traceback.format_exc())
                return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
