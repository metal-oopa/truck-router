from __future__ import annotations

from datetime import datetime, timedelta, timezone

from rest_framework import serializers

from routing.domain.geometry import haversine_miles


class LocationInputSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-85.0, max_value=85.0)
    lon = serializers.FloatField(min_value=-180.0, max_value=180.0)
    label = serializers.CharField(max_length=240, required=False, allow_blank=True, default="")


class AnalyzeRoutesRequestSerializer(serializers.Serializer):
    origin = LocationInputSerializer()
    destination = LocationInputSerializer()
    departure_time = serializers.DateTimeField()
    load_weight_lbs = serializers.FloatField(min_value=0.0, max_value=120_000.0)
    spacing_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure_time(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        utc = value.astimezone(timezone.utc)
        now = datetime.now(timezone.utc)
        if utc < now - timedelta(days=1):
            raise serializers.ValidationError(
                "Departure time cannot be more than 24 hours in the past."
            )
        if utc > now + timedelta(days=14):
            raise serializers.ValidationError(
                "Departure time must be within the next 14 days for forecast coverage."
            )
        return utc

    def validate(self, attrs):
        origin = attrs["origin"]
        destination = attrs["destination"]
        dist = haversine_miles(
            (origin["lat"], origin["lon"]),
            (destination["lat"], destination["lon"]),
        )
        if dist < 1.0:
            raise serializers.ValidationError(
                "Origin and destination must be at least 1 mile apart."
            )
        return attrs
