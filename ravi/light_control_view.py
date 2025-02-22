```python
# myapp/views/light_control_views.py

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import subprocess  # This module is crucial for interacting with the system (GPIO)
from myapp.models import LightPin  # Import the LightPin model
import logging

logger = logging.getLogger('lightbox')
logger.setLevel(logging.INFO)  # Set the logging level to INFO

# Configure a file handler for logging
file_handler = logging.FileHandler('logs/django2.log')
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

logger.info('Logging is successfully configured in light_control_view.py')

class LightPinListCreateView(APIView):
    """
    List all light pins, or create a new light pin.
    """
    def get(self, request):
        """Retrieves a list of all light pins."""
        pins = LightPin.objects.all()
        serializer = LightPinSerializer(pins, many=True)
        return Response({"success": True, "msg": "Pins retrieved successfully", "data": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request):
        """Creates a new light pin."""
        serializer = LightPinSerializer(data=request.data)
        if serializer.is_valid():
            pin_number = serializer.validated_data['pin_number']
            if LightPin.objects.filter(pin_number=pin_number).exists():
                return Response({"success": False, "msg": f"Pin {pin_number} is already in use.", "data": {}}, status=status.HTTP_400_BAD_REQUEST)
            serializer.save() # Save the validated data to create a new LightPin instance in the database.
            return Response({"success": True, "msg": "Pin created successfully.", "data": serializer.data}, status=status.HTTP_201_CREATED)
        return Response({"success": False, "msg": "There was an error while creating the record.", "data": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

class LightPinDetailView(APIView):
    """
    Retrieve, update or delete a light pin instance.
    """
    def get(self, request, pk):
        """Retrieves a specific light pin by its primary key (pk)."""
        try:
            pin = LightPin.objects.get(pk=pk)
            serializer = LightPinSerializer(pin)
            return Response({"success": True, "msg": "Pin retrieved successfully.", "data": serializer.data}, status=status.HTTP_200_OK)
        except LightPin.DoesNotExist:
            return Response({"success": False, "msg": "Pin not found.", "data": {}}, status=status.HTTP_404_NOT_FOUND)


    def put(self, request, pk):
        """Updates a specific light pin by its primary key (pk)."""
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
        """Deletes a specific light pin by its primary key (pk)."""
        try:
            pin = LightPin.objects.get(pk=pk)
            pin.delete()
            return Response({"success": True, "msg": "Pin deleted successfully.", "data": {}}, status=status.HTTP_204_NO_CONTENT)
        except LightPin.DoesNotExist:
            return Response({"success": False, "msg": "Pin not found.", "data": {}}, status=status.HTTP_404_NOT_FOUND)



class TurnOffAllLights(APIView):
    """
    API endpoint to turn off all lights.
    """
    def post(self, request):
        """Sends command to turn off all GPIO pins defined in the LightPin model."""
        try:
            pins = LightPin.objects.all() #Retrieve all lights pins to turn off
            for pin in pins:
                # Use subprocess to execute the 'pinctrl' command.
                # This is the line that interacts with the GPIO pins.
                subprocess.run(["pinctrl", "set", str(pin.pin_number), "op", "dh"])
                logger.info(f"Turning OFF pin {pin.pin_number}")

            return Response({
                "success": True,
                "msg": "All lights turned off.",
                "data": {}
            }, status=status.HTTP_200_OK)
        except Exception as e:
            logging.error(f"Error turning off all lights: {e}")  # Log the exception
            return Response({
                "success": False,
                "msg": str(e), # Return string error
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class TurnOnLight(APIView):
    """
    API endpoint to turn on a specific light.
    """
    def post(self, request, pin_id):  # Use 'pin_id' as URL parameter. More RESTful naming practice.
        """Sends command to turn on a specific GPIO pin."""
        try:
            # Retrieve the LightPin instance using get(), which raises DoesNotExist automatically
            pin = LightPin.objects.get(pk=pin_id)  # Retrieve the LightPin object
            # Use subprocess to execute the 'pinctrl' command.
            # This is the line that interacts with the GPIO pins.
            subprocess.run(["pinctrl", "set", str(pin.pin_number), "op", "dl"]) # set the pin to output and drive it low
            logger.info(f"Turning ON pin {pin.pin_number}")
            return Response({
                "success": True,
                "msg": f"Light on pin {pin.pin_number} turned on.",  # Use retrieved pin_number
                "data": {}
            }, status=status.HTTP_200_OK)
        except LightPin.DoesNotExist:
            return Response({
                "success": False,
                "msg": "Pin not found", #Error response for invalid id
                "data": {}
            }, status=status.HTTP_404_NOT_FOUND) # Return 404
        except Exception as e:
            logging.error(f"Error turning on light with pin ID {pin_id}: {e}")
            return Response({
                "success": False,
                "msg": str(e),
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class TurnOffLight(APIView):
    """
    API endpoint to turn off a specific light.
    """
    def post(self, request, pin_id):  #Use pin_id for consistancy
        """Sends command to turn off a specific GPIO pin."""
        try:
            # Retrieve the LightPin instance
            pin = LightPin.objects.get(pk=pin_id)   # Get LightPin by pin number, using get() is better for single objects
            subprocess.run(["pinctrl", "set", str(pin.pin_number), "op", "dh"]) #set the pin to output and drive it high
            logger.info(f"Turning OFF pin {pin.pin_number}")
            return Response({
                "success": True,
                "msg": f"Light on pin {pin.pin_number} turned off.", # Use retrieved pin_number
                "data": {}
            }, status=status.HTTP_200_OK)
        except LightPin.DoesNotExist:
            return Response({
                "success": False,
                "msg": "Pin not found",#Error response for invalid pin
                "data": {}
            }, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logging.error(f"Error turning off light with pin ID {pin_id}: {e}")
            return Response({
                "success": False,
                "msg": str(e),
                "data": {}
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

```
