from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import os

class ShowImagesView(APIView):
    CAPTURE_DIR = "capture"

    def get(self, request):
        try:
            # Get mount_point from user input
            mount_point = request.query_params.get('mount_point')
            if not mount_point:
                return Response({
                    "success": False,
                    "msg": "mount_point is required.",
                    "data": {}
                }, status=status.HTTP_400_BAD_REQUEST)

            # Construct the full path to the capture directory
            capture_dir = os.path.join(mount_point, self.CAPTURE_DIR)

            # Check if the directory exists
            if not os.path.exists(capture_dir):
                return Response({
                    "success": False,
                    "msg": f"Directory {capture_dir} does not exist.",
                    "data": {}
                }, status=status.HTTP_404_NOT_FOUND)

            # List all image files in the capture directory
            image_files = [f for f in os.listdir(capture_dir) if f.endswith('.arw')]

            # Construct the full paths or URLs to the images
            image_paths = [os.path.join(capture_dir, f) for f in image_files]

            return Response({
                "success": True,
                "msg": "Images retrieved successfully.",
                "data": {
                    "images": image_paths
                }
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "success": False,
                "msg": "An unexpected error occurred.",
                "data": {"error": str(e)}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
