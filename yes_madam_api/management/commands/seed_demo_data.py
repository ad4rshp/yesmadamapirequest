from decimal import Decimal

from django.core.management.base import BaseCommand

from yes_madam_api.models import Category, City, Service


class Command(BaseCommand):
    help = 'Seed demo cities, categories, and services with media image paths.'

    def handle(self, *args, **options):
        for city_name in ['Delhi NCR', 'Mumbai', 'Bengaluru', 'Hyderabad', 'Pune']:
            City.objects.get_or_create(name=city_name)

        categories_data = [
            ('Facial & Cleanup', 'category_images/facial_cleanup.webp'),
            ('Waxing & Threading', 'category_images/waxing_threading.webp'),
            ('Hair Care & Spa', 'category_images/hair_spa.webp'),
            ('Manicure & Pedicure', 'category_images/manicure_pedicure.webp'),
            ('Spa & Massage', 'category_images/massage_therapy.webp'),
            ('Makeup & Styling', 'category_images/bridal_makeup.webp'),
        ]

        categories = {}
        for name, image_path in categories_data:
            cat, created = Category.objects.get_or_create(name=name, defaults={'image': image_path})
            if not created and cat.image != image_path:
                cat.image = image_path
                cat.save(update_fields=['image'])
            categories[name] = cat

        services_data = [
            (
                'Facial & Cleanup',
                'Hydrating Glow Facial',
                Decimal('999.00'),
                60,
                'Deep-cleansing facial with hyaluronic serum and lymphatic massage.',
                'service_images/hydrating_facial.webp',
            ),
            (
                'Waxing & Threading',
                'Rica Full Arms & Legs',
                Decimal('799.00'),
                45,
                'Gentle Italian Rica liposoluble wax with post-epilation soothing oil.',
                'service_images/rica_wax.webp',
            ),
            (
                'Hair Care & Spa',
                'Moroccan Keratin Spa',
                Decimal('1299.00'),
                50,
                'Repairing argan oil & keratin mask with steam infusion.',
                'service_images/keratin_spa.webp',
            ),
            (
                'Manicure & Pedicure',
                'Luxury Rose Pedicure',
                Decimal('699.00'),
                45,
                'Warm rose-petal soak, exfoliation scrub, cuticle care, and foot massage.',
                'service_images/classic_pedi.webp',
            ),
            (
                'Spa & Massage',
                'Aromatherapy Massage',
                Decimal('1499.00'),
                60,
                'Full-body relaxation massage using essential oils for stress relief.',
                'service_images/aroma_massage.webp',
            ),
            (
                'Makeup & Styling',
                'HD Party Makeup',
                Decimal('2499.00'),
                75,
                'Long-wear HD makeup application with hairstyling and draping.',
                'service_images/party_makeup.webp',
            ),
        ]

        for cat_name, name, price, duration, desc, image_path in services_data:
            srv, created = Service.objects.get_or_create(
                category=categories[cat_name],
                name=name,
                defaults={
                    'price': price,
                    'estimated_duration': duration,
                    'description': desc,
                    'image': image_path,
                    'is_active': True,
                },
            )
            if not created and srv.image != image_path:
                srv.image = image_path
                srv.save(update_fields=['image'])

        self.stdout.write(self.style.SUCCESS('Demo cities, categories, and services seeded.'))
