"""
Storage backends for recordings
"""
import os
import logging
import boto3
import ftplib
import paramiko
from typing import Optional, IO
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from django.conf import settings

from shared.utils import handle_exceptions
from .models import RecordingStorageLocation

logger = logging.getLogger(__name__)


@deconstructible
class RecordingStorage(Storage):
    """
    Base storage class for recordings
    """
    
    def __init__(self, location=None, base_url=None):
        self.location = location
        self.base_url = base_url
    
    def _open(self, name, mode='rb'):
        """Open file for reading"""
        raise NotImplementedError
    
    def _save(self, name, content):
        """Save file"""
        raise NotImplementedError
    
    def delete(self, name):
        """Delete file"""
        raise NotImplementedError
    
    def exists(self, name):
        """Check if file exists"""
        raise NotImplementedError
    
    def listdir(self, path):
        """List directory contents"""
        raise NotImplementedError
    
    def size(self, name):
        """Get file size"""
        raise NotImplementedError
    
    def url(self, name):
        """Get file URL"""
        raise NotImplementedError
    
    def get_available_name(self, name, max_length=None):
        """Get available filename"""
        return name


class LocalRecordingStorage(RecordingStorage):
    """
    Local filesystem storage for recordings
    """
    
    def __init__(self, location=None, base_url=None):
        super().__init__(location, base_url)
        if self.location is None:
            self.location = getattr(settings, 'RECORDINGS_ROOT', 
                                  os.path.join(settings.MEDIA_ROOT, 'recordings'))
        
        # Ensure base directory exists
        os.makedirs(self.location, exist_ok=True)
    
    def _open(self, name, mode='rb'):
        try:
            file_path = self.path(name)
            return open(file_path, mode)
        except Exception as e:
            logger.error(f"Error opening file {name}: {e}")
            raise
    
    def _save(self, name, content):
        try:
            full_path = self.path(name)
            
            # Ensure directory exists
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            
            # Write file
            with open(full_path, 'wb') as f:
                for chunk in content.chunks():
                    f.write(chunk)
            
            return name
        except Exception as e:
            logger.error(f"Error saving file {name}: {e}")
            raise
    
    def delete(self, name):
        try:
            file_path = self.path(name)
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception as e:
            logger.error(f"Error deleting file {name}: {e}")
            raise
    
    def exists(self, name):
        return os.path.exists(self.path(name))
    
    def listdir(self, path):
        try:
            full_path = self.path(path)
            directories, files = [], []
            
            for entry in os.listdir(full_path):
                if os.path.isdir(os.path.join(full_path, entry)):
                    directories.append(entry)
                else:
                    files.append(entry)
            
            return directories, files
        except Exception as e:
            logger.error(f"Error listing directory {path}: {e}")
            return [], []
    
    def size(self, name):
        try:
            return os.path.getsize(self.path(name))
        except Exception as e:
            logger.error(f"Error getting size for {name}: {e}")
            return 0
    
    def path(self, name):
        return os.path.join(self.location, name)
    
    def url(self, name):
        if self.base_url is None:
            raise ValueError("This file is not accessible via a URL.")
        return os.path.join(self.base_url, name)


class S3RecordingStorage(RecordingStorage):
    """
    Amazon S3 storage for recordings
    """
    
    def __init__(self, location=None, base_url=None, **kwargs):
        super().__init__(location, base_url)
        
        self.bucket_name = kwargs.get('bucket_name')
        self.region_name = kwargs.get('region_name', 'us-east-1')
        self.access_key = kwargs.get('access_key')
        self.secret_key = kwargs.get('secret_key')
        
        # Initialize S3 client
        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region_name
        )
    
    def _open(self, name, mode='rb'):
        try:
            # For S3, we download the file to a temporary location
            import tempfile
            temp_file = tempfile.NamedTemporaryFile(delete=False)
            
            self.s3_client.download_fileobj(self.bucket_name, name, temp_file)
            temp_file.seek(0)
            
            return temp_file
        except Exception as e:
            logger.error(f"Error opening S3 file {name}: {e}")
            raise
    
    def _save(self, name, content):
        try:
            self.s3_client.upload_fileobj(content, self.bucket_name, name)
            return name
        except Exception as e:
            logger.error(f"Error saving S3 file {name}: {e}")
            raise
    
    def delete(self, name):
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=name)
        except Exception as e:
            logger.error(f"Error deleting S3 file {name}: {e}")
            raise
    
    def exists(self, name):
        try:
            self.s3_client.head_object(Bucket=self.bucket_name, Key=name)
            return True
        except:
            return False
    
    def size(self, name):
        try:
            response = self.s3_client.head_object(Bucket=self.bucket_name, Key=name)
            return response['ContentLength']
        except Exception as e:
            logger.error(f"Error getting S3 file size {name}: {e}")
            return 0
    
    def url(self, name):
        try:
            return self.s3_client.generate_presigned_url(
                'get_object',
                Params={'Bucket': self.bucket_name, 'Key': name},
                ExpiresIn=3600  # 1 hour
            )
        except Exception as e:
            logger.error(f"Error generating S3 URL for {name}: {e}")
            return ""


