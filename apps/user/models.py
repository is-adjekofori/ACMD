from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.utils import timezone


class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """
        Create and return a superuser with an active status.
        """
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)  # Superusers are active by default

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


class RankChoices(models.TextChoices):
    AIR_VICE_MARSHAL = 'AVM', _('Air Vice Marshal')
    AIR_COMMODORE = 'AC', _('Air Commodore')
    GROUP_CAPTAIN = 'GC', _('Group Captain')
    WING_COMMANDER = 'WC', _('Wing Commander')
    SQUADRON_LEADER = 'SL', _('Squadron Leader')
    FLIGHT_LIEUTENANT = 'FL', _('Flight Lieutenant')
    FLYING_OFFICER = 'FO', _('Flying Officer')
    PILOT_OFFICER = 'PO', _('Pilot Officer')
    AIR_WARRANT_OFFICER = 'AWO', _('Air Warrant Officer')
    MASTER_WARRANT_OFFICER = 'MWO', _('Master Warrant Officer')
    WARRANT_OFFICER = 'WO', _('Warrant Officer')
    FLIGHT_SERGEANT = 'FS', _('Flight Sergeant')
    SERGEANT = 'SGT', _('Sergeant')
    CORPORAL = 'CPL', _('Corporal')
    LANCE_CORPORAL = 'LCPL', _('Lance Corporal')
    ACM_ACW = 'ACM', _('ACM/ACW')
    CIVILIAN = 'CIV', _('Civilian')


class CustomUser(AbstractBaseUser, PermissionsMixin):
    class RoleChoices(models.TextChoices):
        COMMANDER = 'C', _('Commander')
        SUPERVISOR = 'S', _('CO 27MSW')
        PERSONNEL = 'P', _('Personnel')
        REGULAR = 'R', _('Regular')

    email = models.EmailField(unique=True)
    email_verified = models.BooleanField(default=False)
    first_name = models.CharField(max_length=30)
    last_name = models.CharField(max_length=30)
    profile_image = models.ImageField(upload_to='profile_images/', blank=True, null=True)
    signature = models.ImageField(upload_to='signatures/', blank=True, null=True)
    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    deleted = models.BooleanField(default=False)
    rank = models.CharField(
        max_length=4,
        choices=RankChoices.choices,
        default=RankChoices.CIVILIAN,
    )
    role = models.CharField(
        max_length=1,
        choices=RoleChoices.choices,
        default=RoleChoices.REGULAR,
    )
    service_no =models.CharField(max_length=50, unique=True)
    date_joined = models.DateTimeField(default=timezone.now)
    approved_by = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='approved_users')

    objects = CustomUserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name', 'rank', 'role', 'service_no']

    def get_profile_image_url(self):
        if self.profile_image:
            return self.profile_image.url
        return '/media/profile_images/placeholder.png'

    def build_username(self):
        # Combine rank, first name, and last name
        if self.rank and self.first_name and self.last_name:
            username = f"{self.get_rank_display()} {self.first_name.capitalize()} {self.last_name.capitalize()}"
        else:
            username = f"{self.first_name.capitalize()} {self.last_name.capitalize()}"

        return username

    def __str__(self):
        return f"{self.get_rank_display()} {self.first_name} {self.last_name} {self.email}"

