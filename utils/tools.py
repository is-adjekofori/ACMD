from django.core.mail import send_mail
from django.utils.crypto import get_random_string
from django.conf import settings


# Helper to send OTP to email
def send_otp_to_email(user_email, subject):
    otp_code = get_random_string(length=6, allowed_chars='0123456789')
    message = f'Your OTP is: {otp_code}'
    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user_email])
    return otp_code

