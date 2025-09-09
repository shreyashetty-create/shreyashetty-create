"""
SOS Emergency router for Smart Tourist Safety System
Handles emergency alerts, panic button, and immediate response coordination
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
from datetime import datetime, timedelta

from config.database import get_db, User, TouristProfile, Incident, AuthorityProfile
from schemas.sos import SOSAlert, SOSResponse, EmergencyContact, IncidentCreate
from utils.security import verify_token, get_current_user_id
from utils.validators import validate_coordinates, validate_incident_type, validate_severity
from services.notifications import send_emergency_sms, send_sos_alert_to_authorities
from services.geofencing import get_nearest_safe_zone, get_evacuation_route
from config.redis import set_emergency_alert, get_emergency_alert, clear_emergency_alert

router = APIRouter()
security = HTTPBearer()

@router.post("/panic-button", response_model=SOSResponse)
async def trigger_sos_alert(
    sos_data: SOSAlert,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Trigger SOS panic button alert
    """
    try:
        token = credentials.credentials
        user_id = get_current_user_id(token)
        
        # Validate coordinates if provided
        if sos_data.latitude and sos_data.longitude:
            if not validate_coordinates(sos_data.latitude, sos_data.longitude):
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
        
        # Check for existing active emergency
        existing_emergency = await get_emergency_alert(str(tourist_profile.id))
        if existing_emergency:
            # Check if it's recent (within last 5 minutes)
            emergency_time = datetime.fromisoformat(existing_emergency["timestamp"])
            if datetime.utcnow() - emergency_time < timedelta(minutes=5):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Emergency alert already active. Please wait before sending another alert."
                )
        
        # Create incident record
        incident = Incident(
            tourist_id=tourist_profile.id,
            incident_type="sos",
            severity="critical",
            description=sos_data.description or "SOS Emergency Alert - Panic Button Activated",
            location_lat=sos_data.latitude or 0.0,
            location_lng=sos_data.longitude or 0.0,
            location_description=sos_data.location_description,
            status="reported"
        )
        
        db.add(incident)
        db.commit()
        db.refresh(incident)
        
        # Set emergency alert in Redis
        emergency_data = {
            "incident_id": str(incident.id),
            "tourist_id": str(tourist_profile.id),
            "tourist_name": user.full_name,
            "latitude": sos_data.latitude,
            "longitude": sos_data.longitude,
            "description": sos_data.description,
            "timestamp": datetime.utcnow().isoformat(),
            "status": "active"
        }
        await set_emergency_alert(str(tourist_profile.id), emergency_data)
        
        # Get nearest authorities
        authorities = db.query(AuthorityProfile).filter(
            AuthorityProfile.clearance_level.in_(["high", "admin"])
        ).all()
        
        authority_phones = []
        for authority in authorities:
            authority_user = db.query(User).filter(User.id == authority.user_id).first()
            if authority_user and authority_user.phone:
                authority_phones.append(authority_user.phone)
        
        # Send emergency notifications
        location_str = f"{sos_data.latitude}, {sos_data.longitude}" if sos_data.latitude and sos_data.longitude else "Location not available"
        
        # Notify emergency contact
        if tourist_profile.emergency_contact_phone:
            await send_emergency_sms(
                tourist_profile.emergency_contact_phone,
                user.full_name,
                location_str,
                "SOS Emergency"
            )
        
        # Notify authorities
        if authority_phones:
            await send_sos_alert_to_authorities(
                authority_phones,
                user.full_name,
                location_str,
                tourist_profile.emergency_contact_phone or "Not provided"
            )
        
        # Get safety information
        nearest_safe_zone = None
        evacuation_route = None
        
        if sos_data.latitude and sos_data.longitude:
            nearest_safe_zone = get_nearest_safe_zone(sos_data.latitude, sos_data.longitude, db)
            evacuation_route = get_evacuation_route(sos_data.latitude, sos_data.longitude, db)
        
        return SOSResponse(
            incident_id=str(incident.id),
            status="reported",
            message="SOS alert sent successfully. Help is on the way.",
            emergency_contact_notified=bool(tourist_profile.emergency_contact_phone),
            authorities_notified=len(authority_phones),
            nearest_safe_zone=nearest_safe_zone,
            evacuation_route=evacuation_route,
            timestamp=datetime.utcnow()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to trigger SOS alert: {str(e)}"
        )

@router.get("/emergency-status")
async def get_emergency_status(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get current emergency status for tourist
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
        
        # Check for active emergency
        emergency_data = await get_emergency_alert(str(tourist_profile.id))
        
        if emergency_data:
            # Get incident details
            incident = db.query(Incident).filter(
                Incident.id == emergency_data["incident_id"]
            ).first()
            
            return {
                "has_active_emergency": True,
                "incident_id": emergency_data["incident_id"],
                "status": incident.status if incident else "unknown",
                "timestamp": emergency_data["timestamp"],
                "description": emergency_data["description"],
                "location": {
                    "latitude": emergency_data.get("latitude"),
                    "longitude": emergency_data.get("longitude")
                },
                "assigned_authority": incident.assigned_authority_id if incident else None,
                "e_fir_number": incident.e_fir_number if incident else None
            }
        else:
            return {
                "has_active_emergency": False,
                "message": "No active emergency alerts"
            }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get emergency status: {str(e)}"
        )

