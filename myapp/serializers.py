# myapp/serializers.py
from rest_framework import serializers
from .models import MountedDevice,LightPin

class MountedDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MountedDevice
        fields = '__all__'


class LightPinSerializer(serializers.ModelSerializer):
    class Meta:
        model = LightPin
        fields = ['id', 'pin_number', 'description']