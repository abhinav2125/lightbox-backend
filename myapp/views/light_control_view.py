# myapp/views/light_control_views.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from myapp.models import LightPin
from myapp.serializers import LightPinSerializer
import subprocess
from rest_framework.permissions import AllowAny
from django.utils import timezone
from myapp.models import LastActivity

class LightPinListCreateView(APIView):
    def get(self, request):
        pins = LightPin.objects.all()
        serializer = LightPinSerializer(pins, many=True)
        return Response({"success": True, "msg": "Pins retrieved successfully.", "data": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = LightPinSerializer(data=request.data)
        if serializer.is_valid():
            pin_number = serializer.validated_data['pin_number']
            if LightPin.objects.filter(pin_number=pin_number).exists():
                return Response({"success": False, "msg": f"Pin {pin_number} is already in use.", "data": {}}, status=status.HTTP_400_BAD_REQUEST)
            serializer.save()
            return Response({"success": True, "msg": "Pin created successfully.", "data": serializer.data}, status=status.HTTP_201_CREATED)
        return Response({"success": False, "msg": "There was an error while creating the record.", "data": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

class LightPinDetailView(APIView):
    def get(self, request, pk):
        try:
            pin = LightPin.objects.get(pk=pk)
            serializer = LightPinSerializer(pin)
            return Response({"success": True, "msg": "Pin retrieved successfully.", "data": serializer.data}, status=status.HTTP_200_OK)
        except LightPin.DoesNotExist:
            return Response({"success": False, "msg": "Pin not found.", "data": {}}, status=status.HTTP_404_NOT_FOUND)

    def put(self, request, pk):
        try:
            pin = LightPin.objects.get(pk=pk)
            serializer = LightPinSerializer(pin, data=request.data)
            if serializer.is_valid():
                pin_number = serializer.validated_data['pin_number']
                if LightPin.objects.filter(pin_number=pin_number).exists():
                    return Response({"success": False, "msg": f"Pin {pin_number} is already in use.", "data": {}}, status=status.HTTP_400_BAD_REQUEST)
                serializer.save()
                return Response({"success": True, "msg": "Pin updated successfully.", "data": serializer.data}, status=status.HTTP_200_OK)
            return Response({"success": False, "msg": "There was an error while updating the record.", "data": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        except LightPin.DoesNotExist:
            return Response({"success": False, "msg": "Pin not found.", "data": {}}, status=status.HTTP_404_NOT_FOUND)

    def delete(self, request, pk):
        try:
            pin = LightPin.objects.get(pk=pk)
            pin.delete()
            return Response({"success": True, "msg": "Pin deleted successfully.", "data": {}}, status=status.HTTP_204_NO_CONTENT)
        except LightPin.DoesNotExist:
            return Response({"success": False, "msg": "Pin not found.", "data": {}}, status=status.HTTP_404_NOT_FOUND)


class LightStatusView(APIView):
    def get(self, request):
        try:
            pins = LightPin.objects.all()
            status_data = []
            for pin in pins:
                # Check pin status using pinctrl get
                result = subprocess.run(["pinctrl", "get", str(pin.pin_number)], capture_output=True, text=True)
                is_on = "lo" in result.stdout.lower()  # Assuming 'dl' indicates low/on state
                status_data.append({
                    "id": pin.id,
                    "pin_number": pin.pin_number,
                    "is_on": is_on
                })
            return Response({
                "success": True,
                "msg": "Light statuses retrieved successfully.",
                "data": status_data
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({
                "success": False,
                "msg": f"Error retrieving light statuses: {str(e)}",
                "data": []
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
class TurnOffAllLights(APIView):
    def post(self, request):
        try:
            pins = LightPin.objects.all()
            for pin in pins:
                subprocess.run(["pinctrl", "set", str(pin.pin_number), "op", "dh"])
            LastActivity.objects.update_or_create(
                id=1, defaults={"last_activity_time": timezone.now()}
            )
            return Response({
                "success": True,
                "msg": "All lights turned off.",
                "data": {}
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({
                "success": False,
                "msg": str(e),
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class TurnOnLight(APIView):
    def post(self, request, pin):
        try:
            pin_no = LightPin.objects.get(pk=pin)
            subprocess.run(["pinctrl", "set", str(pin_no.pin_number), "op", "dl"])
            LastActivity.objects.update_or_create(
                id=1, defaults={"last_activity_time": timezone.now()}
            )
            return Response({
                "success": True,
                "msg": f"Light on pin {pin_no.pin_number} turned on.",
                "data": {}
            }, status=status.HTTP_200_OK)
        except LightPin.DoesNotExist:
            return Response({
                "success": False,
                "msg": "Pin not found",
                "data": {}
            }, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({
                "success": False,
                "msg": str(e),
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class TurnOffLight(APIView):
    def post(self, request, pin):
        try:
            pin_no = LightPin.objects.get(pk=pin)
            subprocess.run(["pinctrl", "set", str(pin_no.pin_number), "op", "dh"])
            LastActivity.objects.update_or_create(
                id=1, defaults={"last_activity_time": timezone.now()}
            )
            return Response({
                "success": True,
                "msg": f"Light on pin {pin_no.pin_number} turned off.",
                "data": {}
            }, status=status.HTTP_200_OK)
        except LightPin.DoesNotExist:
            return Response({
                "success": False,
                "msg": "Pin not found",
                "data": {}
            }, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({
                "success": False,
                "msg": str(e),
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class UpdateLastActivity(APIView):
    permission_classes = [AllowAny]  # Restrict in production

    def post(self, request):
        LastActivity.objects.update_or_create(
            id=1,
            defaults={"last_activity_time": timezone.now()}
        )
        return Response({"success": True, "msg": "Activity updated"})

