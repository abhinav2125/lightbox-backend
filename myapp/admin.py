from django.contrib import admin
from .models import LightPin, MountedDevice, UserCameraConfig, LastActivity

# Register your models here.

# Option 1: Simple Registration (No Customization)
admin.site.register(LightPin)
admin.site.register(MountedDevice)
admin.site.register(UserCameraConfig)
admin.site.register(LastActivity)
