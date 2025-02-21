# myapp/views/lightControlViews.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import subprocess

class TurnOffAllLights(APIView):
    def post(self, request):
        try:
            pins = [4, 18, 27, 22, 3, 17, 23, 2, 24]
            for pin in pins:
                subprocess.run(["pinctrl", "set", str(pin), "op", "dh"])
            return Response({"message": "All lights turned off."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class TurnOnLight(APIView):
    def post(self, request, pin):
        try:
            subprocess.run(["pinctrl", "set", str(pin), "op", "dl"])
            return Response({"message": f"Light on pin {pin} turned on."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class TurnOffLight(APIView):
    def post(self, request, pin):
        try:
            subprocess.run(["pinctrl", "set", str(pin), "op", "dh"])
            return Response({"message": f"Light on pin {pin} turned off."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
