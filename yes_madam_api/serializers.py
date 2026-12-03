import re

from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from .models import (
    Booking,
    BookingService,
    Cart,
    Category,
    City,
    Payment,
    Service,
    User,
)

PHONE_RE = re.compile(r'^\+?[0-9]{10,15}$')


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'phone', 'full_name', 'password']
        extra_kwargs = {
            'password': {'write_only': True},
            'email': {'required': False, 'allow_blank': True, 'allow_null': True},
        }

    def validate_phone(self, value):
        cleaned = value.strip()
        if not PHONE_RE.match(cleaned):
            raise serializers.ValidationError('Phone must contain 10 to 15 digits (optional leading +).')
        return cleaned

    def validate_email(self, value):
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            phone=validated_data['phone'],
            full_name=validated_data['full_name'].strip(),
            email=validated_data.get('email'),
            password=validated_data['password'],
        )


class UserProfileSerializer(serializers.ModelSerializer):
    city_name = serializers.CharField(source='city.name', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'phone', 'full_name', 'email', 'city', 'city_name', 'latitude', 'longitude', 'date_joined']
        read_only_fields = ['id', 'phone', 'date_joined']


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254, required=False, allow_blank=False)
    phone = serializers.CharField(max_length=15, required=False, allow_blank=False)
    email = serializers.EmailField(required=False, allow_blank=False)
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        identifier = attrs.get('identifier') or attrs.get('phone') or attrs.get('email')
        if not identifier or not identifier.strip():
            raise serializers.ValidationError({'identifier': 'Phone number or email is required.'})
        attrs['resolved_identifier'] = identifier.strip()
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class SetLocationSerializer(serializers.Serializer):
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    latitude = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitude = serializers.FloatField(min_value=-180.0, max_value=180.0)


class CitySerializer(serializers.ModelSerializer):
    class Meta:
        model = City
        fields = ['id', 'name']


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'image']


class ServiceSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)

    class Meta:
        model = Service
        fields = [
            'id',
            'category',
            'category_name',
            'name',
            'price',
            'estimated_duration',
            'description',
            'image',
            'is_active',
        ]


class AddToCartSerializer(serializers.Serializer):
    service_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=20, default=1)


class UpdateCartItemSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=20)


class CartItemSerializer(serializers.ModelSerializer):
    service = ServiceSerializer(read_only=True)
    total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Cart
        fields = ['id', 'service', 'quantity', 'total']


class BookingServiceSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source='service.name', read_only=True)

    class Meta:
        model = BookingService
        fields = ['service_name', 'quantity', 'price_at_booking']


class BookingResponseSerializer(serializers.ModelSerializer):
    services = BookingServiceSerializer(source='bookingservice_set', many=True, read_only=True)

    class Meta:
        model = Booking
        fields = ['booking_id', 'date', 'timeslot', 'address', 'total_amount', 'status', 'booked_at', 'services']


class ConfirmBookingSerializer(serializers.Serializer):
    cart_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        min_length=1,
        max_length=50,
    )
    date = serializers.DateField()
    timeslot = serializers.ChoiceField(choices=Booking.ALLOWED_TIMESLOTS)
    address = serializers.CharField(min_length=5, max_length=500)

    def validate_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError('Booking date cannot be in the past.')
        return value


class BookingHistorySerializer(serializers.ModelSerializer):
    services = BookingServiceSerializer(source='bookingservice_set', many=True, read_only=True)

    class Meta:
        model = Booking
        fields = ['booking_id', 'date', 'timeslot', 'address', 'status', 'total_amount', 'booked_at', 'services']


class InitiatePaymentSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    payment_method = serializers.ChoiceField(choices=Payment.PAYMENT_METHOD_CHOICES)


class ConfirmPaymentSerializer(serializers.Serializer):
    transaction_id = serializers.CharField(max_length=100)


class PaymentStatusSerializer(serializers.ModelSerializer):
    booking_id = serializers.UUIDField(source='booking.booking_id', read_only=True)

    class Meta:
        model = Payment
        fields = ['booking_id', 'payment_method', 'transaction_id', 'amount_paid', 'status', 'paid_at']


class SubmitRatingSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    rating = serializers.IntegerField(min_value=1, max_value=5)
    review = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class AdminAddServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ['id', 'category', 'name', 'price', 'estimated_duration', 'description', 'image', 'is_active']


class AdminUserListSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'phone', 'full_name', 'email', 'is_active', 'is_staff', 'date_joined']


class AdminBookingListSerializer(serializers.ModelSerializer):
    user_full_name = serializers.CharField(source='user.full_name', read_only=True)
    services = BookingServiceSerializer(source='bookingservice_set', many=True, read_only=True)

    class Meta:
        model = Booking
        fields = ['booking_id', 'user_full_name', 'date', 'timeslot', 'address', 'total_amount', 'status', 'booked_at', 'services']


class AdminBookingStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Booking.STATUS_CHOICES)
