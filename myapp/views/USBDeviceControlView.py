from django.http import JsonResponse
from rest_framework.views import APIView
import subprocess
import time

class USBDeviceListView(APIView):
    """View to list all connected USB devices."""

    def run_command(self, command):
        process = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        output, error = process.communicate()
        return output.decode('utf-8'), error.decode('utf-8')

    def get_usb_devices(self):
        output, _ = self.run_command("lsusb")
        devices = output.strip().split('\n')
        return [device for device in devices if device]

    def get(self, request, *args, **kwargs):
        devices = self.get_usb_devices()
        return JsonResponse({"success": True, "devices": devices}, status=200)


class USBDeviceControlView(APIView):
    """View to disconnect and reconnect a USB device."""

    def run_command(self, command):
        process = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        output, error = process.communicate()
        return output.decode('utf-8'), error.decode('utf-8')

    def get_usb_devices(self):
        output, _ = self.run_command("lsusb")
        devices = output.strip().split('\n')
        return [device for device in devices if device]

    def disconnect_reconnect_camera(self, device_index):
        devices = self.get_usb_devices()
        if 0 <= device_index < len(devices):
            selected_device = devices[device_index]
            bus_id, device_id = selected_device.split()[1], selected_device.split()[3][:-1]
            # Disconnect the device
            self.run_command(f"sudo sh -c 'echo 0 > /sys/bus/usb/devices/{bus_id}-{device_id}/authorized'")
            time.sleep(2)
            # Reconnect the device
            self.run_command(f"sudo sh -c 'echo 1 > /sys/bus/usb/devices/{bus_id}-{device_id}/authorized'")
            time.sleep(2)
            return {"success": True, "msg": f"Device {selected_device} disconnected and reconnected."}
        else:
            return {"success": False, "msg": "Invalid device index."}

    def post(self, request, *args, **kwargs):
        device_index = request.data.get('device_index')
        if device_index is None:
            return JsonResponse({"success": False, "msg": "device_index is required."}, status=400)
        try:
            device_index = int(device_index)
            result = self.disconnect_reconnect_camera(device_index)
            return JsonResponse(result, status=200 if result["success"] else 400)
        except ValueError:
            return JsonResponse({"success": False, "msg": "device_index must be an integer."}, status=400)
        except Exception as e:
            return JsonResponse({"success": False, "msg": str(e)}, status=500)
