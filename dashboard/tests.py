from datetime import timedelta
import re
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.http import HttpResponse
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone


class ForgotPasswordOtpExpiryTests(TestCase):
	def setUp(self):
		self.user = User.objects.create_user(
			username='dashboard-admin',
			email='admin@example.com',
			password='Old-password-492!',
		)

	def test_reset_code_expires_after_one_minute(self):
		issued_at = timezone.now()
		with patch('dashboard.views.timezone.now', return_value=issued_at):
			response = self.client.post(reverse('dashboard:forgot_password'), {
				'action': 'send',
				'email': self.user.email,
			})

		self.assertEqual(response.status_code, 302)
		self.assertEqual(response.url, reverse('dashboard:forgot_password'))
		reset = self.client.session['dashboard_password_reset']
		self.assertEqual(reset['expires_at'], int(issued_at.timestamp()) + 60)
		self.assertIn('expires in 1 minute', mail.outbox[0].body)
		code = re.search(r'\b\d{6}\b', mail.outbox[0].body).group()

		with (
			patch('dashboard.views.timezone.now', return_value=issued_at + timedelta(seconds=59)),
			patch('dashboard.views.render', return_value=HttpResponse()),
		):
			response = self.client.post(reverse('dashboard:forgot_password'), {
				'action': 'verify',
				'code': code,
				'new_password': 'New-password-493!',
				'confirm_password': 'not-the-same',
			})
		self.assertEqual(response.status_code, 200)
		self.assertEqual(self.client.session['dashboard_password_reset']['attempts'], 0)

		with patch('dashboard.views.timezone.now', return_value=issued_at + timedelta(seconds=60)):
			response = self.client.post(
				reverse('dashboard:forgot_password'),
				{
					'action': 'verify',
					'code': code,
					'new_password': 'New-password-493!',
					'confirm_password': 'New-password-493!',
				},
			)
		self.assertEqual(response.status_code, 302)
		self.assertEqual(response.url, reverse('dashboard:forgot_password'))
		self.assertEqual(self.client.session['dashboard_password_reset']['attempts'], 1)
