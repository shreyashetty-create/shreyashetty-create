"""
Redis configuration for caching and real-time data
"""

import redis.asyncio as redis
import json
import os
from dotenv import load_dotenv

load_dotenv()

# Redis configuration
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
redis_client = None

async def init_redis():
    """Initialize Redis connection"""
    global redis_client
    try:
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        await redis_client.ping()
        print("✅ Redis connection established")
    except Exception as e:
        print(f"❌ Redis connection failed: {e}")
        raise

async def close_redis():
    """Close Redis connection"""
    global redis_client
    try:
        if redis_client:
            await redis_client.close()
        print("✅ Redis connection closed")
    except Exception as e:
        print(f"❌ Redis cleanup failed: {e}")

async def get_redis():
    """Get Redis client instance"""
    return redis_client

# Cache utility functions
async def cache_set(key: str, value: any, expire: int = 3600):
    """Set cache value with expiration"""
    if redis_client:
        await redis_client.setex(key, expire, json.dumps(value))

async def cache_get(key: str):
    """Get cache value"""
    if redis_client:
        value = await redis_client.get(key)
        return json.loads(value) if value else None
    return None

async def cache_delete(key: str):
    """Delete cache value"""
    if redis_client:
        await redis_client.delete(key)

async def cache_exists(key: str) -> bool:
    """Check if cache key exists"""
    if redis_client:
        return await redis_client.exists(key) > 0
    return False

# Real-time location tracking
async def update_tourist_location(tourist_id: str, location_data: dict):
    """Update tourist location in Redis for real-time tracking"""
    if redis_client:
        key = f"location:{tourist_id}"
        await redis_client.setex(key, 300, json.dumps(location_data))  # 5 min expiry

async def get_tourist_location(tourist_id: str):
    """Get current tourist location from Redis"""
    if redis_client:
        key = f"location:{tourist_id}"
        value = await redis_client.get(key)
        return json.loads(value) if value else None
    return None

async def get_all_active_locations():
    """Get all active tourist locations"""
    if redis_client:
        keys = await redis_client.keys("location:*")
        locations = {}
        for key in keys:
            tourist_id = key.split(":")[1]
            location_data = await redis_client.get(key)
            if location_data:
                locations[tourist_id] = json.loads(location_data)
        return locations
    return {}

# Emergency alerts
async def set_emergency_alert(tourist_id: str, alert_data: dict):
    """Set emergency alert in Redis"""
    if redis_client:
        key = f"emergency:{tourist_id}"
        await redis_client.setex(key, 1800, json.dumps(alert_data))  # 30 min expiry

async def get_emergency_alert(tourist_id: str):
    """Get emergency alert from Redis"""
    if redis_client:
        key = f"emergency:{tourist_id}"
        value = await redis_client.get(key)
        return json.loads(value) if value else None
    return None

async def clear_emergency_alert(tourist_id: str):
    """Clear emergency alert"""
    if redis_client:
        key = f"emergency:{tourist_id}"
        await redis_client.delete(key)

# Geofence violations
async def log_geofence_violation(tourist_id: str, violation_data: dict):
    """Log geofence violation"""
    if redis_client:
        key = f"geofence_violation:{tourist_id}:{int(datetime.now().timestamp())}"
        await redis_client.setex(key, 86400, json.dumps(violation_data))  # 24 hour expiry

# Rate limiting
async def check_rate_limit(identifier: str, limit: int, window: int) -> bool:
    """Check if rate limit is exceeded"""
    if redis_client:
        key = f"rate_limit:{identifier}"
        current = await redis_client.incr(key)
        if current == 1:
            await redis_client.expire(key, window)
        return current <= limit
    return True
