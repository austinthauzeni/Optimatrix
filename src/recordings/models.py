"""
Database models for recordings management
"""
import uuid
import os
from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
from django.core.files.storage import FileSystemStorage
from django.conf import settings

class RecordingStorage(FileSystemStorage):
    """
    Custom storage for recordings
    """
    def __init__(self, location=None, base_url=None):
        if location is None:
            location = getattr(settings, 'RECORDINGS_ROOT', os.path.join(settings.MEDIA_ROOT, 'recordings'))
        super().__init__(location, base_url)
    
    def get_available_name(self, name, max_length=None):
        """
        Override to prevent file overwriting
        """
        if self.exists(name):
            # Add timestamp to avoid conflicts
            base, ext = os.path.splitext(name)
            timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")
            name = f"{base}_{timestamp}{ext}"
        return super().get_available_name(name, max_length)


class CallRecording(models.Model):
    """
    Stores call recording information
    """
    FORMAT_CHOICES = [
        ('wav', 'WAV'),
        ('mp3', 'MP3'),
        ('gsm', 'GSM'),
        ('ogg', 'OGG'),
        ('sln', 'SLN'),
        ('alaw', 'ALAW'),
        ('ulaw', 'ULAW'),
    ]
    
    QUALITY_CHOICES = [
        ('low', 'Low Quality'),
        ('medium', 'Medium Quality'),
        ('high', 'High Quality'),
        ('best', 'Best Quality'),
    ]
    
    STATUS_CHOICES = [
        ('recording', 'Recording'),
        ('completed', 'Completed'),
        ('processing', 'Processing'),
        ('ready', 'Ready'),
        ('failed', 'Failed'),
        ('deleted', 'Deleted'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    call_id = models.CharField(max_length=100, unique=True, db_index=True)
    call_session = models.ForeignKey('queue_processor.CallSession', on_delete=models.CASCADE, 
                                   null=True, blank=True, db_index=True)
    filename = models.CharField(max_length=500, db_index=True)
    file_path = models.CharField(max_length=1000, null=True, blank=True)
    file_format = models.CharField(max_length=10, choices=FORMAT_CHOICES, default='wav', db_index=True)
    file_size = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])  # in bytes
    duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    quality = models.CharField(max_length=20, choices=QUALITY_CHOICES, default='medium')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='recording', db_index=True)
    
    # Recording metadata
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(null=True, blank=True, db_index=True)
    channels = models.IntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(2)])
    sample_rate = models.IntegerField(default=8000, validators=[MinValueValidator(8000)])
    bit_rate = models.IntegerField(default=64, validators=[MinValueValidator(8)])  # kbps
    
    # Storage information
    storage_path = models.CharField(max_length=1000, null=True, blank=True)
    storage_backend = models.CharField(max_length=100, default='local')
    is_archived = models.BooleanField(default=False, db_index=True)
    archive_path = models.CharField(max_length=1000, null=True, blank=True)
    
    # Access control
    is_public = models.BooleanField(default=False)
    access_key = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    download_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    last_accessed = models.DateTimeField(null=True, blank=True)
    
    # Processing information
    transcription_available = models.BooleanField(default=False)
    transcription_path = models.CharField(max_length=1000, null=True, blank=True)
    ai_analysis_available = models.BooleanField(default=False)
    ai_analysis_data = models.JSONField(null=True, blank=True)
    
    # System fields
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'call_recordings'
        indexes = [
            models.Index(fields=['call_id', 'status']),
            models.Index(fields=['start_time', 'status']),
            models.Index(fields=['file_format', 'status']),
            models.Index(fields=['is_archived', 'created_at']),
        ]
        ordering = ['-start_time']
        verbose_name = 'Call Recording'
        verbose_name_plural = 'Call Recordings'
    
    def __str__(self):
        return f"{self.call_id} - {self.filename} - {self.status}"
    
    @property
    def file_exists(self):
        """Check if recording file exists"""
        if self.file_path and os.path.exists(self.file_path):
            return True
        return False
    
    @property
    def formatted_file_size(self):
        """Get formatted file size"""
        from shared.utils import OptimaxUtils
        return OptimaxUtils.format_file_size(self.file_size)
    
    @property
    def formatted_duration(self):
        """Get formatted duration"""
        from shared.utils import OptimaxUtils
        return OptimaxUtils.format_duration(self.duration)
    
    @property
    def download_url(self):
        """Get download URL"""
        from django.urls import reverse
        return reverse('recordings:download', kwargs={'recording_id': str(self.id)})
    
    @property
    def playback_url(self):
        """Get playback URL"""
        from django.urls import reverse
        return reverse('recordings:play', kwargs={'recording_id': str(self.id)})
    
    def update_file_info(self):
        """Update file information from disk"""
        if self.file_path and os.path.exists(self.file_path):
            try:
                import wave
                import audio_metadata
                
                # Get file size
                self.file_size = os.path.getsize(self.file_path)
                
                # Try to get audio metadata
                try:
                    metadata = audio_metadata.load(self.file_path)
                    self.duration = int(metadata.streaminfo.duration) if metadata.streaminfo.duration else 0
                    self.sample_rate = metadata.streaminfo.sample_rate
                    self.bit_rate = metadata.streaminfo.bitrate // 1000 if metadata.streaminfo.bitrate else 64
                    self.channels = metadata.streaminfo.channels
                except:
                    # Fallback for WAV files
                    if self.file_format == 'wav':
                        with wave.open(self.file_path, 'rb') as wav_file:
                            self.duration = int(wav_file.getnframes() / wav_file.getframerate())
                            self.sample_rate = wav_file.getframerate()
                            self.channels = wav_file.getnchannels()
                            self.bit_rate = 64  # Default for telephony
                
                self.save()
                
            except Exception as e:
                print(f"Error updating file info: {e}")


