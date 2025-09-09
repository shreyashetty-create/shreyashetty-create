"""
Authority Dashboard router for Smart Tourist Safety System
Handles authority management, monitoring, and administrative functions
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timedelta

from config.database import get_db, User, TouristProfile, AuthorityProfile, Incident, LocationTracking, GeofenceZone, AIAnalysis
from schemas.authority import AuthorityDashboardResponse, TouristOverviewResponse, EmergencyAlertResponse, SystemStatsResponse
from utils.security import verify_token, get_current_user_id
from config.redis import get_all_active_locations, get_emergency_alert

router = APIRouter()
security = HTTPBearer()

@router.get("/dashboard", response_model=AuthorityDashboardResponse)
async def get_authority_dashboard(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get authority dashboard overview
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
        
        # Get authority profile
        authority_profile = db.query(AuthorityProfile).filter(
            AuthorityProfile.user_id == user_id
        ).first()
        
        if not authority_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Authority profile not found"
            )
        
        # Get dashboard data
        dashboard_data = await get_dashboard_data(authority_profile, db)
        
        return AuthorityDashboardResponse(
            authority_id=str(authority_profile.id),
            authority_name=user.full_name,
            department=authority_profile.department,
            jurisdiction=authority_profile.jurisdiction,
            clearance_level=authority_profile.clearance_level,
            dashboard_data=dashboard_data,
            last_updated=datetime.utcnow()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get dashboard: {str(e)}"
        )

@router.get("/active-tourists", response_model=List[TouristOverviewResponse])
async def get_active_tourists(
    limit: int = 50,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get list of active tourists with their current status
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
        
        # Get active tourists (those with recent location updates)
        since_time = datetime.utcnow() - timedelta(hours=24)
        
        active_tourists = db.query(TouristProfile).join(User).filter(
            User.role == "tourist",
            User.is_active == True
        ).all()
        
        tourist_overviews = []
        
        for tourist in active_tourists:
            # Get user info
            tourist_user = db.query(User).filter(User.id == tourist.user_id).first()
            
            # Get latest location
            latest_location = db.query(LocationTracking).filter(
                LocationTracking.tourist_id == tourist.id
            ).order_by(LocationTracking.timestamp.desc()).first()
            
            # Get recent incidents
            recent_incidents = db.query(Incident).filter(
                Incident.tourist_id == tourist.id,
                Incident.created_at >= since_time
            ).count()
            
            # Get emergency status
            emergency_data = await get_emergency_alert(str(tourist.id))
            has_active_emergency = bool(emergency_data)
            
            # Calculate safety score
            safety_score = calculate_tourist_safety_score(tourist.id, db)
            
            tourist_overview = TouristOverviewResponse(
                tourist_id=str(tourist.id),
                user_id=str(tourist.user_id),
                full_name=tourist_user.full_name,
                nationality=tourist.nationality,
                is_verified=tourist.is_verified,
                has_digital_id=bool(tourist.digital_id_hash),
                current_location={
                    "latitude": latest_location.latitude if latest_location else None,
                    "longitude": latest_location.longitude if latest_location else None,
                    "timestamp": latest_location.timestamp if latest_location else None,
                    "is_safe": latest_location.is_inside_safe_zone if latest_location else None
                },
                recent_incidents_24h=recent_incidents,
                has_active_emergency=has_active_emergency,
                safety_score=safety_score,
                last_updated=datetime.utcnow()
            )
            
            tourist_overviews.append(tourist_overview)
        
        # Sort by safety score (lowest first - most attention needed)
        tourist_overviews.sort(key=lambda x: x.safety_score)
        
        return tourist_overviews[:limit]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get active tourists: {str(e)}"
        )

@router.get("/emergency-alerts", response_model=List[EmergencyAlertResponse])
async def get_emergency_alerts(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get all active emergency alerts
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
        
        # Get all active locations from Redis
        active_locations = await get_all_active_locations()
        
        emergency_alerts = []
        
        for tourist_id, location_data in active_locations.items():
            # Check if this tourist has an active emergency
            emergency_data = await get_emergency_alert(tourist_id)
            
            if emergency_data:
                # Get tourist and user info
                tourist = db.query(TouristProfile).filter(TouristProfile.id == tourist_id).first()
                if tourist:
                    tourist_user = db.query(User).filter(User.id == tourist.user_id).first()
                    
                    # Get incident details
                    incident = db.query(Incident).filter(
                        Incident.id == emergency_data.get("incident_id")
                    ).first()
                    
                    emergency_alert = EmergencyAlertResponse(
                        alert_id=emergency_data.get("incident_id"),
                        tourist_id=tourist_id,
                        tourist_name=emergency_data.get("tourist_name"),
                        incident_type=incident.incident_type if incident else "sos",
                        severity=incident.severity if incident else "critical",
                        description=emergency_data.get("description"),
                        location={
                            "latitude": emergency_data.get("latitude"),
                            "longitude": emergency_data.get("longitude")
                        },
                        timestamp=emergency_data.get("timestamp"),
                        status=emergency_data.get("status"),
                        assigned_authority=incident.assigned_authority_id if incident else None,
                        e_fir_number=incident.e_fir_number if incident else None
                    )
                    
                    emergency_alerts.append(emergency_alert)
        
        # Sort by timestamp (most recent first)
        emergency_alerts.sort(key=lambda x: x.timestamp, reverse=True)
        
        return emergency_alerts
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get emergency alerts: {str(e)}"
        )

@router.get("/system-stats", response_model=SystemStatsResponse)
async def get_system_stats(
    days_back: int = 7,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get system-wide statistics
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
        
        # Calculate date range
        since_date = datetime.utcnow() - timedelta(days=days_back)
        
        # Get system statistics
        total_tourists = db.query(TouristProfile).count()
        active_tourists = db.query(TouristProfile).join(User).filter(
            User.is_active == True
        ).count()
        
        total_incidents = db.query(Incident).filter(
            Incident.created_at >= since_date
        ).count()
        
        active_incidents = db.query(Incident).filter(
            Incident.status.in_(["reported", "acknowledged", "in_progress"]),
            Incident.created_at >= since_date
        ).count()
        
        emergency_incidents = db.query(Incident).filter(
            Incident.incident_type == "sos",
            Incident.created_at >= since_date
        ).count()
        
        # Get geofence zones
        total_zones = db.query(GeofenceZone).count()
        active_zones = db.query(GeofenceZone).filter(GeofenceZone.is_active == True).count()
        
        # Get AI analyses
        ai_analyses = db.query(AIAnalysis).filter(
            AIAnalysis.created_at >= since_date
        ).count()
        
        # Get location tracking data
        location_updates = db.query(LocationTracking).filter(
            LocationTracking.timestamp >= since_date
        ).count()
        
        # Calculate response times
        resolved_incidents = db.query(Incident).filter(
            Incident.resolved_at.isnot(None),
            Incident.created_at >= since_date
        ).all()
        
        response_times = []
        for incident in resolved_incidents:
            response_time = (incident.resolved_at - incident.created_at).total_seconds() / 3600  # hours
            response_times.append(response_time)
        
        avg_response_time = sum(response_times) / len(response_times) if response_times else 0
        
        return SystemStatsResponse(
            period_days=days_back,
            total_tourists=total_tourists,
            active_tourists=active_tourists,
            total_incidents=total_incidents,
            active_incidents=active_incidents,
            emergency_incidents=emergency_incidents,
            total_geofence_zones=total_zones,
            active_geofence_zones=active_zones,
            ai_analyses_performed=ai_analyses,
            location_updates=location_updates,
            average_response_time_hours=round(avg_response_time, 2),
            system_uptime_percentage=99.9,  # This would be calculated from actual system metrics
            generated_at=datetime.utcnow()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get system stats: {str(e)}"
        )

@router.get("/tourist/{tourist_id}/details")
async def get_tourist_details(
    tourist_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get detailed information about a specific tourist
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
        
        # Get tourist profile
        tourist = db.query(TouristProfile).filter(TouristProfile.id == tourist_id).first()
        if not tourist:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tourist not found"
            )
        
        # Get user info
        tourist_user = db.query(User).filter(User.id == tourist.user_id).first()
        
        # Get recent locations
        recent_locations = db.query(LocationTracking).filter(
            LocationTracking.tourist_id == tourist.id
        ).order_by(LocationTracking.timestamp.desc()).limit(10).all()
        
        # Get incident history
        incidents = db.query(Incident).filter(
            Incident.tourist_id == tourist.id
        ).order_by(Incident.created_at.desc()).limit(10).all()
        
        # Get AI analyses
        ai_analyses = db.query(AIAnalysis).filter(
            AIAnalysis.input_data["tourist_id"].astext == tourist_id
        ).order_by(AIAnalysis.created_at.desc()).limit(5).all()
        
        # Get emergency status
        emergency_data = await get_emergency_alert(tourist_id)
        
        return {
            "tourist_id": str(tourist.id),
            "user_info": {
                "full_name": tourist_user.full_name,
                "email": tourist_user.email,
                "phone": tourist_user.phone,
                "is_active": tourist_user.is_active,
                "created_at": tourist_user.created_at
            },
            "profile": {
                "nationality": tourist.nationality,
                "passport_number": tourist.passport_number,
                "emergency_contact": tourist.emergency_contact,
                "emergency_contact_phone": tourist.emergency_contact_phone,
                "medical_conditions": tourist.medical_conditions,
                "allergies": tourist.allergies,
                "is_verified": tourist.is_verified,
                "has_digital_id": bool(tourist.digital_id_hash),
                "blockchain_address": tourist.blockchain_address
            },
            "recent_locations": [
                {
                    "latitude": loc.latitude,
                    "longitude": loc.longitude,
                    "timestamp": loc.timestamp,
                    "is_safe": loc.is_inside_safe_zone,
                    "nearest_landmark": loc.nearest_landmark
                }
                for loc in recent_locations
            ],
            "incident_history": [
                {
                    "id": str(inc.id),
                    "type": inc.incident_type,
                    "severity": inc.severity,
                    "status": inc.status,
                    "description": inc.description,
                    "created_at": inc.created_at,
                    "e_fir_number": inc.e_fir_number
                }
                for inc in incidents
            ],
            "ai_analyses": [
                {
                    "type": analysis.analysis_type,
                    "confidence_score": analysis.confidence_score,
                    "created_at": analysis.created_at,
                    "key_findings": analysis.analysis_result.get("summary", "No summary available")
                }
                for analysis in ai_analyses
            ],
            "emergency_status": {
                "has_active_emergency": bool(emergency_data),
                "emergency_data": emergency_data
            },
            "safety_score": calculate_tourist_safety_score(tourist.id, db),
            "generated_at": datetime.utcnow().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get tourist details: {str(e)}"
        )

@router.get("/geofence-zones")
async def get_geofence_zones_authority(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get all geofence zones for authority management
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
        
        # Get all geofence zones
        zones = db.query(GeofenceZone).all()
        
        return [
            {
                "id": str(zone.id),
                "name": zone.name,
                "zone_type": zone.zone_type,
                "description": zone.description,
                "coordinates": zone.coordinates,
                "radius": zone.radius,
                "center_lat": zone.center_lat,
                "center_lng": zone.center_lng,
                "is_active": zone.is_active,
                "alert_level": zone.alert_level,
                "created_at": zone.created_at,
                "updated_at": zone.updated_at
            }
            for zone in zones
        ]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get geofence zones: {str(e)}"
        )

# Helper functions

async def get_dashboard_data(authority_profile: AuthorityProfile, db: Session) -> Dict[str, Any]:
    """Get dashboard data for authority"""
    try:
        # Get recent incidents
        since_time = datetime.utcnow() - timedelta(hours=24)
        
        recent_incidents = db.query(Incident).filter(
            Incident.created_at >= since_time
        ).count()
        
        active_incidents = db.query(Incident).filter(
            Incident.status.in_(["reported", "acknowledged", "in_progress"])
        ).count()
        
        emergency_incidents = db.query(Incident).filter(
            Incident.incident_type == "sos",
            Incident.status.in_(["reported", "acknowledged", "in_progress"])
        ).count()
        
        # Get assigned incidents
        assigned_incidents = db.query(Incident).filter(
            Incident.assigned_authority_id == authority_profile.id,
            Incident.status.in_(["acknowledged", "in_progress"])
        ).count()
        
        # Get active tourists
        active_tourists = db.query(TouristProfile).join(User).filter(
            User.is_active == True
        ).count()
        
        return {
            "recent_incidents_24h": recent_incidents,
            "active_incidents": active_incidents,
            "emergency_incidents": emergency_incidents,
            "assigned_incidents": assigned_incidents,
            "active_tourists": active_tourists,
            "department": authority_profile.department,
            "jurisdiction": authority_profile.jurisdiction
        }
        
    except Exception as e:
        print(f"Error getting dashboard data: {str(e)}")
        return {
            "recent_incidents_24h": 0,
            "active_incidents": 0,
            "emergency_incidents": 0,
            "assigned_incidents": 0,
            "active_tourists": 0,
            "department": authority_profile.department,
            "jurisdiction": authority_profile.jurisdiction
        }

def calculate_tourist_safety_score(tourist_id: str, db: Session) -> int:
    """Calculate safety score for tourist (0-100)"""
    try:
        # Get recent incidents
        since_time = datetime.utcnow() - timedelta(hours=24)
        
        recent_incidents = db.query(Incident).filter(
            Incident.tourist_id == tourist_id,
            Incident.created_at >= since_time
        ).all()
        
        # Start with base score
        safety_score = 100
        
        # Deduct points for incidents
        for incident in recent_incidents:
            if incident.severity == "critical":
                safety_score -= 40
            elif incident.severity == "high":
                safety_score -= 25
            elif incident.severity == "medium":
                safety_score -= 15
            else:
                safety_score -= 5
        
        # Get recent location violations
        unsafe_locations = db.query(LocationTracking).filter(
            LocationTracking.tourist_id == tourist_id,
            LocationTracking.is_inside_safe_zone == False,
            LocationTracking.timestamp >= since_time
        ).count()
        
        safety_score -= unsafe_locations * 2
        
        # Ensure score is between 0 and 100
        return max(0, min(100, safety_score))
        
    except Exception as e:
        print(f"Error calculating safety score: {str(e)}")
        return 50  # Default neutral score
