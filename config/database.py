"""
Database configuration and models for Smart Tourist Safety System
"""

from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, Float, Text, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.types import CHAR
from sqlalchemy.types import TypeDecorator
import uuid
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

# Database URL
#DATABASE_URL = os.getenv(postgresql://postgres:Team%40rr%40yQ6123@db.ryahyyogcryhfowznxca.supabase.co:5432/postgres, postgresql://postgres:Team%40rr%40yQ6123@db.ryahyyogcryhfowznxca.supabase.co:5432/postgres)
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:Team%40rr%40yQ6123@db.ryahyyogcryhfowznxca.supabase.co:5432/postgres"
)

# Create engine
engine = create_engine(DATABASE_URL, echo=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Cross-database UUID type (PostgreSQL UUID, SQLite CHAR(36))
class GUID(TypeDecorator):
    impl = CHAR

    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if dialect.name == "postgresql":
            return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))

# Database Models
class User(Base):
    """User model for tourists and authorities"""
    __tablename__ = "users"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, index=True, nullable=False)
    phone = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, nullable=False)  # 'tourist', 'authority', 'admin'
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    tourist_profile = relationship("TouristProfile", back_populates="user", uselist=False)
    authority_profile = relationship("AuthorityProfile", back_populates="user", uselist=False)

class TouristProfile(Base):
    """Tourist profile with additional information"""
    __tablename__ = "tourist_profiles"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    nationality = Column(String, nullable=False)
    passport_number = Column(String, nullable=True)
    emergency_contact = Column(String, nullable=False)
    emergency_contact_phone = Column(String, nullable=False)
    medical_conditions = Column(Text, nullable=True)
    allergies = Column(Text, nullable=True)
    digital_id_hash = Column(String, unique=True, nullable=True)  # Blockchain hash
    blockchain_address = Column(String, nullable=True)
    is_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="tourist_profile")
    locations = relationship("LocationTracking", back_populates="tourist")
    incidents = relationship("Incident", back_populates="tourist")

class AuthorityProfile(Base):
    """Authority profile for police, tourism officials, etc."""
    __tablename__ = "authority_profiles"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    department = Column(String, nullable=False)  # 'police', 'tourism', 'medical'
    badge_number = Column(String, nullable=True)
    jurisdiction = Column(String, nullable=False)
    clearance_level = Column(String, default="standard")  # 'standard', 'high', 'admin'
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="authority_profile")
    handled_incidents = relationship("Incident", back_populates="assigned_authority")

class LocationTracking(Base):
    """Real-time location tracking for tourists"""
    __tablename__ = "location_tracking"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tourist_id = Column(GUID(), ForeignKey("tourist_profiles.id"), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    accuracy = Column(Float, nullable=True)
    altitude = Column(Float, nullable=True)
    speed = Column(Float, nullable=True)
    heading = Column(Float, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    is_inside_safe_zone = Column(Boolean, default=True)
    nearest_landmark = Column(String, nullable=True)
    
    # Relationships
    tourist = relationship("TouristProfile", back_populates="locations")

class GeofenceZone(Base):
    """Geofence zones for safe/unsafe areas"""
    __tablename__ = "geofence_zones"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    zone_type = Column(String, nullable=False)  # 'safe', 'unsafe', 'restricted'
    description = Column(Text, nullable=True)
    coordinates = Column(JSON, nullable=False)  # Polygon coordinates
    radius = Column(Float, nullable=True)  # For circular zones
    center_lat = Column(Float, nullable=True)
    center_lng = Column(Float, nullable=True)
    is_active = Column(Boolean, default=True)
    alert_level = Column(String, default="medium")  # 'low', 'medium', 'high', 'critical'
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Incident(Base):
    """Incident reports and emergency situations"""
    __tablename__ = "incidents"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tourist_id = Column(GUID(), ForeignKey("tourist_profiles.id"), nullable=False)
    incident_type = Column(String, nullable=False)  # 'sos', 'theft', 'medical', 'lost', 'harassment'
    severity = Column(String, nullable=False)  # 'low', 'medium', 'high', 'critical'
    description = Column(Text, nullable=False)
    location_lat = Column(Float, nullable=False)
    location_lng = Column(Float, nullable=False)
    location_description = Column(String, nullable=True)
    status = Column(String, default="reported")  # 'reported', 'acknowledged', 'in_progress', 'resolved', 'closed'
    assigned_authority_id = Column(GUID(), ForeignKey("authority_profiles.id"), nullable=True)
    e_fir_number = Column(String, nullable=True)
    resolution_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    
    # Relationships
    tourist = relationship("TouristProfile", back_populates="incidents")
    assigned_authority = relationship("AuthorityProfile", back_populates="handled_incidents")
    ai_analysis = relationship("AIAnalysis", back_populates="incident", uselist=False)

class AIAnalysis(Base):
    """AI analysis results for incidents and patterns"""
    __tablename__ = "ai_analysis"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    incident_id = Column(GUID(), ForeignKey("incidents.id"), nullable=True)
    analysis_type = Column(String, nullable=False)  # 'anomaly_detection', 'pattern_analysis', 'risk_assessment'
    input_data = Column(JSON, nullable=False)
    analysis_result = Column(JSON, nullable=False)
    confidence_score = Column(Float, nullable=False)
    recommendations = Column(JSON, nullable=True)
    model_version = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    incident = relationship("Incident", back_populates="ai_analysis")

class NotificationLog(Base):
    """Log of all notifications sent"""
    __tablename__ = "notification_logs"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    recipient_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    notification_type = Column(String, nullable=False)  # 'sms', 'push', 'email', 'emergency'
    message = Column(Text, nullable=False)
    status = Column(String, default="sent")  # 'sent', 'delivered', 'failed'
    external_id = Column(String, nullable=True)  # Twilio message ID, etc.
    created_at = Column(DateTime, default=datetime.utcnow)

class SystemMetrics(Base):
    """System performance and usage metrics"""
    __tablename__ = "system_metrics"
    
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    metric_name = Column(String, nullable=False)
    metric_value = Column(Float, nullable=False)
    metric_unit = Column(String, nullable=True)
    tags = Column(JSON, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

# Database initialization functions
async def init_database():
    """Initialize database tables"""
    try:
        Base.metadata.create_all(bind=engine)
        print("✅ Database tables created successfully")
    except Exception as e:
        print(f"❌ Database initialization failed: {e}")
        raise

async def close_database():
    """Close database connections"""
    try:
        engine.dispose()
        print("✅ Database connections closed")
    except Exception as e:
        print(f"❌ Database cleanup failed: {e}")

def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
