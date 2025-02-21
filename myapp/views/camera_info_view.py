from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import gphoto2 as gp

class CameraInfoView(APIView):
    def get(self, request):
        try:
            camera = gp.Camera()
            camera.init()
            summary = camera.get_summary()
            camera.exit()
            return Response({'camera_summary': str(summary)}, status=status.HTTP_200_OK)
        except gp.GPhoto2Error as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)