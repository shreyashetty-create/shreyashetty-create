"""
Security middleware for Smart Tourist Safety System
Handles security headers, request validation, and threat detection
"""

from fastapi import Request, Response, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import time
import re
import hashlib
from typing import Dict, List, Optional
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from typing import Optional


load_dotenv()

class SecurityMiddleware(BaseHTTPMiddleware):
    """Security middleware for request validation and threat detection"""
    
    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.blocked_ips = set()
        self.suspicious_requests = {}
        self.rate_limit_violations = {}
        
        # Security configuration
        self.max_request_size = int(os.getenv("MAX_REQUEST_SIZE", "10485760"))  # 10MB
        self.blocked_user_agents = [
            "sqlmap", "nikto", "nmap", "masscan", "zap", "burp"
        ]
        self.suspicious_patterns = [
            r"<script[^>]*>.*?</script>",  # XSS
            r"union\s+select",  # SQL injection
            r"drop\s+table",  # SQL injection
            r"exec\s*\(",  # Command injection
            r"eval\s*\(",  # Code injection
            r"javascript:",  # XSS
            r"vbscript:",  # XSS
            r"onload\s*=",  # XSS
            r"onerror\s*=",  # XSS
        ]
    
    async def dispatch(self, request: Request, call_next):
        """Process incoming requests for security validation"""
        start_time = time.time()
        
        try:
            # Get client IP
            client_ip = self.get_client_ip(request)
            
            # Check if IP is blocked
            if client_ip in self.blocked_ips:
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"error": "Access denied", "reason": "IP blocked"}
                )
            
            # Validate request size
            if request.headers.get("content-length"):
                content_length = int(request.headers["content-length"])
                if content_length > self.max_request_size:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={"error": "Request too large"}
                    )
            
            # Check user agent
            user_agent = request.headers.get("user-agent", "").lower()
            if any(blocked_ua in user_agent for blocked_ua in self.blocked_ips):
                await self.log_suspicious_activity(client_ip, "blocked_user_agent", user_agent)
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"error": "Access denied", "reason": "Suspicious user agent"}
                )
            
            # Check for suspicious patterns in URL and headers
            suspicious_score = await self.analyze_request(request)
            if suspicious_score > 5:  # Threshold for blocking
                await self.log_suspicious_activity(client_ip, "suspicious_patterns", f"Score: {suspicious_score}")
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"error": "Access denied", "reason": "Suspicious request pattern"}
                )
            
            # Process request
            response = await call_next(request)
            
            # Add security headers
            response = self.add_security_headers(response)
            
            # Log request processing time
            process_time = time.time() - start_time
            if process_time > 5.0:  # Log slow requests
                await self.log_slow_request(request, process_time)
            
            return response
            
        except Exception as e:
            # Log security-related errors
            await self.log_security_error(request, str(e))
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"error": "Internal server error"}
            )
    
    def get_client_ip(self, request: Request) -> str:
        """Extract client IP address from request"""
        # Check for forwarded headers (proxy/load balancer)
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        # Fallback to direct connection
        if hasattr(request.client, "host"):
            return request.client.host
        
        return "unknown"
    
    async def analyze_request(self, request: Request) -> int:
        """Analyze request for suspicious patterns"""
        suspicious_score = 0
        
        # Check URL path
        url_path = str(request.url.path).lower()
        for pattern in self.suspicious_patterns:
            if re.search(pattern, url_path, re.IGNORECASE):
                suspicious_score += 2
        
        # Check query parameters
        query_params = str(request.url.query).lower()
        for pattern in self.suspicious_patterns:
            if re.search(pattern, query_params, re.IGNORECASE):
                suspicious_score += 3
        
        # Check headers
        for header_name, header_value in request.headers.items():
            header_str = f"{header_name}: {header_value}".lower()
            for pattern in self.suspicious_patterns:
                if re.search(pattern, header_str, re.IGNORECASE):
                    suspicious_score += 1
        
        # Check for excessive path traversal attempts
        if url_path.count("../") > 3:
            suspicious_score += 4
        
        # Check for suspicious file extensions
        suspicious_extensions = [".php", ".asp", ".jsp", ".exe", ".bat", ".sh"]
        if any(ext in url_path for ext in suspicious_extensions):
            suspicious_score += 2
        
        return suspicious_score
    
    def add_security_headers(self, response: Response) -> Response:
        """Add security headers to response"""
        security_headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'",
            "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
        
        for header, value in security_headers.items():
            response.headers[header] = value
        
        return response
    
    async def log_suspicious_activity(self, client_ip: str, activity_type: str, details: str):
        """Log suspicious activity"""
        timestamp = time.time()
        
        if client_ip not in self.suspicious_requests:
            self.suspicious_requests[client_ip] = []
        
        self.suspicious_requests[client_ip].append({
            "timestamp": timestamp,
            "type": activity_type,
            "details": details
        })
        
        # Clean old entries (older than 1 hour)
        cutoff_time = timestamp - 3600
        self.suspicious_requests[client_ip] = [
            req for req in self.suspicious_requests[client_ip]
            if req["timestamp"] > cutoff_time
        ]
        
        # Block IP if too many suspicious activities
        if len(self.suspicious_requests[client_ip]) > 10:
            self.blocked_ips.add(client_ip)
            print(f"🚨 IP {client_ip} blocked due to excessive suspicious activity")
    
    async def log_slow_request(self, request: Request, process_time: float):
        """Log slow requests"""
        print(f"⚠️ Slow request: {request.method} {request.url.path} took {process_time:.2f}s")
    
    async def log_security_error(self, request: Request, error: str):
        """Log security-related errors"""
        client_ip = self.get_client_ip(request)
        print(f"🚨 Security error from {client_ip}: {error}")
    
    def is_ip_blocked(self, client_ip: str) -> bool:
        """Check if IP is blocked"""
        return client_ip in self.blocked_ips
    
    def unblock_ip(self, client_ip: str) -> bool:
        """Unblock an IP address"""
        if client_ip in self.blocked_ips:
            self.blocked_ips.remove(client_ip)
            if client_ip in self.suspicious_requests:
                del self.suspicious_requests[client_ip]
            return True
        return False
    
    def get_security_stats(self) -> Dict:
        """Get security statistics"""
        return {
            "blocked_ips": len(self.blocked_ips),
            "suspicious_requests": len(self.suspicious_requests),
            "total_suspicious_activities": sum(
                len(activities) for activities in self.suspicious_requests.values()
            )
        }
