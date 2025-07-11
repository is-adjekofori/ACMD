from itertools import groupby
from operator import attrgetter
from django.db.models import Q
from django.core.mail import send_mail
from django.utils.crypto import get_random_string
from django.conf import settings


# Helper to send OTP to email
def send_otp_to_email(user_email, subject):
    otp_code = get_random_string(length=6, allowed_chars='0123456789')
    message = f'Your OTP is: {otp_code}'
    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user_email])
    return otp_code



def del_user(instance):
    return f'{instance} - {instance.email}'


def group_queryset_by_date(queryset):
    # Group the queryset by date
    grouped_result = {}
    count = 0
    for date, items in groupby(queryset, key=attrgetter('date')):
        grouped_result[date] = list(items)
        count += 1
        
    return grouped_result, count


def construct_search_queryset(queryset, search_map, query, search_by):
    if query:
        if search_by:
            queryset = queryset.filter(**{search_map[search_by]: query})
        else:
            _filter = Q()
            for i in search_map.values():
                _filter = _filter | Q(**{i: query})
            queryset = queryset.filter(_filter)
    print(queryset, 'here')
    return queryset