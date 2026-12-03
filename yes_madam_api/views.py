import uuid
from datetime import date as dt_date

from django.contrib.auth import authenticate
from django.db import DatabaseError, connection, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Booking, BookingService, Cart, Category, City, Payment, Review, Service, User
from .serializers import (
    AddToCartSerializer,
    AdminAddServiceSerializer,
    AdminBookingListSerializer,
    AdminBookingStatusSerializer,
    AdminUserListSerializer,
    BookingHistorySerializer,
    BookingResponseSerializer,
    CartItemSerializer,
    CategorySerializer,
    CitySerializer,
    ConfirmBookingSerializer,
    ConfirmPaymentSerializer,
    InitiatePaymentSerializer,
    LoginSerializer,
    LogoutSerializer,
    PaymentStatusSerializer,
    ServiceSerializer,
    SetLocationSerializer,
    SubmitRatingSerializer,
    UpdateCartItemSerializer,
    UserProfileSerializer,
    UserSerializer,
)


def home(request):
    """Renders the minimal API explorer / booking demo frontend."""
    return render(request, 'index.html')


class HealthCheckView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = []

    @extend_schema(responses={200: dict, 503: dict})
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
            return Response({'status': 'ok', 'database': 'ok'}, status=status.HTTP_200_OK)
        except DatabaseError:
            return Response(
                {'status': 'degraded', 'database': 'unavailable'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class UserRegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'
    serializer_class = UserSerializer

    def post(self, request):
        serializer = UserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {
                'message': 'User registered successfully.',
                'user': {
                    'id': user.id,
                    'phone': user.phone,
                    'full_name': user.full_name,
                    'email': user.email,
                },
            },
            status=status.HTTP_201_CREATED,
        )


class UserLoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'
    serializer_class = LoginSerializer

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data['resolved_identifier']
        password = serializer.validated_data['password']

        if '@' in identifier:
            matched = User.objects.filter(email__iexact=identifier).only('phone').first()
            phone = matched.phone if matched else ''
        else:
            phone = identifier

        user = authenticate(request, username=phone, password=password) if phone else None
        if not user or not user.is_active:
            return Response({'detail': 'Invalid credentials.'}, status=status.HTTP_401_UNAUTHORIZED)

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user': {
                    'id': user.id,
                    'phone': user.phone,
                    'full_name': user.full_name,
                    'email': user.email,
                },
            },
            status=status.HTTP_200_OK,
        )


