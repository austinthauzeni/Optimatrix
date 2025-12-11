"""
Recording manager for handling recording storage and operations
"""
import os
import logging
import shutil
import tempfile
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from django.utils import timezone
from django.core.files.storage import FileSystemStorage
from django.conf import settings
from django.db import transaction

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import timer_decorator, handle_exceptions, cache_result
from shared.constants import CACHE_KEYS

from .models import (
    CallRecording, RecordingStorageLocation, RecordingPlaybackSession,
    RecordingTranscription, RecordingAIAnalysis, RecordingExportJob
)

logger = logging.getLogger(__name__)


class RecordingManager:
    """
    Main manager for recording operations
    """
    
    def __init__(self, storage_location: str = None):
        self.storage_location = storage_location
        self.default_storage = None
        self._initialize_storage()
    
    def _initialize_storage(self):
        """Initialize recording storage"""
        try:
            if self.storage_location:
                storage_config = RecordingStorageLocation.objects.get(name=self.storage_location)
                self.default_storage = self._create_storage_from_config(storage_config)
            else:
                # Get default storage location
                default_storage = RecordingStorageLocation.objects.filter(
                    is_default=True, 
                    is_active=True
                ).first()
                
                if default_storage:
                    self.default_storage = self._create_storage_from_config(default_storage)
                else:
                    # Fallback to local storage
                    recordings_root = getattr(settings, 'RECORDINGS_ROOT', 
                                            os.path.join(settings.MEDIA_ROOT, 'recordings'))
                    self.default_storage = FileSystemStorage(location=recordings_root)
                    
        except Exception as e:
            logger.error(f"Error initializing recording storage: {e}")
            # Fallback to local storage
            recordings_root = os.path.join(settings.MEDIA_ROOT, 'recordings')
            self.default_storage = FileSystemStorage(location=recordings_root)
    
    def _create_storage_from_config(self, config: RecordingStorageLocation) -> FileSystemStorage:
        """Create storage instance from configuration"""
        try:
            if config.storage_type == 'local':
                return FileSystemStorage(location=config.base_path)
            elif config.storage_type == 'network':
                # For network shares, ensure the path is accessible
                if os.path.exists(config.base_path):
                    return FileSystemStorage(location=config.base_path)
                else:
                    logger.warning(f"Network path not accessible: {config.base_path}")
                    raise Exception(f"Network path not accessible: {config.base_path}")
            else:
                # For other storage types, use local filesystem as fallback
                logger.warning(f"Storage type {config.storage_type} not fully implemented, using local")
                return FileSystemStorage(location=config.base_path)
                
        except Exception as e:
            logger.error(f"Error creating storage from config: {e}")
            # Fallback to default recordings directory
            recordings_root = os.path.join(settings.MEDIA_ROOT, 'recordings')
            return FileSystemStorage(location=recordings_root)
    
    @handle_exceptions(default_response=None)
    async def create_recording(self, call_id: str, filename: str, file_format: str = 'wav', 
                             start_time: datetime = None, **kwargs) -> Optional[CallRecording]:
        """
        Create a new recording entry
        """
        with PerformanceTimer(f"Create recording for call {call_id}"):
            try:
                if start_time is None:
                    start_time = timezone.now()
                
                # Generate file path
                file_path = self._generate_file_path(call_id, filename, file_format)
                
                recording = await CallRecording.objects.acreate(
                    call_id=call_id,
                    filename=filename,
                    file_path=file_path,
                    file_format=file_format,
                    start_time=start_time,
                    **kwargs
                )
                
                logger.info(f"Created recording entry for call {call_id}: {file_path}")
                return recording
                
            except Exception as e:
                logger.error(f"Error creating recording entry for call {call_id}: {e}")
                return None
    
    def _generate_file_path(self, call_id: str, filename: str, file_format: str) -> str:
        """Generate file path for recording"""
        try:
            # Create directory structure: YYYY/MM/DD/call_id.format
            now = timezone.now()
            date_path = now.strftime("%Y/%m/%d")
            
            if self.default_storage:
                base_path = getattr(self.default_storage, 'location', '')
                full_path = os.path.join(base_path, date_path, f"{call_id}.{file_format}")
                
                # Ensure directory exists
                os.makedirs(os.path.dirname(full_path), exist_ok=True)
                
                return full_path
            else:
                # Fallback path
                recordings_root = os.path.join(settings.MEDIA_ROOT, 'recordings')
                full_path = os.path.join(recordings_root, date_path, f"{call_id}.{file_format}")
                os.makedirs(os.path.dirname(full_path), exist_ok=True)
                return full_path
                
        except Exception as e:
            logger.error(f"Error generating file path: {e}")
            # Simple fallback
            return os.path.join('/tmp', f"{call_id}.{file_format}")
    
    @handle_exceptions(default_response=False)
    async def save_recording_file(self, recording: CallRecording, file_content: bytes) -> bool:
        """
        Save recording file to storage
        """
        try:
            if not recording.file_path:
                logger.error(f"No file path specified for recording {recording.call_id}")
                return False
            
            # Ensure directory exists
            os.makedirs(os.path.dirname(recording.file_path), exist_ok=True)
            
            # Write file
            with open(recording.file_path, 'wb') as f:
                f.write(file_content)
            
            # Update file information
            recording.file_size = len(file_content)
            recording.status = 'completed'
            recording.end_time = timezone.now()
            
            # Calculate duration if possible
            await self._update_recording_duration(recording)
            
            await recording.asave()
            
            logger.info(f"Saved recording file for call {recording.call_id}: {recording.file_path}")
            return True
            
        except Exception as e:
            logger.error(f"Error saving recording file for call {recording.call_id}: {e}")
            recording.status = 'failed'
            await recording.asave()
            return False
    
    async def _update_recording_duration(self, recording: CallRecording):
        """Update recording duration from file"""
        try:
            if recording.file_path and os.path.exists(recording.file_path):
                # Use audio metadata to get duration
                import audio_metadata
                
                metadata = audio_metadata.load(recording.file_path)
                if metadata.streaminfo.duration:
                    recording.duration = int(metadata.streaminfo.duration)
                else:
                    # Estimate duration based on file size and format
                    recording.duration = self._estimate_duration(recording)
                    
        except Exception as e:
            logger.debug(f"Error updating recording duration: {e}")
            # Estimate duration as fallback
            recording.duration = self._estimate_duration(recording)
    
    def _estimate_duration(self, recording: CallRecording) -> int:
        """Estimate recording duration based on file size and format"""
        try:
            if recording.file_format == 'wav':
                # WAV files: file_size = 44 (header) + (sample_rate * channels * bits_per_sample / 8) * duration
                # For telephony: typically 8000 Hz, 1 channel, 16 bits per sample
                if recording.file_size > 44:
                    data_size = recording.file_size - 44
                    duration = data_size / (8000 * 1 * 16 / 8)  # 16000 bytes per second
                    return int(duration)
            elif recording.file_format == 'gsm':
                # GSM: 13kbps = 1625 bytes per second
                duration = recording.file_size / 1625
                return int(duration)
            elif recording.file_format == 'mp3':
                # MP3: variable bitrate, estimate 64kbps = 8000 bytes per second
                duration = recording.file_size / 8000
                return int(duration)
                
        except Exception:
            pass
        
        return 0
    
    @handle_exceptions(default_response=None)
    async def get_recording(self, call_id: str = None, recording_id: str = None) -> Optional[CallRecording]:
        """Get recording by call ID or recording ID"""
        try:
            if call_id:
                return await CallRecording.objects.aget(call_id=call_id)
            elif recording_id:
                return await CallRecording.objects.aget(id=recording_id)
            else:
                logger.error("Either call_id or recording_id must be provided")
                return None
                
        except CallRecording.DoesNotExist:
            logger.warning(f"Recording not found: call_id={call_id}, recording_id={recording_id}")
            return None
        except Exception as e:
            logger.error(f"Error getting recording: {e}")
            return None
    
    @handle_exceptions(default_response=[])
    async def get_recordings_by_date_range(self, start_date: datetime, end_date: datetime, 
                                         queue: str = None, agent: str = None) -> List[CallRecording]:
        """Get recordings within date range"""
        try:
            query = CallRecording.objects.filter(
                start_time__range=(start_date, end_date),
                status='completed'
            )
            
            if queue:
                # Join with call session to filter by queue
                query = query.filter(call_session__queue=queue)
            
            if agent:
                # Join with call session to filter by agent
                query = query.filter(call_session__agent=agent)
            
            recordings = await query.order_by('-start_time').values()
            return list(recordings)
            
        except Exception as e:
            logger.error(f"Error getting recordings by date range: {e}")
            return []
    
    @handle_exceptions(default_response=False)
    async def delete_recording(self, recording: CallRecording, permanent: bool = False) -> bool:
        """Delete recording"""
        try:
            if permanent:
                # Delete file from storage
                if recording.file_path and os.path.exists(recording.file_path):
                    os.remove(recording.file_path)
                
                # Delete database record
                await recording.adelete()
                logger.info(f"Permanently deleted recording: {recording.call_id}")
                
            else:
                # Soft delete
                recording.status = 'deleted'
                await recording.asave()
                logger.info(f"Soft deleted recording: {recording.call_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Error deleting recording {recording.call_id}: {e}")
            return False
    
    @handle_exceptions(default_response=False)
    async def archive_recording(self, recording: CallRecording) -> bool:
        """Archive recording to long-term storage"""
        try:
            if not recording.file_path or not os.path.exists(recording.file_path):
                logger.error(f"Cannot archive recording {recording.call_id}: file not found")
                return False
            
            # Find archive storage location
            archive_storage = RecordingStorageLocation.objects.filter(
                storage_type__in=['s3', 'azure', 'gcs'],  # Cloud storage for archives
                is_active=True
            ).first()
            
            if not archive_storage:
                logger.warning("No archive storage location configured")
                return False
            
            # Generate archive path
            archive_filename = f"{recording.call_id}.{recording.file_format}"
            archive_path = self._generate_archive_path(recording, archive_filename)
            
            # Copy file to archive storage (simplified - would use cloud SDKs in production)
            if archive_storage.storage_type == 'local':
                shutil.copy2(recording.file_path, archive_path)
            else:
                # For cloud storage, this would use appropriate SDK
                logger.warning(f"Cloud storage archiving not fully implemented for {archive_storage.storage_type}")
                # Placeholder - in production, use boto3, azure-storage-blob, etc.
                shutil.copy2(recording.file_path, archive_path)
            
            # Update recording
            recording.is_archived = True
            recording.archive_path = archive_path
            await recording.asave()
            
            logger.info(f"Archived recording {recording.call_id} to {archive_path}")
            return True
            
        except Exception as e:
            logger.error(f"Error archiving recording {recording.call_id}: {e}")
            return False
    
    def _generate_archive_path(self, recording: CallRecording, filename: str) -> str:
        """Generate archive file path"""
        try:
            # Create archive directory structure
            year = recording.start_time.year
            month = recording.start_time.month
            
            if self.default_storage:
                base_path = getattr(self.default_storage, 'location', '')
                archive_base = os.path.join(base_path, 'archive', str(year), f"{month:02d}")
                archive_path = os.path.join(archive_base, filename)
                
                os.makedirs(os.path.dirname(archive_path), exist_ok=True)
                return archive_path
            else:
                # Fallback
                return os.path.join('/tmp/archive', filename)
                
        except Exception as e:
            logger.error(f"Error generating archive path: {e}")
            return f"/tmp/archive/{filename}"
    
    @handle_exceptions(default_response=None)
    async def get_recording_file(self, recording: CallRecording) -> Optional[bytes]:
        """Get recording file content"""
        try:
            if not recording.file_path or not os.path.exists(recording.file_path):
                logger.error(f"Recording file not found: {recording.file_path}")
                return None
            
            with open(recording.file_path, 'rb') as f:
                return f.read()
                
        except Exception as e:
            logger.error(f"Error reading recording file {recording.call_id}: {e}")
            return None
    
    @handle_exceptions(default_response=None)
    async def convert_recording_format(self, recording: CallRecording, target_format: str, 
                                     quality: str = 'medium') -> Optional[str]:
        """Convert recording to different format"""
        try:
            if not recording.file_path or not os.path.exists(recording.file_path):
                logger.error(f"Cannot convert recording {recording.call_id}: file not found")
                return None
            
            # Generate output path
            output_filename = f"{recording.call_id}.{target_format}"
            output_path = self._generate_file_path(recording.call_id, output_filename, target_format)
            
            # Convert using appropriate tool (simplified - would use ffmpeg in production)
            success = self._convert_audio_file(recording.file_path, output_path, target_format, quality)
            
            if success:
                logger.info(f"Converted recording {recording.call_id} to {target_format}")
                return output_path
            else:
                logger.error(f"Failed to convert recording {recording.call_id} to {target_format}")
                return None
                
        except Exception as e:
            logger.error(f"Error converting recording {recording.call_id}: {e}")
            return None
    
    def _convert_audio_file(self, input_path: str, output_path: str, target_format: str, quality: str) -> bool:
        """Convert audio file using ffmpeg (placeholder implementation)"""
        try:
            # In production, this would use subprocess to call ffmpeg
            # For now, just copy the file as a placeholder
            shutil.copy2(input_path, output_path)
            
            # Log conversion parameters
            logger.debug(f"Audio conversion: {input_path} -> {output_path} (format: {target_format}, quality: {quality})")
            
            return True
            
        except Exception as e:
            logger.error(f"Error in audio conversion: {e}")
            return False
    
    @handle_exceptions(default_response=False)
    async def update_recording_metadata(self, recording: CallRecording, metadata: Dict[str, Any]) -> bool:
        """Update recording metadata"""
        try:
            # Update fields from metadata
            if 'duration' in metadata:
                recording.duration = metadata['duration']
            if 'file_size' in metadata:
                recording.file_size = metadata['file_size']
            if 'channels' in metadata:
                recording.channels = metadata['channels']
            if 'sample_rate' in metadata:
                recording.sample_rate = metadata['sample_rate']
            if 'bit_rate' in metadata:
                recording.bit_rate = metadata['bit_rate']
            if 'quality' in metadata:
                recording.quality = metadata['quality']
            
            await recording.asave()
            return True
            
        except Exception as e:
            logger.error(f"Error updating recording metadata for {recording.call_id}: {e}")
            return False
    
    @handle_exceptions(default_response=0)
    async def get_storage_usage(self) -> Dict[str, Any]:
        """Get recording storage usage statistics"""
        try:
            total_recordings = await CallRecording.objects.filter(status='completed').acount()
            total_size = await CallRecording.objects.filter(status='completed').aggregate(
                total_size=models.Sum('file_size')
            )['total_size'] or 0
            
            # Get storage locations usage
            storage_locations = await RecordingStorageLocation.objects.filter(is_active=True).values()
            
            storage_stats = {
                'total_recordings': total_recordings,
                'total_size_bytes': total_size,
                'total_size_formatted': OptimaxUtils.format_file_size(total_size),
                'storage_locations': []
            }
            
            for location in storage_locations:
                location_stats = {
                    'name': location['name'],
                    'type': location['storage_type'],
                    'capacity_gb': location['capacity_gb'],
                    'used_space_gb': location['used_space_gb'],
                    'free_space_gb': location['free_space_gb'],
                    'usage_percentage': location['used_space_gb'] / location['capacity_gb'] * 100 if location['capacity_gb'] > 0 else 0
                }
                storage_stats['storage_locations'].append(location_stats)
            
            return storage_stats
            
        except Exception as e:
            logger.error(f"Error getting storage usage: {e}")
            return {}