class FTPRecordingStorage(RecordingStorage):
    """
    FTP storage for recordings
    """
    
    def __init__(self, location=None, base_url=None, **kwargs):
        super().__init__(location, base_url)
        
        self.host = kwargs.get('host')
        self.port = kwargs.get('port', 21)
        self.username = kwargs.get('username')
        self.password = kwargs.get('password')
        self.base_path = kwargs.get('base_path', '')
        
        self.ftp = None
    
    def _connect(self):
        """Connect to FTP server"""
        try:
            self.ftp = ftplib.FTP()
            self.ftp.connect(self.host, self.port)
            self.ftp.login(self.username, self.password)
            
            if self.base_path:
                self.ftp.cwd(self.base_path)
                
        except Exception as e:
            logger.error(f"Error connecting to FTP server: {e}")
            raise
    
    def _disconnect(self):
        """Disconnect from FTP server"""
        if self.ftp:
            try:
                self.ftp.quit()
            except:
                self.ftp.close()
            finally:
                self.ftp = None
    
    def _open(self, name, mode='rb'):
        try:
            self._connect()
            
            # Download file to temporary location
            import tempfile
            temp_file = tempfile.NamedTemporaryFile(delete=False)
            
            self.ftp.retrbinary(f"RETR {name}", temp_file.write)
            temp_file.seek(0)
            
            self._disconnect()
            return temp_file
            
        except Exception as e:
            self._disconnect()
            logger.error(f"Error opening FTP file {name}: {e}")
            raise
    
    def _save(self, name, content):
        try:
            self._connect()
            
            # Ensure directory exists
            directory = os.path.dirname(name)
            if directory:
                self._ensure_ftp_path(directory)
            
            # Upload file
            self.ftp.storbinary(f"STOR {name}", content)
            self._disconnect()
            
            return name
            
        except Exception as e:
            self._disconnect()
            logger.error(f"Error saving FTP file {name}: {e}")
            raise
    
    def _ensure_ftp_path(self, path):
        """Ensure FTP directory path exists"""
        try:
            # Try to change to directory (will fail if it doesn't exist)
            original_dir = self.ftp.pwd()
            try:
                self.ftp.cwd(path)
            except:
                # Directory doesn't exist, create it
                parts = path.split('/')
                current_path = ""
                for part in parts:
                    if part:
                        current_path += f"/{part}" if current_path else part
                        try:
                            self.ftp.cwd(current_path)
                        except:
                            self.ftp.mkd(current_path)
                            self.ftp.cwd(current_path)
            
            # Return to original directory
            self.ftp.cwd(original_dir)
            
        except Exception as e:
            logger.error(f"Error ensuring FTP path {path}: {e}")
            raise
    
    def delete(self, name):
        try:
            self._connect()
            self.ftp.delete(name)
            self._disconnect()
        except Exception as e:
            self._disconnect()
            logger.error(f"Error deleting FTP file {name}: {e}")
            raise
    
    def exists(self, name):
        try:
            self._connect()
            
            try:
                self.ftp.size(name)
                exists = True
            except:
                exists = False
            
            self._disconnect()
            return exists
            
        except Exception as e:
            self._disconnect()
            logger.error(f"Error checking FTP file {name}: {e}")
            return False
    
    def size(self, name):
        try:
            self._connect()
            size = self.ftp.size(name)
            self._disconnect()
            return size
        except Exception as e:
            self._disconnect()
            logger.error(f"Error getting FTP file size {name}: {e}")
            return 0


