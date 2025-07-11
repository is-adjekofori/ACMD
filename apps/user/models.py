from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.utils.translation import gettext_lazy as _
from utils import choices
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


class CustomUser(AbstractBaseUser, PermissionsMixin):
    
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
        choices=choices.RankChoices.choices,
        default=choices.RankChoices.CIVILIAN,
    )
    role = models.CharField(
        max_length=3,
        choices=choices.RoleChoices,
    )
    service_no = models.CharField(max_length=50, unique=True)
    sys_user = models.CharField(max_length=3, db_index=True, choices=choices.SystemUser, default=choices.SystemUser.PartsInventory)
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
        return f"{self.get_rank_display()} {self.first_name} {self.last_name}"
    
    
    