class RecordingPlaybackManager:
    """
    Manager for recording playback operations
    """
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def create_playback_session(recording: CallRecording, user, user_agent: str = None, 
                                   ip_address: str = None) -> Optional[RecordingPlaybackSession]:
        """Create playback session"""
        try:
            session_id = OptimaxUtils.generate_unique_id('playback_')
            
            session = await RecordingPlaybackSession.objects.acreate(
                recording=recording,
                session_id=session_id,
                user=user,
                user_agent=user_agent,
                ip_address=ip_address,
                start_time=timezone.now(),
                total_duration=recording.duration
            )
            
            # Update recording access statistics
            recording.last_accessed = timezone.now()
            await recording.asave()
            
            logger.info(f"Created playback session {session_id} for recording {recording.call_id}")
            return session
            
        except Exception as e:
            logger.error(f"Error creating playback session: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def update_playback_session(session: RecordingPlaybackSession, duration_played: int, 
                                   action: str = None) -> bool:
        """Update playback session"""
        try:
            session.duration_played = duration_played
            session.calculate_completion()
            
            if action == 'play':
                session.play_count += 1
            elif action == 'pause':
                session.pause_count += 1
            elif action == 'seek':
                session.seek_count += 1
            elif action == 'download':
                session.download_count += 1
                # Also update recording download count
                session.recording.download_count += 1
                await session.recording.asave()
            
            session.updated_at = timezone.now()
            await session.asave()
            
            return True
            
        except Exception as e:
            logger.error(f"Error updating playback session: {e}")
            return False
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def end_playback_session(session: RecordingPlaybackSession) -> bool:
        """End playback session"""
        try:
            session.end_time = timezone.now()
            await session.asave()
            
            logger.info(f"Ended playback session {session.session_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error ending playback session: {e}")
            return False
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_user_playback_sessions(user, days: int = 30) -> List[Dict[str, Any]]:
        """Get user's playback sessions"""
        try:
            start_date = timezone.now() - timedelta(days=days)
            
            sessions = await RecordingPlaybackSession.objects.filter(
                user=user,
                start_time__gte=start_date
            ).order_by('-start_time').values(
                'session_id', 'recording__call_id', 'start_time', 'end_time',
                'duration_played', 'completion_percentage', 'play_count'
            )
            
            return list(sessions)
            
        except Exception as e:
            logger.error(f"Error getting user playback sessions: {e}")
            return []