@router.post("/cancel-emergency")
async def cancel_emergency_alert(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Cancel active emergency alert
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
        
        # Check for active emergency
        emergency_data = await get_emergency_alert(str(tourist_profile.id))
        
        if not emergency_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No active emergency alert to cancel"
            )
        
        # Update incident status
        incident = db.query(Incident).filter(
            Incident.id == emergency_data["incident_id"]
        ).first()
        
        if incident:
            incident.status = "cancelled"
            incident.resolution_notes = "Emergency cancelled by tourist"
            incident.resolved_at = datetime.utcnow()
            db.commit()
        
        # Clear emergency alert from Redis
        await clear_emergency_alert(str(tourist_profile.id))
        
        return {
            "message": "Emergency alert cancelled successfully",
            "incident_id": emergency_data["incident_id"],
            "cancelled_at": datetime.utcnow().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel emergency alert: {str(e)}"
        )

@router.post("/report-incident", response_model=SOSResponse)
async def report_incident(
    incident_data: IncidentCreate,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Report a non-emergency incident
    """
    try:
        token = credentials.credentials
        user_id = get_current_user_id(token)
        
        # Validate incident data
        if not validate_incident_type(incident_data.incident_type):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid incident type"
            )
        
        if not validate_severity(incident_data.severity):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid severity level"
            )
        
        if not validate_coordinates(incident_data.location_lat, incident_data.location_lng):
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
        
        # Create incident record
        incident = Incident(
            tourist_id=tourist_profile.id,
            incident_type=incident_data.incident_type,
            severity=incident_data.severity,
            description=incident_data.description,
            location_lat=incident_data.location_lat,
            location_lng=incident_data.location_lng,
            location_description=incident_data.location_description,
            status="reported"
        )
        
        db.add(incident)
        db.commit()
        db.refresh(incident)
        
        # Send notification to authorities for high/critical severity
        if incident_data.severity in ["high", "critical"]:
            authorities = db.query(AuthorityProfile).filter(
                AuthorityProfile.clearance_level.in_(["standard", "high", "admin"])
            ).all()
            
            authority_phones = []
            for authority in authorities:
                authority_user = db.query(User).filter(User.id == authority.user_id).first()
                if authority_user and authority_user.phone:
                    authority_phones.append(authority_user.phone)
            
            if authority_phones:
                location_str = f"{incident_data.location_lat}, {incident_data.location_lng}"
                await send_emergency_sms(
                    authority_phones[0],  # Send to first authority
                    user.full_name,
                    location_str,
                    f"{incident_data.incident_type} - {incident_data.severity}"
                )
        
        return SOSResponse(
            incident_id=str(incident.id),
            status="reported",
            message="Incident reported successfully. Authorities have been notified.",
            emergency_contact_notified=False,
            authorities_notified=1 if incident_data.severity in ["high", "critical"] else 0,
            nearest_safe_zone=None,
            evacuation_route=None,
            timestamp=datetime.utcnow()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to report incident: {str(e)}"
        )

@router.get("/emergency-contacts")
async def get_emergency_contacts(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get emergency contact information for tourist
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
        
        # Get local emergency numbers (these would typically be from a database)
        local_emergency_numbers = {
            "police": "100",
            "medical": "108",
            "fire": "101",
            "tourist_helpline": "1363"
        }
        
        return {
            "personal_emergency_contact": {
                "name": tourist_profile.emergency_contact,
                "phone": tourist_profile.emergency_contact_phone
            },
            "local_emergency_numbers": local_emergency_numbers,
            "system_emergency_contact": {
                "name": "Smart Tourist Safety System",
                "phone": "+91-XXX-XXX-XXXX"  # System emergency number
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get emergency contacts: {str(e)}"
        )

@router.get("/incident-history")
async def get_incident_history(
    limit: int = 20,
    offset: int = 0,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Get incident history for tourist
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
        
        # Get incident history
        incidents = db.query(Incident).filter(
            Incident.tourist_id == tourist_profile.id
        ).order_by(Incident.created_at.desc()).offset(offset).limit(limit).all()
        
        return [
            {
                "id": str(incident.id),
                "incident_type": incident.incident_type,
                "severity": incident.severity,
                "description": incident.description,
                "status": incident.status,
                "location": {
                    "latitude": incident.location_lat,
                    "longitude": incident.location_lng,
                    "description": incident.location_description
                },
                "created_at": incident.created_at,
                "resolved_at": incident.resolved_at,
                "e_fir_number": incident.e_fir_number
            }
            for incident in incidents
        ]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get incident history: {str(e)}"
        )
