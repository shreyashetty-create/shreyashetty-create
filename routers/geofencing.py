"""
Geofencing router for Smart Tourist Safety System
Handles location tracking, geofence zones, and safety monitoring
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
from datetime import datetime, timedelta
import math

from config.database import get_db, User, TouristProfile, LocationTracking, GeofenceZone
from schemas.geofencing import LocationUpdate, GeofenceZoneResponse, GeofenceZoneCreate, LocationResponse, GeofenceViolationResponse
from utils.security import verify_token, get_current_user_id
from utils.validators import validate_coordinates
from services.geofencing import check_geofence_violation, calculate_distance, is_point_in_polygon
from services.notifications import send_geofence_alert
from config.redis import update_tourist_location, get_tourist_location

router = APIRouter()
security = HTTPBearer()

@router.post("/update-location", response_model=LocationResponse)
async def update_tourist_location(
    location_data: LocationUpdate,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Update tourist's current location
    """
    try:
        token = credentials.credentials
        user_id = get_current_user_id(token)
        
        # Validate coordinates
        if not validate_coordinates(location_data.latitude, location_data.longitude):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid coordinates"
            )
        
        # Get user and tourist profile
        user = db.query(User).filter(User.id == user_id).first()
        if not user or user.role != "tourist":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Tourist profile required."
            )
        
        tourist_profile = db.query(TouristProfile).filter(
            TouristProfile.user_id == user_id
        ).first()
        
        if not tourist_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tourist profile not found"
            )
        
        # Check geofence violations
        violation_result = await check_geofence_violation(
            location_data.latitude, 
            location_data.longitude, 
            db
        )
        
        # Create location tracking record
        location_record = LocationTracking(
            tourist_id=tourist_profile.id,
            latitude=location_data.latitude,
            longitude=location_data.longitude,
            accuracy=location_data.accuracy,
            altitude=location_data.altitude,
            speed=location_data.speed,
            heading=location_data.heading,
            is_inside_safe_zone=violation_result["is_safe"],
            nearest_landmark=violation_result.get("nearest_landmark")
        )
        
        db.add(location_record)
        db.commit()
        db.refresh(location_record)
        
        # Update Redis cache for real-time tracking
        location_cache_data = {
            "latitude": location_data.latitude,
            "longitude": location_data.longitude,
            "timestamp": datetime.utcnow().isoformat(),
            "is_safe": violation_result["is_safe"],
            "violations": violation_result.get("violations", [])
        }
        await update_tourist_location(str(tourist_profile.id), location_cache_data)
        
        # Send alerts for violations
        if violation_result.get("violations"):
            for violation in violation_result["violations"]:
                await send_geofence_alert(
                    user.phone,
                    user.full_name,
                    violation["zone_name"],
                    violation["zone_type"]
                )
        
        return LocationResponse(
            id=str(location_record.id),
            latitude=location_record.latitude,
            longitude=location_record.longitude,
            accuracy=location_record.accuracy,
            altitude=location_record.altitude,
            speed=location_record.speed,
            heading=location_record.heading,
            timestamp=location_record.timestamp,
            is_inside_safe_zone=location_record.is_inside_safe_zone,
            nearest_landmark=location_record.nearest_landmark,
            violations=violation_result.get("violations", [])
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update location: {str(e)}"
        )