class RecordingStorageLocation(models.Model):
    """
    Configures recording storage locations
    """
    STORAGE_TYPE_CHOICES = [
        ('local', 'Local Filesystem'),
        ('network', 'Network Share'),
        ('s3', 'Amazon S3'),
        ('azure', 'Azure Blob Storage'),
        ('gcs', 'Google Cloud Storage'),
        ('ftp', 'FTP Server'),
        ('sftp', 'SFTP Server'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True, db_index=True)
    storage_type = models.CharField(max_length=20, choices=STORAGE_TYPE_CHOICES, default='local', db_index=True)
    base_path = models.CharField(max_length=500)
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    capacity_gb = models.IntegerField(default=100, validators=[MinValueValidator(1)])
    used_space_gb = models.FloatField(default=0, validators=[MinValueValidator(0)])
    free_space_gb = models.FloatField(default=100, validators=[MinValueValidator(0)])
    
    # Connection configuration (for remote storage)
    host = models.CharField(max_length=200, null=True, blank=True)
    port = models.IntegerField(null=True, blank=True)
    username = models.CharField(max_length=100, null=True, blank=True)
    password = models.CharField(max_length=200, null=True, blank=True)  # Should be encrypted
    bucket_name = models.CharField(max_length=200, null=True, blank=True)
    region = models.CharField(max_length=100, null=True, blank=True)
    
    # Performance settings
    max_connections = models.IntegerField(default=5, validators=[MinValueValidator(1)])
    timeout_seconds = models.IntegerField(default=30, validators=[MinValueValidator(5)])
    retry_attempts = models.IntegerField(default=3, validators=[MinValueValidator(0)])
    
    # Retention policy
    retention_days = models.IntegerField(default=90, validators=[MinValueValidator(1)])
    auto_cleanup = models.BooleanField(default=True)
    cleanup_schedule = models.CharField(max_length=50, default='0 2 * * *')  # Cron format
    
    description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'recording_storage_locations'
        ordering = ['is_default', 'name']
        verbose_name = 'Recording Storage Location'
        verbose_name_plural = 'Recording Storage Locations'
    
    def __str__(self):
        return f"{self.name} - {self.storage_type} - {self.base_path}"
    
    def save(self, *args, **kwargs):
        """Ensure only one default storage location"""
        if self.is_default:
            # Remove default flag from other locations
            RecordingStorageLocation.objects.filter(is_default=True).update(is_default=False)
        super().save(*args, **kwargs)
    
    @property
    def usage_percentage(self):
        """Calculate storage usage percentage"""
        if self.capacity_gb == 0:
            return 0
        return (self.used_space_gb / self.capacity_gb) * 100
    
    @property
    def is_available(self):
        """Check if storage location is available"""
        try:
            if self.storage_type == 'local':
                return os.path.exists(self.base_path)
            # Add checks for other storage types
            return True
        except:
            return False


class RecordingPlaybackSession(models.Model):
    """
    Tracks recording playback sessions
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.ForeignKey(CallRecording, on_delete=models.CASCADE, db_index=True)
    session_id = models.CharField(max_length=100, unique=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_index=True)
    user_agent = models.TextField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    
    # Playback statistics
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(null=True, blank=True)
    duration_played = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    total_duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    completion_percentage = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    
    # Player actions
    play_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    pause_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    seek_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    download_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    
    # Technical information
    player_type = models.CharField(max_length=50, default='web')  # web, mobile, api
    format_played = models.CharField(max_length=10, default='original')  # original, converted
    bandwidth_used = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])  # in bytes
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'recording_playback_sessions'
        indexes = [
            models.Index(fields=['recording', 'start_time']),
            models.Index(fields=['user', 'start_time']),
            models.Index(fields=['session_id', 'start_time']),
        ]
        ordering = ['-start_time']
        verbose_name = 'Recording Playback Session'
        verbose_name_plural = 'Recording Playback Sessions'
    
    def __str__(self):
        return f"{self.recording.call_id} - {self.user} - {self.start_time}"
    
    def calculate_completion(self):
        """Calculate completion percentage"""
        if self.total_duration > 0:
            self.completion_percentage = (self.duration_played / self.total_duration) * 100
        else:
            self.completion_percentage = 0


class RecordingTranscription(models.Model):
    """
    Stores call recording transcriptions
    """
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('reviewed', 'Reviewed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.OneToOneField(CallRecording, on_delete=models.CASCADE, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    
    # Transcription content
    transcription_text = models.TextField(null=True, blank=True)
    transcription_json = models.JSONField(null=True, blank=True)  # Structured transcription with timestamps
    word_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    confidence_score = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)])
    
    # Speaker identification
    speaker_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    speaker_labels = models.JSONField(null=True, blank=True)
    
    # Processing information
    engine = models.CharField(max_length=100, default='whisper')  # whisper, google, aws, azure
    language = models.CharField(max_length=10, default='en')  # ISO language code
    processing_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    
    # Quality metrics
    audio_quality_score = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)])
    transcription_quality_score = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)])
    
    # Review information
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'recording_transcriptions'
        verbose_name = 'Recording Transcription'
        verbose_name_plural = 'Recording Transcriptions'
    
    def __str__(self):
        return f"Transcription for {self.recording.call_id} - {self.status}"
    
    @property
    def is_completed(self):
        return self.status == 'completed'
    
    @property
    def formatted_transcription(self):
        """Get formatted transcription text"""
        if self.transcription_text:
            return self.transcription_text.strip()
        return ""


class RecordingAIAnalysis(models.Model):
    """
    Stores AI analysis results for recordings
    """
    ANALYSIS_TYPE_CHOICES = [
        ('sentiment', 'Sentiment Analysis'),
        ('emotion', 'Emotion Detection'),
        ('topics', 'Topic Extraction'),
        ('compliance', 'Compliance Check'),
        ('quality', 'Call Quality'),
        ('custom', 'Custom Analysis'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.ForeignKey(CallRecording, on_delete=models.CASCADE, db_index=True)
    analysis_type = models.CharField(max_length=50, choices=ANALYSIS_TYPE_CHOICES, db_index=True)
    analysis_name = models.CharField(max_length=200, db_index=True)
    
    # Analysis results
    analysis_data = models.JSONField()
    summary = models.TextField(null=True, blank=True)
    confidence_score = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(1)])
    
    # Processing information
    engine = models.CharField(max_length=100, default='openai')
    model_version = models.CharField(max_length=100, default='gpt-4')
    processing_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    
    # Metadata
    is_processed = models.BooleanField(default=False, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'recording_ai_analyses'
        indexes = [
            models.Index(fields=['recording', 'analysis_type']),
            models.Index(fields=['analysis_type', 'is_processed']),
        ]
        verbose_name = 'Recording AI Analysis'
        verbose_name_plural = 'Recording AI Analyses'
    
    def __str__(self):
        return f"AI Analysis for {self.recording.call_id} - {self.analysis_type}"


class RecordingExportJob(models.Model):
    """
    Tracks recording export jobs
    """
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]
    
    FORMAT_CHOICES = [
        ('zip', 'ZIP Archive'),
        ('tar', 'TAR Archive'),
        ('csv', 'CSV Metadata'),
        ('json', 'JSON Data'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job_id = models.CharField(max_length=100, unique=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_index=True)
    
    # Export configuration
    export_format = models.CharField(max_length=10, choices=FORMAT_CHOICES, default='zip')
    include_recordings = models.BooleanField(default=True)
    include_transcriptions = models.BooleanField(default=False)
    include_analysis = models.BooleanField(default=False)
    date_range_start = models.DateTimeField(null=True, blank=True)
    date_range_end = models.DateTimeField(null=True, blank=True)
    queues = models.JSONField(default=list)  # List of queue names to include
    agents = models.JSONField(default=list)  # List of agent IDs to include
    
    # Job status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    progress = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    total_items = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    processed_items = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    
    # Output information
    output_filename = models.CharField(max_length=500, null=True, blank=True)
    output_path = models.CharField(max_length=1000, null=True, blank=True)
    file_size = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])  # in bytes
    download_url = models.CharField(max_length=1000, null=True, blank=True)
    
    # Error handling
    error_message = models.TextField(null=True, blank=True)
    retry_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    
    # Expiration
    expires_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'recording_export_jobs'
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['expires_at', 'status']),
        ]
        ordering = ['-created_at']
        verbose_name = 'Recording Export Job'
        verbose_name_plural = 'Recording Export Jobs'
    
    def __str__(self):
        return f"Export Job {self.job_id} - {self.status}"
    
    @property
    def is_expired(self):
        """Check if export job is expired"""
        if self.expires_at:
            return timezone.now() > self.expires_at
        return False
    
    @property
    def formatted_file_size(self):
        """Get formatted file size"""
        from shared.utils import OptimaxUtils
        return OptimaxUtils.format_file_size(self.file_size)