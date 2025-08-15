from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from utils.choices import RoleChoices


class ToolAdminPermission(LoginRequiredMixin, UserPassesTestMixin):
	
	def test_func(self):
		return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)


class ToolPersonnelPermission(LoginRequiredMixin, UserPassesTestMixin):
	
	def test_func(self):
		return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)

