from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import redis
from app.core.config import get_settings

settings = get_settings()

# Setup PostgreSQL Connection
engine = create_engine(
    settings.DATABASE_URI, pool_pre_ping=True
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Setup Redis Connection
redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)

def test_connections():
    # Test DB Connection
    try:
        with engine.connect() as connection:
            print("connect DB OK")
    except Exception as e:
        print(f"connect DB FAILED: {e}")

    # Test Redis Connection
    try:
        redis_client.ping()
        print("connect Redis OK")
    except Exception as e:
        print(f"connect Redis FAILED: {e}")

if __name__ == "__main__":
    test_connections()