class RecordingTranscriptionManager:
    """
    Manager for recording transcription operations
    """
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def create_transcription_job(recording: CallRecording, engine: str = 'whisper', 
                                     language: str = 'en') -> Optional[RecordingTranscription]:
        """Create transcription job"""
        try:
            transcription = await RecordingTranscription.objects.acreate(
                recording=recording,
                engine=engine,
                language=language,
                status='pending'
            )
            
            # In production, this would queue the transcription job
            # For now, we'll simulate immediate processing
            asyncio.create_task(
                RecordingTranscriptionManager._process_transcription(transcription)
            )
            
            logger.info(f"Created transcription job for recording {recording.call_id}")
            return transcription
            
        except Exception as e:
            logger.error(f"Error creating transcription job: {e}")
            return None
    
    @staticmethod
    async def _process_transcription(transcription: RecordingTranscription):
        """Process transcription (simulated)"""
        try:
            # Simulate processing time
            await asyncio.sleep(2)
            
            # Update status to completed
            transcription.status = 'completed'
            transcription.processing_time = 2
            transcription.confidence_score = 0.85
            transcription.word_count = 150  # Simulated word count
            transcription.transcription_text = "This is a simulated transcription of the call recording."
            
            await transcription.asave()
            
            # Update recording
            recording = transcription.recording
            recording.transcription_available = True
            await recording.asave()
            
            logger.info(f"Completed transcription for recording {recording.call_id}")
            
        except Exception as e:
            logger.error(f"Error processing transcription: {e}")
            transcription.status = 'failed'
            transcription.error_message = str(e)
            await transcription.asave()
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def get_transcription(recording: CallRecording) -> Optional[RecordingTranscription]:
        """Get transcription for recording"""
        try:
            return await RecordingTranscription.objects.aget(recording=recording)
        except RecordingTranscription.DoesNotExist:
            return None
        except Exception as e:
            logger.error(f"Error getting transcription: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def update_transcription_review(transcription: RecordingTranscription, user, 
                                        notes: str = None) -> bool:
        """Update transcription review status"""
        try:
            transcription.status = 'reviewed'
            transcription.reviewed_by = user
            transcription.reviewed_at = timezone.now()
            transcription.review_notes = notes
            
            await transcription.asave()
            return True
            
        except Exception as e:
            logger.error(f"Error updating transcription review: {e}")
            return False


# Global manager instance
recording_manager = RecordingManager()