class UserLogoutView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data['refresh'])
            token.blacklist()
        except TokenError:
            return Response({'detail': 'Invalid or expired refresh token.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'message': 'Logged out successfully.'}, status=status.HTTP_200_OK)


class UserProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserProfileSerializer

    def get_object(self):
        return self.request.user


class CityListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    queryset = City.objects.all()
    serializer_class = CitySerializer


class SetLocationView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = SetLocationSerializer

    def post(self, request):
        serializer = SetLocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        city_name = serializer.validated_data.get('city', '').strip()
        city_obj = City.objects.filter(name__iexact=city_name).first() if city_name else None

        user = request.user
        user.latitude = str(serializer.validated_data['latitude'])
        user.longitude = str(serializer.validated_data['longitude'])
        if city_obj is not None:
            user.city = city_obj
        user.save(update_fields=['latitude', 'longitude', 'city'])

        return Response(
            {
                'message': 'Location updated successfully.',
                'city': user.city.name if user.city else None,
                'latitude': user.latitude,
                'longitude': user.longitude,
            },
            status=status.HTTP_200_OK,
        )


class CategoryListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    queryset = Category.objects.all()
    serializer_class = CategorySerializer


class CategoryServicesView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = ServiceSerializer

    def get_queryset(self):
        queryset = Service.objects.select_related('category').filter(
            category_id=self.kwargs['category_id'],
            is_active=True,
        )
        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset


class ServiceListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = ServiceSerializer

    def get_queryset(self):
        queryset = Service.objects.select_related('category').filter(is_active=True)
        category_id = self.request.query_params.get('category')
        if category_id:
            queryset = queryset.filter(category_id=category_id)
        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset


class AddToCartView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AddToCartSerializer

    @transaction.atomic
    def post(self, request):
        serializer = AddToCartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        service = get_object_or_404(
            Service,
            id=serializer.validated_data['service_id'],
            is_active=True,
        )
        quantity = serializer.validated_data['quantity']

        cart_item, created = Cart.objects.select_for_update().get_or_create(
            user=request.user,
            service=service,
            defaults={'quantity': quantity},
        )
        if not created:
            cart_item.quantity = F('quantity') + quantity
            cart_item.save(update_fields=['quantity'])
            cart_item.refresh_from_db()

        return Response(
            {
                'message': 'Service added to cart.',
                'item': CartItemSerializer(cart_item, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class ViewCartView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CartItemSerializer

    def get(self, request):
        cart_items = Cart.objects.filter(user=request.user).select_related('service', 'service__category')
        serializer = CartItemSerializer(cart_items, many=True, context={'request': request})
        cart_total = sum((item.total for item in cart_items), start=0)
        return Response({'items': serializer.data, 'cart_total': str(cart_total)}, status=status.HTTP_200_OK)


class CartItemDetailView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UpdateCartItemSerializer

    def patch(self, request, item_id):
        cart_item = get_object_or_404(Cart, id=item_id, user=request.user)
        serializer = UpdateCartItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart_item.quantity = serializer.validated_data['quantity']
        cart_item.save(update_fields=['quantity'])
        return Response(CartItemSerializer(cart_item, context={'request': request}).data, status=status.HTTP_200_OK)

    def delete(self, request, item_id):
        cart_item = get_object_or_404(Cart, id=item_id, user=request.user)
        cart_item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TimeSlotsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter('service_id', int, required=True),
            OpenApiParameter('date', str, required=True),
        ],
        responses={200: dict},
    )
    def get(self, request):
        service_id = request.query_params.get('service_id')
        date_str = request.query_params.get('date')

        if not service_id or not date_str:
            return Response(
                {'detail': 'service_id and date are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        get_object_or_404(Service, id=service_id, is_active=True)

        try:
            parsed_date = dt_date.fromisoformat(date_str)
        except ValueError:
            return Response({'detail': 'Invalid date format. Use YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)

        if parsed_date < timezone.localdate():
            return Response({'detail': 'Date cannot be in the past.'}, status=status.HTTP_400_BAD_REQUEST)

        return Response({'date': date_str, 'slots': list(Booking.ALLOWED_TIMESLOTS)}, status=status.HTTP_200_OK)


class ConfirmBookingView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'booking'
    serializer_class = ConfirmBookingSerializer

    @transaction.atomic
    def post(self, request):
        serializer = ConfirmBookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cart_ids = list(dict.fromkeys(serializer.validated_data['cart_ids']))
        cart_items = list(
            Cart.objects.select_for_update()
            .select_related('service')
            .filter(id__in=cart_ids, user=request.user)
        )

        if len(cart_items) != len(cart_ids):
            return Response(
                {'detail': 'One or more cart items were not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if any(not item.service.is_active for item in cart_items):
            return Response(
                {'detail': 'One or more selected services are no longer active.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        total_amount = sum(item.service.price * item.quantity for item in cart_items)

        booking = Booking.objects.create(
            user=request.user,
            date=serializer.validated_data['date'],
            timeslot=serializer.validated_data['timeslot'],
            address=serializer.validated_data['address'].strip(),
            total_amount=total_amount,
        )

        booking_services = [
            BookingService(
                booking=booking,
                service=item.service,
                quantity=item.quantity,
                price_at_booking=item.service.price,
            )
            for item in cart_items
        ]
        BookingService.objects.bulk_create(booking_services)
        Cart.objects.filter(id__in=cart_ids, user=request.user).delete()

        return Response(BookingResponseSerializer(booking).data, status=status.HTTP_201_CREATED)


class CancelBookingView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = BookingResponseSerializer

    @extend_schema(request=None, responses={200: BookingResponseSerializer})
    @transaction.atomic
    def post(self, request, booking_id):
        booking = get_object_or_404(
            Booking.objects.select_for_update(),
            booking_id=booking_id,
            user=request.user,
        )
        if booking.status not in ('PENDING', 'CONFIRMED'):
            return Response(
                {'detail': f'Cannot cancel a booking with status {booking.status}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        booking.status = 'CANCELLED'
        booking.save(update_fields=['status'])
        return Response(BookingResponseSerializer(booking).data, status=status.HTTP_200_OK)


class InitiatePaymentView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'payment'
    serializer_class = InitiatePaymentSerializer

    @transaction.atomic
    def post(self, request):
        serializer = InitiatePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking = get_object_or_404(
            Booking.objects.select_for_update(),
            booking_id=serializer.validated_data['booking_id'],
            user=request.user,
        )

        if booking.status == 'CANCELLED':
            return Response(
                {'detail': 'Cannot initiate payment for a cancelled booking.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing = Payment.objects.filter(booking=booking).first()
        if existing:
            if existing.status == 'SUCCESS':
                return Response(
                    {'detail': 'Booking is already paid.'},
                    status=status.HTTP_409_CONFLICT,
                )
            return Response(
                {
                    'message': 'Payment already initiated.',
                    'transaction_id': existing.transaction_id,
                    'status': existing.status,
                },
                status=status.HTTP_200_OK,
            )

        transaction_id = str(uuid.uuid4())
        payment = Payment.objects.create(
            booking=booking,
            payment_method=serializer.validated_data['payment_method'],
            amount_paid=booking.total_amount,
            transaction_id=transaction_id,
            status='PENDING',
        )

        return Response(
            {
                'message': 'Payment initiated.',
                'transaction_id': payment.transaction_id,
                'amount': str(payment.amount_paid),
                'status': payment.status,
            },
            status=status.HTTP_201_CREATED,
        )


class ConfirmPaymentView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'payment'
    serializer_class = ConfirmPaymentSerializer

    @transaction.atomic
    def post(self, request):
        serializer = ConfirmPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payment = get_object_or_404(
            Payment.objects.select_for_update().select_related('booking'),
            transaction_id=serializer.validated_data['transaction_id'],
            booking__user=request.user,
        )

        if payment.booking.status == 'CANCELLED':
            return Response(
                {'detail': 'Cannot confirm payment for a cancelled booking.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if payment.status == 'SUCCESS':
            return Response(PaymentStatusSerializer(payment).data, status=status.HTTP_200_OK)

        payment.status = 'SUCCESS'
        payment.save(update_fields=['status'])

        if payment.booking.status == 'PENDING':
            payment.booking.status = 'CONFIRMED'
            payment.booking.save(update_fields=['status'])

        return Response(PaymentStatusSerializer(payment).data, status=status.HTTP_200_OK)


class PaymentStatusView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PaymentStatusSerializer

    @extend_schema(parameters=[OpenApiParameter('booking_id', str, required=True)])
    def get(self, request):
        booking_id = request.query_params.get('booking_id')
        if not booking_id:
            return Response({'detail': 'booking_id query parameter is required.'}, status=status.HTTP_400_BAD_REQUEST)
        payment = get_object_or_404(Payment, booking__booking_id=booking_id, booking__user=request.user)
        return Response(PaymentStatusSerializer(payment).data, status=status.HTTP_200_OK)


class BookingHistoryView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = BookingHistorySerializer

    def get_queryset(self):
        return (
            Booking.objects.filter(user=self.request.user)
            .prefetch_related('bookingservice_set__service')
            .order_by('-booked_at')
        )


class SubmitReviewView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = SubmitRatingSerializer

    def post(self, request):
        serializer = SubmitRatingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking = get_object_or_404(
            Booking,
            booking_id=serializer.validated_data['booking_id'],
            user=request.user,
        )

        if booking.status != 'COMPLETED':
            return Response(
                {'detail': 'Reviews can only be submitted for completed bookings.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if Review.objects.filter(booking=booking).exists():
            return Response(
                {'detail': 'Review already submitted for this booking.'},
                status=status.HTTP_409_CONFLICT,
            )

        Review.objects.create(
            user=request.user,
            booking=booking,
            rating=serializer.validated_data['rating'],
            review_text=serializer.validated_data.get('review', ''),
        )
        return Response({'message': 'Review submitted successfully.'}, status=status.HTTP_201_CREATED)


class AdminServiceListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated, IsAdminUser]
    queryset = Service.objects.select_related('category').all()
    serializer_class = AdminAddServiceSerializer


class AdminUserListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, IsAdminUser]
    queryset = User.objects.all().order_by('id')
    serializer_class = AdminUserListSerializer


class AdminBookingListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, IsAdminUser]
    queryset = Booking.objects.select_related('user').prefetch_related('bookingservice_set__service')
    serializer_class = AdminBookingListSerializer


class AdminBookingStatusUpdateView(APIView):
    permission_classes = [IsAuthenticated, IsAdminUser]
    serializer_class = AdminBookingStatusSerializer

    def patch(self, request, booking_id):
        booking = get_object_or_404(Booking, booking_id=booking_id)
        serializer = AdminBookingStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking.status = serializer.validated_data['status']
        booking.save(update_fields=['status'])
        return Response(AdminBookingListSerializer(booking).data, status=status.HTTP_200_OK)
