from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


# Create your models here.
class LightPin(models.Model):
    pin_number = models.IntegerField(unique=True)
    description = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return f"Pin {self.pin_number}: {self.description or 'No description'}"

class MountedDevice(models.Model):
    path = models.CharField(max_length=255, unique=True)
    status = models.CharField(max_length=50)  # e.g., 'mounted' or 'unmounted'
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=50)  # e.g., 'NFS', 'local', etc.

    def __str__(self):
        return f"{self.name} ({self.type}) - {self.path}"
    
class UserCameraConfig(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    config_name = models.CharField(max_length=255)  # Camera setting name
    display_type = models.CharField(max_length=50, choices=[('slider', 'Slider'), ('dropdown', 'Dropdown'), ('text', 'Text')])
    is_active = models.BooleanField(default=True)  # User can hide/show elements
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.config_name} ({self.display_type})"

class LastActivity(models.Model):
    id = models.IntegerField(primary_key=True, default=1)
    last_activity_time = models.DateTimeField(default=timezone.now)