@router.get("/current-location", response_model=LocationResponse)
async def get_current_location(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get tourist's current location from cache
    """
    try:
        token = credentials.credentials
        user_id = get_current_user_id(token)
        
        # Get user and tourist profile
        user = db.query(User).filter(User.id == user_id).first()
        if not user or user.role != "tourist":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Tourist profile required."
            )
        
        tourist_profile = db.query(TouristProfile).filter(
            TouristProfile.user_id == user_id
        ).first()
        
        if not tourist_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tourist profile not found"
            )
        
        # Get location from Redis cache
        location_data = await get_tourist_location(str(tourist_profile.id))
        
        if not location_data:
            # Fallback to latest database record
            latest_location = db.query(LocationTracking).filter(
                LocationTracking.tourist_id == tourist_profile.id
            ).order_by(LocationTracking.timestamp.desc()).first()
            
            if not latest_location:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No location data found"
                )
            
            return LocationResponse(
                id=str(latest_location.id),
                latitude=latest_location.latitude,
                longitude=latest_location.longitude,
                accuracy=latest_location.accuracy,
                altitude=latest_location.altitude,
                speed=latest_location.speed,
                heading=latest_location.heading,
                timestamp=latest_location.timestamp,
                is_inside_safe_zone=latest_location.is_inside_safe_zone,
                nearest_landmark=latest_location.nearest_landmark,
                violations=[]
            )
        
        return LocationResponse(
            id="cache",
            latitude=location_data["latitude"],
            longitude=location_data["longitude"],
            accuracy=None,
            altitude=None,
            speed=None,
            heading=None,
            timestamp=datetime.fromisoformat(location_data["timestamp"]),
            is_inside_safe_zone=location_data["is_safe"],
            nearest_landmark=None,
            violations=location_data.get("violations", [])
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get current location: {str(e)}"
        )

@router.get("/geofence-zones", response_model=List[GeofenceZoneResponse])
async def get_geofence_zones(
    zone_type: Optional[str] = None,
    is_active: bool = True,
    db: Session = Depends(get_db)
):
    """
    Get all geofence zones
    """
    try:
        query = db.query(GeofenceZone)
        
        if zone_type:
            query = query.filter(GeofenceZone.zone_type == zone_type)
        
        if is_active is not None:
            query = query.filter(GeofenceZone.is_active == is_active)
        
        zones = query.all()
        
        return [
            GeofenceZoneResponse(
                id=str(zone.id),
                name=zone.name,
                zone_type=zone.zone_type,
                description=zone.description,
                coordinates=zone.coordinates,
                radius=zone.radius,
                center_lat=zone.center_lat,
                center_lng=zone.center_lng,
                is_active=zone.is_active,
                alert_level=zone.alert_level,
                created_at=zone.created_at,
                updated_at=zone.updated_at
            )
            for zone in zones
        ]
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get geofence zones: {str(e)}"
        )

@router.post("/geofence-zones", response_model=GeofenceZoneResponse)
async def create_geofence_zone(
    zone_data: GeofenceZoneCreate,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Create a new geofence zone (Authority only)
    """
    try:
        token = credentials.credentials
        user_id = get_current_user_id(token)
        
        # Check if user is authority
        user = db.query(User).filter(User.id == user_id).first()
        if not user or user.role not in ["authority", "admin"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Authority role required."
            )
        
        # Validate zone data
        if zone_data.zone_type not in ["safe", "unsafe", "restricted"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid zone type. Must be 'safe', 'unsafe', or 'restricted'"
            )
        
        if zone_data.alert_level not in ["low", "medium", "high", "critical"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid alert level. Must be 'low', 'medium', 'high', or 'critical'"
            )
        
        # Create geofence zone
        new_zone = GeofenceZone(
            name=zone_data.name,
            zone_type=zone_data.zone_type,
            description=zone_data.description,
            coordinates=zone_data.coordinates,
            radius=zone_data.radius,
            center_lat=zone_data.center_lat,
            center_lng=zone_data.center_lng,
            alert_level=zone_data.alert_level
        )
        
        db.add(new_zone)
        db.commit()
        db.refresh(new_zone)
        
        return GeofenceZoneResponse(
            id=str(new_zone.id),
            name=new_zone.name,
            zone_type=new_zone.zone_type,
            description=new_zone.description,
            coordinates=new_zone.coordinates,
            radius=new_zone.radius,
            center_lat=new_zone.center_lat,
            center_lng=new_zone.center_lng,
            is_active=new_zone.is_active,
            alert_level=new_zone.alert_level,
            created_at=new_zone.created_at,
            updated_at=new_zone.updated_at
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create geofence zone: {str(e)}"
        )

@router.get("/nearby-zones")
async def get_nearby_geofence_zones(
    latitude: float,
    longitude: float,
    radius_km: float = 5.0,
    db: Session = Depends(get_db)
):
    """
    Get geofence zones near a specific location
    """
    try:
        # Validate coordinates
        if not validate_coordinates(latitude, longitude):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid coordinates"
            )
        
        # Get all active zones
        zones = db.query(GeofenceZone).filter(GeofenceZone.is_active == True).all()
        
        nearby_zones = []
        for zone in zones:
            if zone.center_lat and zone.center_lng:
                distance = calculate_distance(
                    latitude, longitude,
                    zone.center_lat, zone.center_lng
                )
                
                if distance <= radius_km:
                    nearby_zones.append({
                        "id": str(zone.id),
                        "name": zone.name,
                        "zone_type": zone.zone_type,
                        "description": zone.description,
                        "alert_level": zone.alert_level,
                        "distance_km": round(distance, 2),
                        "center_lat": zone.center_lat,
                        "center_lng": zone.center_lng,
                        "radius": zone.radius
                    })
        
        return {
            "latitude": latitude,
            "longitude": longitude,
            "search_radius_km": radius_km,
            "nearby_zones": nearby_zones,
            "total_found": len(nearby_zones)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get nearby zones: {str(e)}"
        )

