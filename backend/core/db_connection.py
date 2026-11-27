import os
import json
import logging
from pathlib import Path
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

# Configure logger
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
FALLBACK_DATA_DIR = BASE_DIR / 'core' / 'data'
FALLBACK_DATA_DIR.mkdir(parents=True, exist_ok=True)

# Connection parameters
MONGODB_URI = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
DB_NAME = os.getenv('MONGODB_DB_NAME', 'agrisense')

# Database client variables
client = None
db = None
USE_FALLBACK = False

# Try to connect to MongoDB
try:
    # Set a short timeout (e.g., 2 seconds) so it doesn't hang the app load
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=2000)
    # Check if the server is available
    client.admin.command('ping')
    db = client[DB_NAME]
    logger.info("Successfully connected to MongoDB.")
except (ConnectionFailure, ServerSelectionTimeoutError, Exception) as e:
    logger.warning(f"Could not connect to MongoDB: {e}. Falling back to local JSON database storage.")
    USE_FALLBACK = True
    client = None
    db = None

class JSONFallbackCollection:
    """
    A lightweight wrapper that emulates basic PyMongo collection behavior
    using local JSON files.
    """
    def __init__(self, collection_name):
        self.file_path = FALLBACK_DATA_DIR / f"{collection_name}.json"
        if not self.file_path.exists():
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump([], f, ensure_ascii=False, indent=4)

    def _read_data(self):
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return []

    def _write_data(self, data):
        try:
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            return True
        except Exception:
            return False

    def find(self, query=None):
        data = self._read_data()
        if not query:
            return data
        
        results = []
        for doc in data:
            match = True
            for k, v in query.items():
                if doc.get(k) != v:
                    match = False
                    break
            if match:
                results.append(doc)
        return results

    def find_one(self, query=None):
        results = self.find(query)
        return results[0] if results else None

    def insert_one(self, document):
        data = self._read_data()
        # Emulate MongoDB ObjectId / ID if not present
        if '_id' not in document:
            from uuid import uuid4
            document['_id'] = str(uuid4())
        data.append(document)
        self._write_data(data)
        
        class InsertResult:
            def __init__(self, inserted_id):
                self.inserted_id = inserted_id
        return InsertResult(document['_id'])

    def insert_many(self, documents):
        data = self._read_data()
        inserted_ids = []
        for doc in documents:
            if '_id' not in doc:
                from uuid import uuid4
                doc['_id'] = str(uuid4())
            data.append(doc)
            inserted_ids.append(doc['_id'])
        self._write_data(data)
        
        class InsertManyResult:
            def __init__(self, inserted_ids):
                self.inserted_ids = inserted_ids
        return InsertManyResult(inserted_ids)

    def delete_many(self, query=None):
        if not query:
            self._write_data([])
            return
        data = self._read_data()
        new_data = []
        for doc in data:
            match = True
            for k, v in query.items():
                if doc.get(k) != v:
                    match = False
                    break
            if not match:
                new_data.append(doc)
        self._write_data(new_data)

def get_collection(collection_name):
    """
    Returns a PyMongo collection or a JSONFallbackCollection if MongoDB is down.
    """
    if USE_FALLBACK or db is None:
        return JSONFallbackCollection(collection_name)
    else:
        return db[collection_name]

def is_mongodb_connected():
    return not USE_FALLBACK and db is not None
