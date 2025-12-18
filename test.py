from pymongo import MongoClient

uri = "Dari ang MONGO URL"

try:
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    print("Databases:", client.list_database_names())
    print("✓ Connection successful.")
except Exception as e:
    print("✗ Connection failed:", e)