class SFTPRecordingStorage(RecordingStorage):
    """
    SFTP storage for recordings
    """
    
    def __init__(self, location=None, base_url=None, **kwargs):
        super().__init__(location, base_url)
        
        self.host = kwargs.get('host')
        self.port = kwargs.get('port', 22)
        self.username = kwargs.get('username')
        self.password = kwargs.get('password')
        self.private_key = kwargs.get('private_key')
        self.base_path = kwargs.get('base_path', '')
        
        self.transport = None
        self.sftp = None
    
    def _connect(self):
        """Connect to SFTP server"""
        try:
            self.transport = paramiko.Transport((self.host, self.port))
            
            if self.private_key:
                # Use private key authentication
                key = paramiko.RSAKey.from_private_key_file(self.private_key)
                self.transport.connect(username=self.username, pkey=key)
            else:
                # Use password authentication
                self.transport.connect(username=self.username, password=self.password)
            
            self.sftp = paramiko.SFTPClient.from_transport(self.transport)
            
            if self.base_path:
                self.sftp.chdir(self.base_path)
                
        except Exception as e:
            logger.error(f"Error connecting to SFTP server: {e}")
            raise
    
    def _disconnect(self):
        """Disconnect from SFTP server"""
        if self.sftp:
            self.sftp.close()
        if self.transport:
            self.transport.close()
    
    def _open(self, name, mode='rb'):
        try:
            self._connect()
            
            # Download file to temporary location
            import tempfile
            temp_file = tempfile.NamedTemporaryFile(delete=False)
            
            self.sftp.getfo(name, temp_file)
            temp_file.seek(0)
            
            self._disconnect()
            return temp_file
            
        except Exception as e:
            self._disconnect()
            logger.error(f"Error opening SFTP file {name}: {e}")
            raise
    
    def _save(self, name, content):
        try:
            self._connect()
            
            # Ensure directory exists
            directory = os.path.dirname(name)
            if directory:
                self._ensure_sftp_path(directory)
            
            # Upload file
            self.sftp.putfo(content, name)
            self._disconnect()
            
            return name
            
        except Exception as e:
            self._disconnect()
            logger.error(f"Error saving SFTP file {name}: {e}")
            raise
    
    def _ensure_sftp_path(self, path):
        """Ensure SFTP directory path exists"""
        try:
            # Try to change to directory (will fail if it doesn't exist)
            original_dir = self.sftp.getcwd()
            try:
                self.sftp.chdir(path)
            except:
                # Directory doesn't exist, create it
                parts = path.split('/')
                current_path = ""
                for part in parts:
                    if part:
                        current_path += f"/{part}" if current_path else part
                        try:
                            self.sftp.chdir(current_path)
                        except:
                            self.sftp.mkdir(current_path)
                            self.sftp.chdir(current_path)
            
            # Return to original directory
            self.sftp.chdir(original_dir)
            
        except Exception as e:
            logger.error(f"Error ensuring SFTP path {path}: {e}")
            raise
    
    def delete(self, name):
        try:
            self._connect()
            self.sftp.remove(name)
            self._disconnect()
        except Exception as e:
            self._disconnect()
            logger.error(f"Error deleting SFTP file {name}: {e}")
            raise
    
    def exists(self, name):
        try:
            self._connect()
            
            try:
                self.sftp.stat(name)
                exists = True
            except:
                exists = False
            
            self._disconnect()
            return exists
            
        except Exception as e:
            self._disconnect()
            logger.error(f"Error checking SFTP file {name}: {e}")
            return False
    
    def size(self, name):
        try:
            self._connect()
            stat = self.sftp.stat(name)
            self._disconnect()
            return stat.st_size
        except Exception as e:
            self._disconnect()
            logger.error(f"Error getting SFTP file size {name}: {e}")
            return 0


class RecordingStorageFactory:
    """
    Factory for creating recording storage instances
    """
    
    @staticmethod
    @handle_exceptions(default_response=None)
    def create_storage(storage_config: RecordingStorageLocation) -> Optional[RecordingStorage]:
        """Create storage instance from configuration"""
        try:
            storage_type = storage_config.storage_type
            base_path = storage_config.base_path
            
            if storage_type == 'local':
                return LocalRecordingStorage(location=base_path)
            
            elif storage_type == 's3':
                return S3RecordingStorage(
                    location=base_path,
                    bucket_name=storage_config.bucket_name,
                    region_name=storage_config.region,
                    access_key=storage_config.username,
                    secret_key=storage_config.password
                )
            
            elif storage_type == 'ftp':
                return FTPRecordingStorage(
                    location=base_path,
                    host=storage_config.host,
                    port=storage_config.port or 21,
                    username=storage_config.username,
                    password=storage_config.password
                )
            
            elif storage_type == 'sftp':
                return SFTPRecordingStorage(
                    location=base_path,
                    host=storage_config.host,
                    port=storage_config.port or 22,
                    username=storage_config.username,
                    password=storage_config.password
                )
            
            else:
                logger.error(f"Unsupported storage type: {storage_type}")
                return None
                
        except Exception as e:
            logger.error(f"Error creating storage for {storage_config.name}: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response=None)
    def get_default_storage() -> Optional[RecordingStorage]:
        """Get default storage instance"""
        try:
            default_storage = RecordingStorageLocation.objects.filter(
                is_default=True,
                is_active=True
            ).first()
            
            if default_storage:
                return RecordingStorageFactory.create_storage(default_storage)
            else:
                # Fallback to local storage
                recordings_root = getattr(settings, 'RECORDINGS_ROOT', 
                                        os.path.join(settings.MEDIA_ROOT, 'recordings'))
                return LocalRecordingStorage(location=recordings_root)
                
        except Exception as e:
            logger.error(f"Error getting default storage: {e}")
            # Fallback to local storage
            recordings_root = os.path.join(settings.MEDIA_ROOT, 'recordings')
            return LocalRecordingStorage(location=recordings_root)