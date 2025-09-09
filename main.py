# """
# Smart Tourist Safety Monitoring & Incident Response System
# Python Backend using FastAPI

# Built for SIH 2025 - Complete backend implementation with:
# - Tourist Registration & Blockchain Digital ID
# - Location Tracking & Geo-Fencing
# - SOS Panic Button System
# - AI-Based Anomaly Detection
# - Authority Dashboard APIs
# - Security & Privacy Compliance
# """

# from fastapi import FastAPI, HTTPException, Depends, status
# from fastapi.middleware.cors import CORSMiddleware
# from fastapi.middleware.trustedhost import TrustedHostMiddleware
# from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
# from contextlib import asynccontextmanager
# import uvicorn
# import os
# from dotenv import load_dotenv

# # Load environment variables
# load_dotenv()

# # Import routers
# from routers import (
#     auth, tourists, geofencing, incidents, 
#     ai_monitoring, blockchain, sos, authority
# )

# # Import middleware and utilities
# from middleware.security import SecurityMiddleware
# from middleware.rate_limiting import RateLimitMiddleware
# from config.database import init_database, close_database
# from config.redis_client import init_redis, close_redis

# # Security
# security = HTTPBearer()

# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     """Application lifespan manager"""
#     # Startup
#     print("🚀 Starting Smart Tourist Safety System...")
#     await init_database()
#     await init_redis()
#     print("✅ All systems initialized successfully!")
    
#     yield
    
#     # Shutdown
#     print("🔄 Shutting down systems...")
#     await close_database()
#     await close_redis()
#     print("✅ Shutdown complete!")

# # Create FastAPI application
# app = FastAPI(
#     title="Smart Tourist Safety Monitoring & Incident Response System",
#     description="""
#     A comprehensive backend system for **Smart Tourist Safety Monitoring & Incident Response using AI, Geo-Fencing, and Blockchain-based Digital ID** - Built for SIH 2025.
    
#     ## Features
    
#     * **Tourist Registration & Digital ID** - Blockchain-based temporary IDs
#     * **Location Tracking & Geo-Fencing** - Real-time GPS tracking with zone alerts
#     * **SOS Panic Button System** - Instant emergency response with SMS fallback
#     * **AI-Based Anomaly Detection** - Pattern monitoring and predictive alerts
#     * **Authority Dashboard APIs** - Real-time monitoring and E-FIR generation
#     * **Security & Privacy** - JWT auth, encryption, DPDP Act 2023 compliance
#     """,
#     version="1.0.0",
#     docs_url="/docs",
#     redoc_url="/redoc",
#     lifespan=lifespan
# )

