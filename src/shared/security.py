"""
Security utilities for Optimax system
"""
import hashlib
import hmac
import secrets
import string
from typing import Optional
from django.conf import settings
from django.core.signing import Signer, BadSignature
from cryptography.fernet import Fernet
import base64

class SecurityUtils:
    """Security utility class"""
    
    @staticmethod
    def generate_secure_token(length: int = 32) -> str:
        """Generate cryptographically secure random token"""
        alphabet = string.ascii_letters + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(length))
    
    @staticmethod
    def hash_password(password: str, salt: Optional[str] = None) -> tuple:
        """Hash password with salt (using Django's built-in for now)"""
        # In production, use Django's built-in password hashing
        from django.contrib.auth.hashers import make_password, check_password
        if salt:
            # Custom implementation if needed
            return hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        else:
            return make_password(password)
    
    @staticmethod
    def verify_password(password: str, hashed_password: str) -> bool:
        """Verify password against hash"""
        from django.contrib.auth.hashers import check_password
        return check_password(password, hashed_password)
    
    @staticmethod
    def generate_api_key() -> str:
        """Generate API key for external integrations"""
        return f"opt_{SecurityUtils.generate_secure_token(32)}"
    
    @staticmethod
    def sign_data(data: str) -> str:
        """Sign data using Django's signing mechanism"""
        signer = Signer()
        return signer.sign(data)
    
    @staticmethod
    def unsign_data(signed_data: str) -> Optional[str]:
        """Unsign and verify data"""
        signer = Signer()
        try:
            return signer.unsign(signed_data)
        except BadSignature:
            return None
    
    @staticmethod
    def encrypt_string(text: str, key: Optional[str] = None) -> str:
        """Encrypt string using Fernet symmetric encryption"""
        if key is None:
            key = getattr(settings, 'ENCRYPTION_KEY', Fernet.generate_key())
        
        if isinstance(key, str):
            key = base64.urlsafe_b64encode(key.encode()[:32].ljust(32, b'\0'))
        
        fernet = Fernet(key)
        encrypted = fernet.encrypt(text.encode())
        return base64.urlsafe_b64encode(encrypted).decode()
    
    @staticmethod
    def decrypt_string(encrypted_text: str, key: Optional[str] = None) -> Optional[str]:
        """Decrypt string using Fernet symmetric encryption"""
        if key is None:
            key = getattr(settings, 'ENCRYPTION_KEY', None)
            if not key:
                return None
        
        if isinstance(key, str):
            key = base64.urlsafe_b64encode(key.encode()[:32].ljust(32, b'\0'))
        
        try:
            fernet = Fernet(key)
            decrypted = fernet.decrypt(base64.urlsafe_b64decode(encrypted_text))
            return decrypted.decode()
        except Exception:
            return None
    
    @staticmethod
    def validate_recording_path(file_path: str) -> bool:
        """Validate that recording path is secure"""
        # Prevent path traversal attacks
        if '..' in file_path or file_path.startswith('/'):
            return False
        
        # Only allow specific file extensions
        allowed_extensions = {'.wav', '.mp3', '.gsm', '.ogg'}
        file_ext = '.' + file_path.split('.')[-1].lower() if '.' in file_path else ''
        
        return file_ext in allowed_extensions
    
    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """Sanitize filename to prevent path traversal"""
        import re
        # Remove path components
        filename = re.sub(r'.*[/\\]', '', filename)
        # Remove dangerous characters
        filename = re.sub(r'[^\w\-. ]', '_', filename)
        return filename
    
    @staticmethod
    def generate_csrf_token() -> str:
        """Generate CSRF token for API calls"""
        return SecurityUtils.generate_secure_token(32)

class InputValidator:
    """Input validation for security"""
    
    @staticmethod
    def validate_phone_input(phone: str) -> bool:
        """Validate phone number input"""
        import re
        # Basic phone number validation
        pattern = r'^[\d\s\-\+\(\)]{10,20}$'
        return bool(re.match(pattern, phone))
    
    @staticmethod
    def validate_email_input(email: str) -> bool:
        """Validate email input"""
        import re
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(pattern, email))
    
    @staticmethod
    def validate_queue_name(name: str) -> bool:
        """Validate queue name for security"""
        import re
        pattern = r'^[a-zA-Z0-9_-]{1,50}$'
        return bool(re.match(pattern, name))
    
    @staticmethod
    def sanitize_sql_input(input_str: str) -> str:
        """Basic SQL injection prevention"""
        # Remove common SQL injection patterns
        dangerous_patterns = [
            r'(\b(SELECT|INSERT|UPDATE|DELETE|DROP|UNION|EXEC)\b)',
            r'(\-\-)|(\#)|(;)',
            r'(\b(OR|AND)\b\s+\d+\s*=\s*\d+)',
        ]
        
        for pattern in dangerous_patterns:
            input_str = re.sub(pattern, '', input_str, flags=re.IGNORECASE)
        
        return input_str.strip()

class AuditLogger:
    """Security audit logging"""
    
    @staticmethod
    def log_security_event(event_type: str, user: str, details: str, ip_address: str = None):
        """Log security-related events"""
        logger = logging.getLogger('security')
        log_message = f"SECURITY[{event_type}] User: {user}, IP: {ip_address}, Details: {details}"
        logger.warning(log_message)
    
    @staticmethod
    def log_failed_login(username: str, ip_address: str, reason: str = "Invalid credentials"):
        """Log failed login attempts"""
        AuditLogger.log_security_event(
            'FAILED_LOGIN',
            username,
            f"Failed login attempt: {reason}",
            ip_address
        )
    
    @staticmethod
    def log_suspicious_activity(user: str, activity: str, ip_address: str = None):
        """Log suspicious activities"""
        AuditLogger.log_security_event(
            'SUSPICIOUS_ACTIVITY',
            user,
            f"Suspicious activity detected: {activity}",
            ip_address
        )