import datetime

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from health.ml import FEATURE_COLUMNS, load_heart_dataset, parse_heart_inputs, train_and_predict
from health.models import Doctor, Feedback, Patient, Search_Data


class HeartDiseaseMLTests(TestCase):
    def test_parse_heart_inputs_exact_order_and_sex_encoding(self):
        post_male = {
            'age': '57',
            'sex': 'Male',
            'cp': '1',
            'trestbps': '130',
            'chol': '236',
            'fbs': '0',
            'restecg': '0',
            'thalach': '174',
            'exang': '0',
            'oldpeak': '1.4',
            'slope': '1',
            'ca': '1',
            'thal': '2',
        }
        parsed_male = parse_heart_inputs(post_male)
        self.assertEqual(len(parsed_male), len(FEATURE_COLUMNS))
        self.assertEqual(parsed_male, [57, 1, 1, 130, 236, 0, 0, 174, 0, 1.4, 1, 1, 2])

        post_female = dict(post_male, sex='0')
        parsed_female = parse_heart_inputs(post_female)
        self.assertEqual(parsed_female[1], 0)

    def test_parse_heart_inputs_rejects_missing_and_invalid_values(self):
        with self.assertRaises(ValueError):
            parse_heart_inputs({'age': '50'})

        with self.assertRaises(ValueError):
            parse_heart_inputs({
                'age': '-5', 'sex': '1', 'cp': '1', 'trestbps': '120',
                'chol': '200', 'fbs': '0', 'restecg': '1', 'thalach': '150',
                'exang': '0', 'oldpeak': '1.0', 'slope': '1', 'ca': '0', 'thal': '2',
            })

        with self.assertRaises(ValueError):
            parse_heart_inputs({
                'age': '50', 'sex': 'unknown', 'cp': '1', 'trestbps': '120',
                'chol': '200', 'fbs': '0', 'restecg': '1', 'thalach': '150',
                'exang': '0', 'oldpeak': '1.0', 'slope': '1', 'ca': '0', 'thal': '2',
            })

    def test_dataset_fallback_and_prediction_pipeline(self):
        df = load_heart_dataset()
        self.assertFalse(df.empty)
        for col in FEATURE_COLUMNS + ['target']:
            self.assertIn(col, df.columns)

        synthetic_sample = [57, 0, 1, 130, 236, 0, 0, 174, 0, 0.0, 1, 1, 2]
        accuracy, pred_class, confidence = train_and_predict(synthetic_sample, dataset_df=df)
        self.assertGreaterEqual(accuracy, 0.0)
        self.assertLessEqual(accuracy, 100.0)
        self.assertIn(pred_class, (0, 1))
        self.assertGreaterEqual(confidence, 0.0)
        self.assertLessEqual(confidence, 100.0)


class ApplicationFlowTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(
            username='adminuser', password='AdminPassword123!', is_staff=True, is_superuser=True
        )
        self.patient_user = User.objects.create_user(
            username='patient1', password='PatientPassword123!', first_name='Alice', last_name='Smith', email='alice@example.com'
        )
        self.patient = Patient.objects.create(
            user=self.patient_user,
            contact='9876543210',
            address='Delhi',
            dob=datetime.date(1995, 5, 10),
        )
        self.doctor_user = User.objects.create_user(
            username='doctor1', password='DoctorPassword123!', first_name='Bob', last_name='Jones', email='bob@example.com'
        )
        self.doctor = Doctor.objects.create(
            user=self.doctor_user,
            contact='9998887776',
            address='Delhi',
            category='Cardiologist',
            status=2,
        )

    def test_public_pages_render(self):
        for url_name in ('home', 'about', 'contact', 'gallery', 'login', 'login_admin', 'signup'):
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 200, f"Failed rendering {url_name}")

    def test_admin_login_invalid_credentials_does_not_crash(self):
        response = self.client.post(reverse('login_admin'), {'uname': 'wrong', 'pwd': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['error'], 'not')

    def test_admin_views_require_staff(self):
        self.client.login(username='patient1', password='PatientPassword123!')
        for url_name in ('admin_home', 'view_doctor', 'view_patient', 'view_feedback', 'add_doctor'):
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 302)

    def test_unapproved_doctor_cannot_log_in(self):
        response = self.client.post(reverse('login'), {'uname': 'doctor1', 'pwd': 'DoctorPassword123!'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['error'], 'notmember')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_approves_doctor_and_patient_searches_doctor(self):
        self.client.login(username='adminuser', password='AdminPassword123!')
        response = self.client.get(reverse('assign_status', args=[self.doctor.id]))
        self.assertEqual(response.status_code, 302)
        self.doctor.refresh_from_db()
        self.assertEqual(self.doctor.status, 1)

        self.client.logout()
        self.client.login(username='patient1', password='PatientPassword123!')
        search_resp = self.client.post(reverse('search_doctor'), {'type': 'Address', 'tex': 'Delhi'})
        self.assertEqual(search_resp.status_code, 200)
        self.assertIn(self.doctor, search_resp.context['doc'])

    def test_patient_prediction_end_to_end(self):
        self.client.login(username='patient1', password='PatientPassword123!')
        response = self.client.post(reverse('add_heartdetail'), {
            'age': '57',
            'sex': '0',
            'cp': '1',
            'trestbps': '130',
            'chol': '236',
            'fbs': '0',
            'restecg': '0',
            'thalach': '174',
            'exang': '0',
            'oldpeak': '0.0',
            'slope': '1',
            'ca': '1',
            'thal': '2',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Search_Data.objects.filter(patient=self.patient).count(), 1)

        history_resp = self.client.get(reverse('view_search_pat'))
        self.assertEqual(history_resp.status_code, 200)
        self.assertEqual(history_resp.context['data'].count(), 1)

    def test_change_password_verifies_old_password(self):
        self.client.login(username='patient1', password='PatientPassword123!')
        bad_resp = self.client.post(reverse('change_password'), {
            'pwd3': 'WrongOldPassword',
            'pwd1': 'NewPassword123!',
            'pwd2': 'NewPassword123!',
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.assertEqual(bad_resp.context['terror'], 'wrong_old')

        good_resp = self.client.post(reverse('change_password'), {
            'pwd3': 'PatientPassword123!',
            'pwd1': 'NewPassword123!',
            'pwd2': 'NewPassword123!',
        })
        self.assertEqual(good_resp.status_code, 200)
        self.assertEqual(good_resp.context['terror'], 'yes')

    def test_feedback_creation_and_str(self):
        self.client.login(username='patient1', password='PatientPassword123!')
        response = self.client.post(reverse('sent_feedback'), {'uname': 'someone_else', 'msg': 'Great tool!'})
        self.assertEqual(response.status_code, 200)
        fb = Feedback.objects.get()
        self.assertEqual(fb.user, self.patient_user)
        self.assertEqual(str(fb), 'patient1')

    def test_signup_rejects_duplicate_username(self):
        image = SimpleUploadedFile('avatar.jpg', b'fakejpegbytes', content_type='image/jpeg')
        response = self.client.post(reverse('signup'), {
            'fname': 'Test',
            'lname': 'User',
            'uname': 'patient1',
            'email': 'test@example.com',
            'pwd': 'Password123!',
            'dob': '1990-01-01',
            'contact': '1234567890',
            'add': 'Mumbai',
            'type': 'Patient',
            'image': image,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('already exists', response.context['error_message'])
