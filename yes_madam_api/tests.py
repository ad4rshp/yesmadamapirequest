from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Booking, Category, City, Service, User


class BaseAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.city = City.objects.create(name='Bengaluru')
        self.category = Category.objects.create(name='Facial & Cleanup')
        self.service = Service.objects.create(
            category=self.category,
            name='Hydrating Glow Facial',
            price=Decimal('999.00'),
            estimated_duration=60,
            description='Deep cleansing facial.',
            is_active=True,
        )
        self.inactive_service = Service.objects.create(
            category=self.category,
            name='Retired Treatment',
            price=Decimal('499.00'),
            estimated_duration=30,
            description='Inactive.',
            is_active=False,
        )
        self.user_a = User.objects.create_user(
            phone='9876543210',
            full_name='Alice Tester',
            password='StrongPassword!123',
        )
        self.user_b = User.objects.create_user(
            phone='9123456789',
            full_name='Bob Tester',
            password='StrongPassword!123',
        )
        self.admin_user = User.objects.create_superuser(
            phone='9999999999',
            full_name='Admin User',
            password='AdminStrongPassword!123',
        )


class HealthAndDocsTests(BaseAPITestCase):
    def test_health_endpoint(self):
        res = self.client.get('/api/health/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['status'], 'ok')
        self.assertEqual(res.data['database'], 'ok')

    def test_openapi_schema_endpoint(self):
        res = self.client.get('/api/schema/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)


class AuthAndJWTTests(BaseAPITestCase):
    def test_register_normalizes_blank_email_and_enforces_password_policy(self):
        weak = self.client.post(
            '/api/register/',
            {'phone': '9000000001', 'full_name': 'Weak Pass', 'email': '', 'password': '123'},
            format='json',
        )
        self.assertEqual(weak.status_code, status.HTTP_400_BAD_REQUEST)

        res1 = self.client.post(
            '/api/register/',
            {'phone': '9000000001', 'full_name': 'User One', 'email': '', 'password': 'ValidPassword!99'},
            format='json',
        )
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)

        res2 = self.client.post(
            '/api/register/',
            {'phone': '9000000002', 'full_name': 'User Two', 'email': '', 'password': 'ValidPassword!99'},
            format='json',
        )
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)

    def test_login_refresh_rotation_and_logout_blacklist(self):
        login = self.client.post(
            '/api/login/',
            {'phone': '9876543210', 'password': 'StrongPassword!123'},
            format='json',
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        access = login.data['access']
        refresh = login.data['refresh']

        refreshed = self.client.post('/api/token/refresh/', {'refresh': refresh}, format='json')
        self.assertEqual(refreshed.status_code, status.HTTP_200_OK)
        new_refresh = refreshed.data['refresh']

        # Old refresh token must be blacklisted after rotation
        reused = self.client.post('/api/token/refresh/', {'refresh': refresh}, format='json')
        self.assertEqual(reused.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        logout = self.client.post('/api/logout/', {'refresh': new_refresh}, format='json')
        self.assertEqual(logout.status_code, status.HTTP_200_OK)

        after_logout = self.client.post('/api/token/refresh/', {'refresh': new_refresh}, format='json')
        self.assertEqual(after_logout.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_with_email_case_insensitive(self):
        self.user_a.email = 'Alice@Example.com'
        self.user_a.save(update_fields=['email'])

        ok = self.client.post(
            '/api/login/',
            {'identifier': 'alice@example.com', 'password': 'StrongPassword!123'},
            format='json',
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertIn('access', ok.data)

        bad = self.client.post(
            '/api/login/',
            {'email': 'alice@example.com', 'password': 'WrongPassword'},
            format='json',
        )
        self.assertEqual(bad.status_code, status.HTTP_401_UNAUTHORIZED)


class SecurityIDORAndAuthzTests(BaseAPITestCase):
    def test_unauthenticated_requests_rejected(self):
        protected = [
            ('get', '/api/me/'),
            ('post', '/api/set-location/'),
            ('get', '/api/cart/'),
            ('post', '/api/cart/add/'),
            ('post', '/api/book/'),
            ('get', '/api/bookings/'),
            ('post', '/api/payment/initiate/'),
            ('post', '/api/rate/'),
        ]
        for method, url in protected:
            res = getattr(self.client, method)(url, {}, format='json')
            self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED, f'{method.upper()} {url} should require auth')

    def test_idor_cart_booking_payment_review_isolation(self):
        # User A adds item and creates booking
        self.client.force_authenticate(user=self.user_a)
        add_res = self.client.post('/api/cart/add/', {'service_id': self.service.id, 'quantity': 2}, format='json')
        self.assertEqual(add_res.status_code, status.HTTP_200_OK)
        cart_id = add_res.data['item']['id']

        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        book_res = self.client.post(
            '/api/book/',
            {'cart_ids': [cart_id], 'date': tomorrow, 'timeslot': '10:00 AM', 'address': '12 MG Road, Bengaluru'},
            format='json',
        )
        self.assertEqual(book_res.status_code, status.HTTP_201_CREATED)
        booking_id = book_res.data['booking_id']

        pay_res = self.client.post(
            '/api/payment/initiate/',
            {'booking_id': booking_id, 'payment_method': 'UPI'},
            format='json',
        )
        self.assertEqual(pay_res.status_code, status.HTTP_201_CREATED)
        tx_id = pay_res.data['transaction_id']

        # User B tries to access/mutate User A's resources
        self.client.force_authenticate(user=self.user_b)

        # Even if User B passes user_id=user_a.id, User B only sees User B's empty cart/bookings
        self.assertEqual(self.client.get(f'/api/cart/?user_id={self.user_a.id}').data['items'], [])
        self.assertEqual(self.client.get(f'/api/bookings/?user_id={self.user_a.id}').data['results'], [])

        # User B cannot update or delete User A's new cart item
        self.client.force_authenticate(user=self.user_a)
        a_cart2 = self.client.post('/api/cart/add/', {'service_id': self.service.id, 'quantity': 1}, format='json').data['item']['id']

        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.patch(f'/api/cart/{a_cart2}/', {'quantity': 5}, format='json').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.delete(f'/api/cart/{a_cart2}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post(
                '/api/book/',
                {'cart_ids': [a_cart2], 'date': tomorrow, 'timeslot': '10:00 AM', 'address': 'Attacker Address'},
                format='json',
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # User B cannot cancel, pay, check payment, or review User A's booking
        self.assertEqual(self.client.post(f'/api/bookings/{booking_id}/cancel/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post('/api/payment/initiate/', {'booking_id': booking_id, 'payment_method': 'COD'}, format='json').status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post('/api/payment/confirm/', {'transaction_id': tx_id}, format='json').status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(self.client.get(f'/api/payment/status/?booking_id={booking_id}').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post('/api/rate/', {'booking_id': booking_id, 'rating': 1, 'review': 'spam'}, format='json').status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_admin_endpoints_reject_non_staff(self):
        self.client.force_authenticate(user=self.user_a)
        self.assertEqual(self.client.get('/api/admin/users/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/admin/bookings/').status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin_user)
        self.assertEqual(self.client.get('/api/admin/users/').status_code, status.HTTP_200_OK)


class BookingPaymentAndRateLimitTests(BaseAPITestCase):
    def test_booking_total_calculation_and_state_machine(self):
        self.client.force_authenticate(user=self.user_a)
        # Inactive service rejected
        inactive_res = self.client.post('/api/cart/add/', {'service_id': self.inactive_service.id, 'quantity': 1}, format='json')
        self.assertEqual(inactive_res.status_code, status.HTTP_404_NOT_FOUND)

        add_res = self.client.post('/api/cart/add/', {'service_id': self.service.id, 'quantity': 2}, format='json')
        cart_id = add_res.data['item']['id']

        # Past date rejected
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        past_res = self.client.post(
            '/api/book/',
            {'cart_ids': [cart_id], 'date': yesterday, 'timeslot': '10:00 AM', 'address': '12 MG Road, Bengaluru'},
            format='json',
        )
        self.assertEqual(past_res.status_code, status.HTTP_400_BAD_REQUEST)

        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        book_res = self.client.post(
            '/api/book/',
            {
                'cart_ids': [cart_id],
                'date': tomorrow,
                'timeslot': '10:00 AM',
                'address': '12 MG Road, Bengaluru',
                'total_amount': '1.00',  # Attempted price tampering
                'status': 'COMPLETED',   # Attempted status tampering
            },
            format='json',
        )
        self.assertEqual(book_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(book_res.data['total_amount']), Decimal('1998.00'))
        self.assertEqual(book_res.data['status'], 'PENDING')

        booking = Booking.objects.get(booking_id=book_res.data['booking_id'])
        booking.calculate_total_amount()
        self.assertEqual(booking.total_amount, Decimal('1998.00'))

        # Review blocked before COMPLETED
        early_rate = self.client.post('/api/rate/', {'booking_id': str(booking.booking_id), 'rating': 5}, format='json')
        self.assertEqual(early_rate.status_code, status.HTTP_400_BAD_REQUEST)

        # Payment flow + idempotency
        p1 = self.client.post('/api/payment/initiate/', {'booking_id': str(booking.booking_id), 'payment_method': 'CARD'}, format='json')
        self.assertEqual(p1.status_code, status.HTTP_201_CREATED)
        p2 = self.client.post('/api/payment/initiate/', {'booking_id': str(booking.booking_id), 'payment_method': 'CARD'}, format='json')
        self.assertEqual(p2.status_code, status.HTTP_200_OK)
        self.assertEqual(p1.data['transaction_id'], p2.data['transaction_id'])

        confirm = self.client.post('/api/payment/confirm/', {'transaction_id': p1.data['transaction_id']}, format='json')
        self.assertEqual(confirm.status_code, status.HTTP_200_OK)
        self.assertEqual(confirm.data['status'], 'SUCCESS')

        booking.refresh_from_db()
        self.assertEqual(booking.status, 'CONFIRMED')

        # Re-initiating after SUCCESS returns 409
        p3 = self.client.post('/api/payment/initiate/', {'booking_id': str(booking.booking_id), 'payment_method': 'CARD'}, format='json')
        self.assertEqual(p3.status_code, status.HTTP_409_CONFLICT)

        # Admin marks completed -> user can rate once
        self.client.force_authenticate(user=self.admin_user)
        self.client.patch(f'/api/admin/bookings/{booking.booking_id}/status/', {'status': 'COMPLETED'}, format='json')

        self.client.force_authenticate(user=self.user_a)
        rate1 = self.client.post('/api/rate/', {'booking_id': str(booking.booking_id), 'rating': 5, 'review': 'Great!'}, format='json')
        self.assertEqual(rate1.status_code, status.HTTP_201_CREATED)
        rate2 = self.client.post('/api/rate/', {'booking_id': str(booking.booking_id), 'rating': 4}, format='json')
        self.assertEqual(rate2.status_code, status.HTTP_409_CONFLICT)

    def test_auth_endpoint_rate_limiting(self):
        cache.clear()
        statuses = []
        for _ in range(12):
            res = self.client.post(
                '/api/login/',
                {'phone': '9876543210', 'password': 'WrongPassword'},
                format='json',
            )
            statuses.append(res.status_code)
        self.assertIn(status.HTTP_429_TOO_MANY_REQUESTS, statuses)
        cache.clear()
