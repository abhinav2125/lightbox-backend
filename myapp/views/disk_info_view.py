import psutil
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import logging
from myapp.models import MountedDevice

class DiskInfoView(APIView):
    def get(self, request, id):
        try:
            # Retrieve the path from the database based on the user's input
            device = MountedDevice.objects.get(pk=id)
            
            if not device:
                data = {
                    'success': False,
                    'msg': "MountedDevice not found.",
                    'data': {}
                }
                return Response(data, status=status.HTTP_404_NOT_FOUND)

            disk_usage = psutil.disk_usage(device.path)
            data = {
                'success': True,
                'msg': "Disk information retrieved successfully.",
                'data': {
                    'unit': "Gigabytes (GB)",
                    'total': self.bytes_to_gb(disk_usage.total),
                    'used': self.bytes_to_gb(disk_usage.used),
                    'free': self.bytes_to_gb(disk_usage.free),
                    'percent': disk_usage.percent
                }
            }
            return Response(data, status=status.HTTP_200_OK)
        except MountedDevice.DoesNotExist:
            data = {
                'success': False,
                'msg': "MountedDevice not found.",
                'data': {}
            }
            return Response(data, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logging.error(f"Error retrieving disk information: {e}")
            return Response({'error': 'An unexpected error occurred.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def bytes_to_gb(self, bytes):
        """Convert bytes to gigabytes (GB)"""
        return round(bytes / (1024 ** 3), 2)
