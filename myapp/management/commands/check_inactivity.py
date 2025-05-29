from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
import requests
from myapp.models import LastActivity

class Command(BaseCommand):
    help = 'Checks user activity and turns off lights if inactive and any light is on.'

    def handle(self, *args, **kwargs):
        try:
            activity = LastActivity.objects.get(id=1)
        except LastActivity.DoesNotExist:
            self.stdout.write("No LastActivity record found.")
            return

        now = timezone.now()
        if now - activity.last_activity_time <= timedelta(minutes=1):
            self.stdout.write("User is still active. No action needed.")
            return

        # User is inactive — check if any lights are on
        try:
            response = requests.get("http://127.0.0.1:8000/api/v1/camera-status/light-status/")
            if response.status_code == 200:
                data = response.json()
                lights = data.get("data", [])
                any_light_on = any(light.get("is_on") for light in lights)

                if any_light_on:
                    self.stdout.write("User inactive and at least one light is ON. Turning off lights.")
                    off_response = requests.post("http://127.0.0.1:8000/api/v1/camera-status/lights/off-all/")
                    self.stdout.write(f"Light OFF response: {off_response.status_code} - {off_response.text}")
                else:
                    self.stdout.write("User inactive but all lights are already OFF.")
            else:
                self.stdout.write(f"Failed to get light status. Status code: {response.status_code}")
        except Exception as e:
            self.stdout.write(f"Error checking light status or turning off lights: {str(e)}")
