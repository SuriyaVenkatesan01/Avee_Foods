import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import CustomerProfile


class CustomerRegistrationForm(forms.Form):
    name = forms.CharField(
        max_length=150, label='Full name',
        widget=forms.TextInput(attrs={'autocomplete': 'name'}),
    )
    email = forms.EmailField(
        label='Email address',
        widget=forms.EmailInput(attrs={'autocomplete': 'email'}),
    )
    mobile = forms.CharField(
        max_length=10, label='Mobile number',
        widget=forms.TextInput(attrs={
            'autocomplete': 'tel-national', 'inputmode': 'numeric',
            'pattern': '[6-9][0-9]{9}',
        }),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'new-password', 'minlength': '8',
        }),
    )
    confirm_password = forms.CharField(
        label='Confirm password',
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'new-password', 'minlength': '8',
        }),
    )

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        valid_characters = all(character.isalpha() or character in " .'-" for character in name)
        if len(name) < 2 or not valid_characters or sum(c.isalpha() for c in name) < 2:
            raise ValidationError('Enter a valid name using letters and common name punctuation.')
        return name

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        user_model = get_user_model()
        if (user_model.objects.filter(email__iexact=email).exists()
                or user_model.objects.filter(username__iexact=email).exists()):
            raise ValidationError('An account already uses this email address.')
        return email

    def clean_mobile(self):
        mobile = self.cleaned_data['mobile'].strip()
        if not re.fullmatch(r'[6-9]\d{9}', mobile):
            raise ValidationError('Enter a valid 10 digit Indian mobile number.')
        if CustomerProfile.objects.filter(phone=mobile).exists():
            raise ValidationError('An account already uses this mobile number.')
        return mobile

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')
        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'The passwords do not match.')

        if password and cleaned_data.get('email') and cleaned_data.get('name'):
            user_model = get_user_model()
            candidate = user_model(
                username=cleaned_data['email'],
                email=cleaned_data['email'],
                first_name=cleaned_data['name'],
            )
            try:
                validate_password(password, candidate)
            except ValidationError as error:
                self.add_error('password', error)
        return cleaned_data