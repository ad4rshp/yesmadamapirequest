from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Booking, BookingService, Cart, Category, City, Payment, Review, Service, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('id', 'phone', 'full_name', 'email', 'city', 'is_staff', 'is_active')
    list_filter = ('is_staff', 'is_active', 'city')
    search_fields = ('phone', 'full_name', 'email')
    ordering = ('id',)
    readonly_fields = ('date_joined', 'last_login')

    fieldsets = (
        (None, {'fields': ('phone', 'password')}),
        ('Personal Info', {'fields': ('full_name', 'email', 'city', 'latitude', 'longitude')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important Dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('phone', 'full_name', 'email', 'password1', 'password2', 'is_staff', 'is_active'),
            },
        ),
    )


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'image')
    search_fields = ('name',)


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'category', 'price', 'estimated_duration', 'is_active')
    list_filter = ('category', 'is_active')
    search_fields = ('name', 'description')


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'service', 'quantity', 'total')
    list_filter = ('user',)
    search_fields = ('user__phone', 'service__name')


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('booking_id', 'user', 'date', 'timeslot', 'status', 'total_amount')
    list_filter = ('status', 'date')
    search_fields = ('booking_id', 'user__phone')


@admin.register(BookingService)
class BookingServiceAdmin(admin.ModelAdmin):
    list_display = ('id', 'booking', 'service', 'quantity', 'price_at_booking')
    search_fields = ('booking__booking_id', 'service__name')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'booking', 'payment_method', 'transaction_id', 'status', 'amount_paid')
    list_filter = ('status', 'payment_method')
    search_fields = ('booking__booking_id', 'transaction_id')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('id', 'booking', 'user', 'rating', 'created_at')
    list_filter = ('rating',)
    search_fields = ('booking__booking_id', 'user__phone')
