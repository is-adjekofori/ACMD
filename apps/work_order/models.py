from django.db import models
from django.contrib.auth import get_user_model
from apps.inventory.models import AuditLog
from django.conf import settings
from utils.choices import RoleChoices, StateChoices
from django.core.mail import send_mail
from django.utils import timezone
from utils.tools import del_user

CustomUser = get_user_model()


class WorkOrder(models.Model):
	class DepartmentChoice(models.TextChoices):
		AV = 'AV', 'Avionics 43EW'
		AF = 'AF', 'Airframe 40EW'
		EG = 'EG', 'Engine 47EW'
	
	designation = models.CharField(max_length=100)
	description = models.TextField(null=True, blank=True)
	created_by = models.ForeignKey(CustomUser, on_delete=models.SET(del_user), related_name='created_work_order')
	created_at = models.DateTimeField(auto_now_add=True)
	closed_at = models.DateTimeField(null=True, blank=True)
	is_active = models.BooleanField(default=True)
	department = models.CharField(max_length=10, choices=DepartmentChoice)
	seen = models.BooleanField(default=False)
	
	def get_info(self):
		requests = getattr(self, 'collection_request')
		data = {
			'designation': self.designation,
			'total_requests': requests.count(),
			'completed_requests': requests.filter(status__in=(StateChoices.COLLECTED, StateChoices.ISSUED)).count(),
			'issued_requests': requests.filter(status=StateChoices.ISSUED).count(),
			'pending_requests': requests.filter(status__in=(StateChoices.PENDING, StateChoices.FORWARDED)).count(),
			'collected_requests': requests.filter(collect_info__isnull=False).count(),
			'rejected_requests': requests.filter(status=StateChoices.REJECTED).count(),
			'created_at': self.created_at,
			'closed_at': self.closed_at,
			'created_by': self.created_by,
			'department': self.get_department_display(),
			'description': self.description,
			'seen': self.seen,
		}
		
		return data
	
	def close_order(self):
		self.is_active = False
		self.closed_at = timezone.now()
		self.collection_request.filter(
			status__in=(StateChoices.PENDING, StateChoices.FORWARDED, StateChoices.APPROVED)).update(
			status=StateChoices.REJECTED)
		self.save(update_fields=['is_active', 'closed_at'])
		
		send_mail(
			subject=f"You Closed A Work Order",
			message=(
				f"Dear {self.created_by},\n\n"
				f"You have closed work order with ID #{self.pk}\n\n"
				f"If you didn't approve this request follow the link below:\n"
				# f"{ request.build_absolute_uri(reverse("request_detail", kwargs={"pk": self.pk}))}\n\n"
				f"Best regards,\n"
				f"Your Team"
			),
			from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
			recipient_list=[getattr(self.created_by, 'email')]
		)
		
		AuditLog(
			user=self.created_by,
			action='CLOSED',
			item=f'Closed Work Order  #{self.pk}',
			details=f"Work order of ID #{self.pk} was closed by '{str(self.created_by).upper()}'"
		)
	
	def __str__(self):
		return f'{self.designation}'
	
	@classmethod
	def get_active_order(cls):
		work_orders = cls.objects.filter(is_active=True).values('id', 'designation')
		return [('', '--------')] + [(work_order['id'], work_order['designation']) for work_order in work_orders]
