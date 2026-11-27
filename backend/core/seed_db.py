import os
import sys
import json
import django
from pathlib import Path

# Setup Django Environment to access settings and apps
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.append(str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'agrisense_project.settings')
django.setup()

from core.db_connection import get_collection, is_mongodb_connected

def seed_database():
    print("Starting database seeding process...")
    
    # 1. Seed Disease Collection
    disease_collection = get_collection('diseases')
    
    # Check current count
    existing_count = len(list(disease_collection.find()))
    
    # Read seed data from JSON
    seed_file_path = BASE_DIR / 'core' / 'data' / 'disease_data.json'
    
    if not seed_file_path.exists():
        print(f"Error: Seed file not found at {seed_file_path}")
        return
        
    with open(seed_file_path, 'r', encoding='utf-8') as f:
        disease_data = json.load(f)
        
    # Always seed to ensure database is updated with latest crops and diseases
    print(f"Seeding {len(disease_data)} crop diseases...")
    disease_collection.delete_many({})
    disease_collection.insert_many(disease_data)
    print("Disease collection successfully seeded.")
        
    print(f"Database connection type: {'MongoDB (Online)' if is_mongodb_connected() else 'JSON Fallback (Local)'}")
    print("Database seeding completed.")

if __name__ == '__main__':
    seed_database()
