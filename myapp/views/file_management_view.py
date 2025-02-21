# myapp/views/file_management_view.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from myapp.models import MountedDevice
from myapp.serializers import MountedDeviceSerializer
import os
import psutil
import logging


#curl -X POST -H "Content-Type: application/json"      -H "Authorization: your_hardcoded_token_here"      -d '{"path": "/mnt/synology", "status": "mounted", "name": "Synology NAS", "type": "NFS"}' https://camapp.rs74.net/mounted-devices/
#curl -X GET -H "Authorization: 398a24b87f0d53eacceefd49c8dbacfaae171040d12280382c9dc00d61adf2f8" https://camapp.rs74.net/mounted-devices/
#curl -X GET   -H "Content-Type: application/json"   -H "Authorization: your_hardcoded_token_here"   https://camapp.rs74.net/mounted-devices/1/
#curl -X PUT -H "Content-Type: application/json" -H "Authorization: your_hardcoded_token_here" -d '{"path": "/mnt/synology", "status": "mounted", "name": "Synology NASx", "type": "NFS"}' https://camapp.rs74.net/mounted-devices/1/
#curl -X DELETE -H "Content-Type: application/json" -H "Authorization: your_hardcoded_token_here" https://camapp.rs74.net/mounted-devices/3/


def bytes_to_gb(bytes):
        """Convert bytes to gigabytes (GB)"""
        return round(bytes / (1024 ** 3), 2)

class MountedDeviceListCreateView(APIView):
    def get(self, request):
        devices = MountedDevice.objects.all()
        devices_data = []

        for device in devices:
            try:
                disk_usage = psutil.disk_usage(device.path)

                device_info = {
                    'id': device.id,
                    'path': device.path,
                    'status': device.status,
                    'name': device.name,
                    'type': device.type,
                    'storage_info': {
                        'unit': "Gigabytes (GB)",
                        'total': bytes_to_gb(disk_usage.total),
                        'used': bytes_to_gb(disk_usage.used),
                        'free': bytes_to_gb(disk_usage.free),
                        'percent': disk_usage.percent
                    }
                }
            except Exception as e:
                logging.error(f"Error retrieving disk information for {device.path}: {e}")
                device_info = {
                    'id': device.id,
                    'path': device.path,
                    'status': device.status,
                    'name': device.name,
                    'type': device.type,
                    'storage_info': {
                        'error': str(e)
                    }
                }
            devices_data.append(device_info)

        data = {
            "success": True,
            "msg": "Devices paths retrieved successfully.",
            "data": devices_data
        }
        return Response(data, status=status.HTTP_200_OK)
    def post(self, request):
        path = request.data.get('path')
        if not path:
            data = {
                "success": False,
                "msg": "Path is required",
                "data": {}
            }
            return Response(data, status=status.HTTP_400_BAD_REQUEST)
        
        if not os.path.ismount(path):
            data = {
                "success": False,
                "msg": f"Path {path} is not a mounted device",
                "data": {}
            }
            return Response(data, status=status.HTTP_400_BAD_REQUEST)

        serializer = MountedDeviceSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            data = {
                "success": True,
                "msg": "Device path stored successfully.",
                "data": serializer.data
            }
            return Response(data, status=status.HTTP_201_CREATED)
        
        data = {
            "success": False,
            "msg": "There was an error while creating record",
            "data": serializer.errors
        }
        return Response(data, status=status.HTTP_400_BAD_REQUEST)

class MountedDeviceDetailView(APIView):
    def get(self, request, pk):
        try:
            device = MountedDevice.objects.get(pk=pk)
            try:
                disk_usage = psutil.disk_usage(device.path)
                storage_info = {
                    'unit': "Gigabytes (GB)",
                    'total': bytes_to_gb(disk_usage.total),
                    'used': bytes_to_gb(disk_usage.used),
                    'free': bytes_to_gb(disk_usage.free),
                    'percent': disk_usage.percent
                }
            except Exception as e:
                logging.error(f"Error retrieving disk information for {device.path}: {e}")
                storage_info = {
                    'error': str(e)
                }

            device_data = {
                'id': device.id,
                'path': device.path,
                'status': device.status,
                'name': device.name,
                'type': device.type,
                'storage_info': storage_info
            }

            data = {
                "success": True,
                "msg": "Device path retrieved successfully.",
                "data": device_data
            }
            return Response(data, status=status.HTTP_200_OK)
        except MountedDevice.DoesNotExist:
            data = {
                "success": False,
                "msg": "MountedDevice not found",
                "data": {}
            }
            return Response(data, status=status.HTTP_404_NOT_FOUND)

    
    def put(self, request, pk):
        try:
            device = MountedDevice.objects.get(pk=pk)
        except MountedDevice.DoesNotExist:
            data = {
                "success": False,
                "msg": "MountedDevice not found",
                "data": {}
            }
            return Response(data, status=status.HTTP_404_NOT_FOUND)
        
        path = request.data.get('path')
        if not path:
            data = {
                "success": False,
                "msg": "Path is required",
                "data": {}
            }
            return Response(data, status=status.HTTP_400_BAD_REQUEST)
        
        if not os.path.ismount(path):
            data = {
                "success": False,
                "msg": f"Path {path} is not a mounted device",
                "data": {}
            }
            return Response(data, status=status.HTTP_400_BAD_REQUEST)

        serializer = MountedDeviceSerializer(device, data=request.data)
        if serializer.is_valid():
            serializer.save()
            data = {
                "success": True,
                "msg": "Device path updated successfully.",
                "data": serializer.data
            }
            return Response(data, status=status.HTTP_200_OK)
        data = {
            "success": False,
            "msg": "There was an error while updating record",
            "data": serializer.errors
        }
        return Response(data, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        try:
            device = MountedDevice.objects.get(pk=pk)
            device.delete()
            data = {
                "success": True,
                "msg": "Device path deleted successfully.",
                "data": {}
            }
            return Response(data, status=status.HTTP_204_NO_CONTENT)
        except MountedDevice.DoesNotExist:
            data = {
                "success": False,
                "msg": "MountedDevice not found",
                "data": {}
            }
            return Response(data, status=status.HTTP_404_NOT_FOUND)

    