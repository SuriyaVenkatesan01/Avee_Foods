import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import CustomerRegistrationForm
from .models import CustomerProfile


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class CustomerRegistrationTests(TestCase):
	password = 'River-Market-82!Sun'

	def registration_data(self, **overrides):
		data = {
			'name': 'Jamie Doe',
			'email': 'jamie@example.com',
			'mobile': '9876543210',
			'password': self.password,
			'confirm_password': self.password,
		}
		data.update(overrides)
		return data

	@override_settings(STORAGES={
		'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
		'staticfiles': {
			'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
		},
	})
	def test_registration_page_renders_all_requested_fields(self):
		response = self.client.get(reverse('website:register'))

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Full name')
		self.assertContains(response, 'Email address')
		self.assertContains(response, 'Mobile number')
		self.assertContains(response, 'Password')
		self.assertContains(response, 'Confirm password')

	def test_registration_rejects_invalid_fields(self):
		form = CustomerRegistrationForm(self.registration_data(
			name='Jamie123',
			email='not-an-email',
			mobile='12345',
		))

		self.assertFalse(form.is_valid())
		self.assertIn('name', form.errors)
		self.assertIn('email', form.errors)
		self.assertIn('mobile', form.errors)

		weak_password_form = CustomerRegistrationForm(self.registration_data(
			password='password',
			confirm_password='password',
		))
		self.assertFalse(weak_password_form.is_valid())
		self.assertIn('password', weak_password_form.errors)

		mismatched_form = CustomerRegistrationForm(self.registration_data(
			confirm_password='not-the-same',
		))
		self.assertFalse(mismatched_form.is_valid())
		self.assertIn('confirm_password', mismatched_form.errors)

	def test_registration_rejects_duplicate_email_and_mobile(self):
		user_model = get_user_model()
		existing = user_model.objects.create_user(
			username='existing@example.com',
			email='existing@example.com',
			password=self.password,
		)
		CustomerProfile.objects.create(user=existing, phone='9123456789')

		form = CustomerRegistrationForm(self.registration_data(
			email='existing@example.com',
			mobile='9123456789',
		))

		self.assertFalse(form.is_valid())
		self.assertIn('email', form.errors)
		self.assertIn('mobile', form.errors)

	def test_account_is_created_only_after_email_code_verification(self):
		user_model = get_user_model()
		register_url = reverse('website:register')
		response = self.client.post(register_url, {
			**self.registration_data(),
			'action': 'send',
		})

		self.assertEqual(response.status_code, 302)
		self.assertEqual(response.url, register_url)
		self.assertFalse(user_model.objects.filter(email='jamie@example.com').exists())
		pending = self.client.session['customer_registration_pending']
		self.assertNotEqual(pending['password_hash'], self.password)
		code = re.search(r'\b\d{6}\b', mail.outbox[0].body).group()

		response = self.client.post(register_url, {'action': 'verify', 'code': code})

		self.assertEqual(response.status_code, 302)
		self.assertEqual(response.url, reverse('website:home'))
		user = user_model.objects.get(email='jamie@example.com')
		self.assertEqual(user.first_name, 'Jamie Doe')
		self.assertTrue(user.check_password(self.password))
		self.assertEqual(user.customer_profile.phone, '9876543210')
		self.assertEqual(self.client.session['_auth_user_id'], str(user.pk))

# Create your tests here.