# # CORS Configuration
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=[
#         os.getenv("FRONTEND_URL", "http://localhost:3000"),
#         "http://localhost:3000",
#         "http://localhost:3001"
#     ],
#     allow_credentials=True,
#     allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
#     allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
# )

# # Security Middleware
# app.add_middleware(SecurityMiddleware)

# # Rate Limiting Middleware
# app.add_middleware(RateLimitMiddleware)

# # Trusted Host Middleware
# app.add_middleware(
#     TrustedHostMiddleware, 
#     allowed_hosts=["localhost", "127.0.0.1", "*.yourdomain.com"]
# )

# # Include API routers
# app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
# app.include_router(tourists.router, prefix="/api/tourists", tags=["Tourist Management"])
# app.include_router(geofencing.router, prefix="/api/geofencing", tags=["Geo-Fencing"])
# app.include_router(incidents.router, prefix="/api/incidents", tags=["Incident Management"])
# app.include_router(ai_monitoring.router, prefix="/api/ai-monitoring", tags=["AI Monitoring"])
# app.include_router(blockchain.router, prefix="/api/blockchain", tags=["Blockchain"])
# app.include_router(sos.router, prefix="/api/sos", tags=["SOS Emergency"])
# app.include_router(authority.router, prefix="/api/authority", tags=["Authority Dashboard"])

# # Health Check Endpoint
# @app.get("/api/health", tags=["Health"])
# async def health_check():
#     """Health check endpoint"""
#     return {
#         "status": "OK",
#         "message": "Smart Tourist Safety System is running",
#         "version": "1.0.0",
#         "timestamp": "2024-01-01T00:00:00Z"
#     }

# # Root Endpoint
# @app.get("/", tags=["Root"])
# async def root():
#     """Root endpoint with system information"""
#     return {
#         "message": "Smart Tourist Safety Monitoring & Incident Response System",
#         "version": "1.0.0",
#         "docs": "/docs",
#         "health": "/api/health",
#         "features": [
#             "Tourist Registration & Blockchain Digital ID",
#             "Location Tracking & Geo-Fencing",
#             "SOS Panic Button System",
#             "AI-Based Anomaly Detection",
#             "Authority Dashboard APIs",
#             "Security & Privacy Compliance"
#         ]
#     }

# # Global Exception Handler
# @app.exception_handler(HTTPException)
# async def http_exception_handler(request, exc):
#     """Global HTTP exception handler"""
#     return {
#         "error": exc.detail,
#         "status_code": exc.status_code,
#         "timestamp": "2024-01-01T00:00:00Z"
#     }

# @app.exception_handler(Exception)
# async def general_exception_handler(request, exc):
#     """Global exception handler"""
#     return {
#         "error": "Internal Server Error",
#         "message": "Something went wrong" if os.getenv("NODE_ENV") != "development" else str(exc),
#         "status_code": 500,
#         "timestamp": "2024-01-01T00:00:00Z"
#     }

# if __name__ == "__main__":
#     # Run the application
#     uvicorn.run(
#         "main:app",
#         host="0.0.0.0",
#         port=int(os.getenv("PORT", 8000)),
#         reload=os.getenv("NODE_ENV") == "development",
#         log_level="info"
#     )


"""
Smart Tourist Safety Monitoring & Incident Response System
Python Backend using FastAPI + Supabase
"""
import sys
import os

# Ensure project root is on sys.path
sys.path.append(os.path.dirname(__file__))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.security import HTTPBearer
from contextlib import asynccontextmanager
import uvicorn
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Import routers
from routers import (
    auth, tourists, geofencing, incidents,
    ai_monitoring, blockchain, sos, authority
)

# Import middleware and utilities
from middleware.security import SecurityMiddleware
from middleware.rate_limiting import RateLimitMiddleware

# Supabase client
from supabase import create_client

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")

supabase = None

# Security
security = HTTPBearer()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    global supabase

    # Startup
    print("🚀 Starting Smart Tourist Safety System...")
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
        print("✅ Connected to Supabase successfully!")
    except Exception as e:
        print(f"❌ Supabase connection failed: {e}")
        raise

    yield

    # Shutdown
    supabase = None
    print("🔄 Shutting down systems...")
    print("✅ Shutdown complete!")


# Create FastAPI application
app = FastAPI(
    title="Smart Tourist Safety Monitoring & Incident Response System",
    description="""
    A comprehensive backend system for **Smart Tourist Safety Monitoring & Incident Response using AI, Geo-Fencing, and Blockchain-based Digital ID** - Built for SIH 2025.
    
    ## Features
    
    * **Tourist Registration & Digital ID** - Blockchain-based temporary IDs
    * **Location Tracking & Geo-Fencing** - Real-time GPS tracking with zone alerts
    * **SOS Panic Button System** - Instant emergency response with SMS fallback
    * **AI-Based Anomaly Detection** - Pattern monitoring and predictive alerts
    * **Authority Dashboard APIs** - Real-time monitoring and E-FIR generation
    * **Security & Privacy** - JWT auth, encryption, DPDP Act 2023 compliance
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        os.getenv("FRONTEND_URL", "http://localhost:3000"),
        "http://localhost:3000",
        "http://localhost:3001"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)

# Security Middleware
app.add_middleware(SecurityMiddleware)

# Rate Limiting Middleware
app.add_middleware(RateLimitMiddleware)

# Trusted Host Middleware
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "*.yourdomain.com"]
)

# Include API routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(tourists.router, prefix="/api/tourists", tags=["Tourist Management"])
app.include_router(geofencing.router, prefix="/api/geofencing", tags=["Geo-Fencing"])
app.include_router(incidents.router, prefix="/api/incidents", tags=["Incident Management"])
app.include_router(ai_monitoring.router, prefix="/api/ai-monitoring", tags=["AI Monitoring"])
app.include_router(blockchain.router, prefix="/api/blockchain", tags=["Blockchain"])
app.include_router(sos.router, prefix="/api/sos", tags=["SOS Emergency"])
app.include_router(authority.router, prefix="/api/authority", tags=["Authority Dashboard"])

# Health Check Endpoint
@app.get("/api/health", tags=["Health"])
async def health_check():
    """Health check endpoint"""
    return {
        "status": "OK",
        "message": "Smart Tourist Safety System is running",
        "version": "1.0.0",
        "timestamp": "2024-01-01T00:00:00Z"
    }

# Root Endpoint
@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with system information"""
    return {
        "message": "Smart Tourist Safety Monitoring & Incident Response System",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health",
        "features": [
            "Tourist Registration & Blockchain Digital ID",
            "Location Tracking & Geo-Fencing",
            "SOS Panic Button System",
            "AI-Based Anomaly Detection",
            "Authority Dashboard APIs",
            "Security & Privacy Compliance"
        ]
    }

# Global Exception Handler
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Global HTTP exception handler"""
    return {
        "error": exc.detail,
        "status_code": exc.status_code,
        "timestamp": "2024-01-01T00:00:00Z"
    }

@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Global exception handler"""
    return {
        "error": "Internal Server Error",
        "message": "Something went wrong" if os.getenv("NODE_ENV") != "development" else str(exc),
        "status_code": 500,
        "timestamp": "2024-01-01T00:00:00Z"
    }

if __name__ == "__main__":
    # Run the application
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=os.getenv("NODE_ENV") == "development",
        log_level="info"
    )

from config.redis import init_redis, close_redis

@asynccontextmanager
async def lifespan(app: FastAPI):
    global supabase

    print("🚀 Starting Smart Tourist Safety System...")
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
        await init_redis()
        print("✅ Connected to Supabase & Redis successfully!")
    except Exception as e:
        print(f"❌ Startup failed: {e}")
        raise

    yield

    await close_redis()
    supabase = None
    print("🔄 Shutdown complete!")