@router.get("/violations", response_model=List[GeofenceViolationResponse])
async def get_geofence_violations(
    hours: int = 24,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get geofence violations for the current tourist
    """
    try:
        token = credentials.credentials
        user_id = get_current_user_id(token)
        
        # Get user and tourist profile
        user = db.query(User).filter(User.id == user_id).first()
        if not user or user.role != "tourist":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Tourist profile required."
            )
        
        tourist_profile = db.query(TouristProfile).filter(
            TouristProfile.user_id == user_id
        ).first()
        
        if not tourist_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tourist profile not found"
            )
        
        # Get violations from the last N hours
        since_time = datetime.utcnow() - timedelta(hours=hours)
        
        violations = db.query(LocationTracking).filter(
            LocationTracking.tourist_id == tourist_profile.id,
            LocationTracking.is_inside_safe_zone == False,
            LocationTracking.timestamp >= since_time
        ).order_by(LocationTracking.timestamp.desc()).all()
        
        return [
            GeofenceViolationResponse(
                id=str(violation.id),
                latitude=violation.latitude,
                longitude=violation.longitude,
                timestamp=violation.timestamp,
                nearest_landmark=violation.nearest_landmark,
                accuracy=violation.accuracy
            )
            for violation in violations
        ]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get geofence violations: {str(e)}"
        )

@router.get("/safety-status")
async def get_safety_status(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get current safety status for tourist
    """
    try:
        token = credentials.credentials
        user_id = get_current_user_id(token)
        
        # Get user and tourist profile
        user = db.query(User).filter(User.id == user_id).first()
        if not user or user.role != "tourist":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Tourist profile required."
            )
        
        tourist_profile = db.query(TouristProfile).filter(
            TouristProfile.user_id == user_id
        ).first()
        
        if not tourist_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tourist profile not found"
            )
        
        # Get current location from cache
        location_data = await get_tourist_location(str(tourist_profile.id))
        
        # Get recent violations (last 24 hours)
        since_time = datetime.utcnow() - timedelta(hours=24)
        recent_violations = db.query(LocationTracking).filter(
            LocationTracking.tourist_id == tourist_profile.id,
            LocationTracking.is_inside_safe_zone == False,
            LocationTracking.timestamp >= since_time
        ).count()
        
        # Determine safety status
        if location_data and not location_data.get("is_safe", True):
            safety_status = "UNSAFE"
            safety_message = "You are currently in an unsafe area. Please move to a safe location."
        elif recent_violations > 0:
            safety_status = "CAUTION"
            safety_message = f"You have had {recent_violations} safety violations in the last 24 hours."
        else:
            safety_status = "SAFE"
            safety_message = "You are in a safe area. Continue to stay alert."
        
        return {
            "tourist_id": str(tourist_profile.id),
            "safety_status": safety_status,
            "safety_message": safety_message,
            "current_location": location_data,
            "recent_violations_24h": recent_violations,
            "last_updated": datetime.utcnow().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get safety status: {str(e)}"
        )
