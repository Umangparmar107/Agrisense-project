from django.test import TestCase, Client
from django.urls import reverse
from core.ml_model import predict_crops, get_crop_details
from core.db_connection import get_collection, is_mongodb_connected

class AgrisenseModelTests(TestCase):
    """
    Test suite for Agrisense ML Model and Agricultural logic.
    """
    
    def test_crop_recommendation_rice(self):
        """
        Verify that typical Rice conditions recommend Rice as a top crop.
        """
        # Typical Rice conditions: N=80, P=40, K=40, pH=6.5, Temp=24, Hum=82, Rain=220
        results = predict_crops(80, 40, 40, 6.5, 24, 82, 220)
        self.assertTrue(len(results) > 0)
        
        # Best crop should be Rice
        top_crop = results[0]['crop']
        self.assertTrue(top_crop.startswith('Rice'))
        
    def test_crop_recommendation_potato(self):
        """
        Verify that typical Potato conditions recommend Potato.
        """
        # Typical Potato conditions: N=60, P=80, K=120, pH=5.5, Temp=18, Hum=75, Rain=80
        results = predict_crops(60, 80, 120, 5.5, 18, 75, 80)
        self.assertTrue(len(results) > 0)
        
        top_crop = results[0]['crop']
        self.assertTrue(top_crop.startswith('Potato'))

    def test_crop_recommendation_with_region_filter(self):
        """
        Verify that applying a region filter restricts crop suggestions.
        """
        # Under Rice typical features, but filtering for Gujarat (Botad):
        # Rice does NOT grow in Gujarat (Botad), so Rice should NOT be recommended.
        results = predict_crops(80, 40, 40, 6.5, 24, 82, 220, region="Gujarat (Botad)")
        crops = [r['crop'] for r in results]
        self.assertTrue(all('Rice' not in c for c in crops))

    def test_crop_details_fallback(self):
        """
        Verify that get_crop_details provides a fallback dictionary.
        """
        details = get_crop_details("NonExistentCrop")
        self.assertTrue(details['type'].startswith('General Crop'))

class AgrisenseDBTests(TestCase):
    """
    Test suite for database connection abstraction.
    """
    
    def test_db_collection_retrieval(self):
        """
        Verify that get_collection successfully retrieves a collection wrapper.
        """
        col = get_collection('test_collection')
        self.assertIsNotNone(col)
        
        # Test basic insert and find on collection
        test_doc = {'key': 'value'}
        res = col.insert_one(test_doc)
        self.assertIsNotNone(res.inserted_id)
        
        found = col.find_one({'key': 'value'})
        self.assertIsNotNone(found)
        self.assertEqual(found['key'], 'value')
        
        # Cleanup
        col.delete_many({'key': 'value'})

class AgrisenseWebRoutingTests(TestCase):
    """
    Test suite for checking web page loading and routing.
    """
    
    def setUp(self):
        self.client = Client()

    def test_landing_page_load(self):
        """
        Verify that the landing/home page loads successfully.
        """
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AI-Powered Smart")

    def test_login_page_load(self):
        """
        Verify that the login page loads successfully.
        """
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome Back Farmer")

    def test_signup_page_load(self):
        """
        Verify that the signup page loads successfully.
        """
        response = self.client.get(reverse('signup'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Register a Farmer Account")
        
    def test_dashboard_redirects_unauthenticated(self):
        """
        Verify that accessing the dashboard redirects to login for unauthenticated users.
        """
        response = self.client.get(reverse('dashboard'))
        # Should redirect to login
        self.assertEqual(response.status_code, 302)

    def test_signup_password_validation_fails_short(self):
        """
        Verify that user creation fails if the password is too short.
        """
        response = self.client.post(reverse('signup'), {
            'username': 'testfarmer',
            'email': 'farmer@test.com',
            'password': 'Short1!',
            'confirm_password': 'Short1!'
        })
        self.assertContains(response, "Password must be 8–20 characters long.")

    def test_signup_password_validation_fails_no_capital(self):
        """
        Verify that user creation fails if the password has no capital letter.
        """
        response = self.client.post(reverse('signup'), {
            'username': 'testfarmer',
            'email': 'farmer@test.com',
            'password': 'nocapital1!',
            'confirm_password': 'nocapital1!'
        })
        self.assertContains(response, "Password must contain at least one uppercase letter.")

    def test_signup_password_validation_fails_no_special(self):
        """
        Verify that user creation fails if the password has no number.
        """
        response = self.client.post(reverse('signup'), {
            'username': 'testfarmer',
            'email': 'farmer@test.com',
            'password': 'NoNumberHere!',
            'confirm_password': 'NoNumberHere!'
        })
        self.assertContains(response, "Password must contain at least one number.")

