from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.contrib.auth import get_user_model

CustomUser = get_user_model()

class CustomLoginForm(forms.Form):
    email = forms.EmailField(
        max_length=255,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Password'})
    )


class CustomUserCreationForm(UserCreationForm):
    usable_password = None
    class Meta:
        model = CustomUser
        fields = ('email', 'first_name', 'last_name', 'rank', 'service_no', 'password1', 'password2')
        labels = {
            'service_no': 'Service number'
        }

class CustomUserChangeForm(UserChangeForm):
    class Meta:
        model = CustomUser
        fields = ('email', 'first_name', 'last_name', 'rank')


class CustomUserUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['email', 'first_name', 'last_name', 'rank', 'is_active']
        labels = {
            'is_active': 'Verified',
        }


class ProfileForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['email', 'profile_image', 'signature']
        widgets = {
            'profile_image': forms.ClearableFileInput(attrs={'type': 'file'}),
            'signature': forms.ClearableFileInput(attrs={'type': 'file'}),
        }
