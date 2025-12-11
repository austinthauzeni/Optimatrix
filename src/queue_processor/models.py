"""
Database models for queue processing
"""
import uuid
from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
from shared.constants import QUEUE_EVENT_TYPES, CALL_STATUS, AGENT_STATUS


class QueueEvent(models.Model):
    """
    Stores all queue events from Asterisk queue_log
    """
    EVENT_TYPE_CHOICES = [
        (QUEUE_EVENT_TYPES['ENTERQUEUE'], 'Enter Queue'),
        (QUEUE_EVENT_TYPES['CONNECT'], 'Connect'),
        (QUEUE_EVENT_TYPES['ABANDON'], 'Abandon'),
        (QUEUE_EVENT_TYPES['COMPLETECALLER'], 'Complete Caller'),
        (QUEUE_EVENT_TYPES['COMPLETEAGENT'], 'Complete Agent'),
        (QUEUE_EVENT_TYPES['RINGNOANSWER'], 'Ring No Answer'),
        (QUEUE_EVENT_TYPES['EXITEMPTY'], 'Exit Empty'),
        (QUEUE_EVENT_TYPES['PAUSE'], 'Pause'),
        (QUEUE_EVENT_TYPES['UNPAUSE'], 'Unpause'),
        (QUEUE_EVENT_TYPES['PENALTY'], 'Penalty'),
        (QUEUE_EVENT_TYPES['RINGING'], 'Ringing'),
        (QUEUE_EVENT_TYPES['HANGUP'], 'Hangup'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    timestamp = models.DateTimeField(db_index=True)
    call_id = models.CharField(max_length=100, db_index=True)
    queue = models.CharField(max_length=100, db_index=True)
    event_type = models.CharField(max_length=20, choices=EVENT_TYPE_CHOICES)
    agent = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    processed = models.BooleanField(default=False)
    
    class Meta:
        db_table = 'queue_events'
        indexes = [
            models.Index(fields=['call_id', 'timestamp']),
            models.Index(fields=['queue', 'timestamp']),
            models.Index(fields=['agent', 'timestamp']),
            models.Index(fields=['event_type', 'timestamp']),
            models.Index(fields=['processed', 'created_at']),
        ]
        ordering = ['-timestamp']
        verbose_name = 'Queue Event'
        verbose_name_plural = 'Queue Events'
    
    def __str__(self):
        return f"{self.timestamp} - {self.queue} - {self.event_type} - {self.call_id}"


class CallSession(models.Model):
    """
    Tracks complete call sessions from start to end
    """
    STATUS_CHOICES = [
        (CALL_STATUS['QUEUED'], 'Queued'),
        (CALL_STATUS['RINGING'], 'Ringing'),
        (CALL_STATUS['CONNECTED'], 'Connected'),
        (CALL_STATUS['COMPLETED'], 'Completed'),
        (CALL_STATUS['ABANDONED'], 'Abandoned'),
        (CALL_STATUS['FAILED'], 'Failed'),
        (CALL_STATUS['MISSED'], 'Missed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    call_id = models.CharField(max_length=100, unique=True, db_index=True)
    queue = models.CharField(max_length=100, db_index=True)
    agent = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    caller_id = models.CharField(max_length=100, null=True, blank=True)
    caller_name = models.CharField(max_length=200, null=True, blank=True)
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(null=True, blank=True, db_index=True)
    duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    wait_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=CALL_STATUS['QUEUED'])
    recording_path = models.CharField(max_length=500, null=True, blank=True)
    recording_available = models.BooleanField(default=False)
    notes = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'call_sessions'
        indexes = [
            models.Index(fields=['queue', 'start_time']),
            models.Index(fields=['agent', 'start_time']),
            models.Index(fields=['status', 'start_time']),
            models.Index(fields=['caller_id', 'start_time']),
        ]
        ordering = ['-start_time']
        verbose_name = 'Call Session'
        verbose_name_plural = 'Call Sessions'
    
    def __str__(self):
        return f"{self.call_id} - {self.queue} - {self.status}"
    
    def calculate_duration(self):
        """Calculate call duration in seconds"""
        if self.end_time and self.start_time:
            self.duration = int((self.end_time - self.start_time).total_seconds())
    
    def calculate_wait_time(self):
        """Calculate wait time before connection"""
        if self.start_time:
            # This would need to be calculated from queue events
            # For now, we'll set it during event processing
            pass
    
    def save(self, *args, **kwargs):
        """Override save to calculate duration"""
        self.calculate_duration()
        super().save(*args, **kwargs)
    
    @property
    def formatted_duration(self):
        """Get formatted duration string"""
        from shared.utils import OptimaxUtils
        return OptimaxUtils.format_duration(self.duration)
    
    @property
    def formatted_wait_time(self):
        """Get formatted wait time string"""
        from shared.utils import OptimaxUtils
        return OptimaxUtils.format_duration(self.wait_time)


class Queue(models.Model):
    """
    Configuration for Asterisk queues
    """
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('paused', 'Paused'),
        ('inactive', 'Inactive'),
        ('maintenance', 'Maintenance'),
    ]
    
    STRATEGY_CHOICES = [
        ('ringall', 'Ring All'),
        ('leastrecent', 'Least Recent'),
        ('fewestcalls', 'Fewest Calls'),
        ('random', 'Random'),
        ('rrmemory', 'Round Robin Memory'),
        ('linear', 'Linear'),
        ('wrandom', 'Weighted Random'),
    ]
    
    name = models.CharField(max_length=100, unique=True, db_index=True)
    display_name = models.CharField(max_length=200)
    description = models.TextField(null=True, blank=True)
    strategy = models.CharField(max_length=50, choices=STRATEGY_CHOICES, default='ringall')
    timeout = models.IntegerField(default=300, validators=[MinValueValidator(1)])  # in seconds
    max_calls = models.IntegerField(default=100, validators=[MinValueValidator(1)])
    service_level = models.IntegerField(default=60, validators=[MinValueValidator(1)])  # in seconds
    retry_delay = models.IntegerField(default=5, validators=[MinValueValidator(1)])  # in seconds
    wrap_up_time = models.IntegerField(default=10, validators=[MinValueValidator(0)])  # in seconds
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'queues'
        ordering = ['name']
        verbose_name = 'Queue'
        verbose_name_plural = 'Queues'
    
    def __str__(self):
        return f"{self.name} - {self.display_name}"
    
    @property
    def active_calls_count(self):
        """Get count of active calls in this queue"""
        return CallSession.objects.filter(
            queue=self.name,
            status__in=[CALL_STATUS['QUEUED'], CALL_STATUS['RINGING'], CALL_STATUS['CONNECTED']]
        ).count()
    
    @property
    def available_agents_count(self):
        """Get count of available agents in this queue"""
        return Agent.objects.filter(
            current_queue=self,
            status=AGENT_STATUS['AVAILABLE'],
            is_active=True
        ).count()


class QueueStats(models.Model):
    """
    Aggregated statistics for queues
    """
    queue = models.ForeignKey(Queue, on_delete=models.CASCADE, db_index=True)
    date = models.DateField(db_index=True)
    hour = models.IntegerField(validators=[MinValueValidator(0), MaxValueValidator(23)], db_index=True)
    
    # Call statistics
    total_calls = models.IntegerField(default=0)
    answered_calls = models.IntegerField(default=0)
    abandoned_calls = models.IntegerField(default=0)
    failed_calls = models.IntegerField(default=0)
    
    # Duration statistics
    total_talk_time = models.IntegerField(default=0)  # in seconds
    total_wait_time = models.IntegerField(default=0)  # in seconds
    avg_talk_time = models.IntegerField(default=0)  # in seconds
    avg_wait_time = models.IntegerField(default=0)  # in seconds
    max_wait_time = models.IntegerField(default=0)  # in seconds
    
    # Service level
    service_level_achieved = models.FloatField(default=0.0)  # percentage
    service_level_target = models.FloatField(default=80.0)  # percentage
    
    # Agent statistics
    total_agents = models.IntegerField(default=0)
    available_agents = models.IntegerField(default=0)
    busy_agents = models.IntegerField(default=0)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'queue_stats'
        unique_together = ['queue', 'date', 'hour']
        indexes = [
            models.Index(fields=['date', 'hour']),
            models.Index(fields=['queue', 'date']),
        ]
        verbose_name = 'Queue Statistic'
        verbose_name_plural = 'Queue Statistics'
    
    def __str__(self):
        return f"{self.queue.name} - {self.date} {self.hour}:00"
    
    @property
    def abandonment_rate(self):
        """Calculate abandonment rate"""
        if self.total_calls == 0:
            return 0.0
        return (self.abandoned_calls / self.total_calls) * 100
    
    @property
    def answer_rate(self):
        """Calculate answer rate"""
        if self.total_calls == 0:
            return 0.0
        return (self.answered_calls / self.total_calls) * 100


class Agent(models.Model):
    """
    Agent information and status
    """
    STATUS_CHOICES = [
        (AGENT_STATUS['LOGGED_OUT'], 'Logged Out'),
        (AGENT_STATUS['AVAILABLE'], 'Available'),
        (AGENT_STATUS['ON_CALL'], 'On Call'),
        (AGENT_STATUS['ON_BREAK'], 'On Break'),
        (AGENT_STATUS['PAUSED'], 'Paused'),
        (AGENT_STATUS['WRAP_UP'], 'Wrap Up'),
    ]
    
    agent_id = models.CharField(max_length=50, unique=True, db_index=True)
    username = models.CharField(max_length=100, unique=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=AGENT_STATUS['LOGGED_OUT'])
    current_queue = models.ForeignKey(Queue, on_delete=models.SET_NULL, null=True, blank=True)
    current_call = models.ForeignKey(CallSession, on_delete=models.SET_NULL, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    last_login = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agents'
        ordering = ['first_name', 'last_name']
        verbose_name = 'Agent'
        verbose_name_plural = 'Agents'
    
    def __str__(self):
        return f"{self.agent_id} - {self.first_name} {self.last_name}"
    
    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"
    
    def get_current_call_info(self):
        """Get current call information"""
        if self.current_call:
            return {
                'call_id': self.current_call.call_id,
                'caller_id': self.current_call.caller_id,
                'queue': self.current_call.queue,
                'duration': self.current_call.duration,
                'status': self.current_call.status,
            }
        return None


class AgentStats(models.Model):
    """
    Aggregated statistics for agents
    """
    agent = models.ForeignKey(Agent, on_delete=models.CASCADE, db_index=True)
    date = models.DateField(db_index=True)
    
    # Call statistics
    total_calls = models.IntegerField(default=0)
    answered_calls = models.IntegerField(default=0)
    missed_calls = models.IntegerField(default=0)
    
    # Duration statistics
    total_talk_time = models.IntegerField(default=0)  # in seconds
    total_wrap_up_time = models.IntegerField(default=0)  # in seconds
    avg_talk_time = models.IntegerField(default=0)  # in seconds
    avg_wrap_up_time = models.IntegerField(default=0)  # in seconds
    max_talk_time = models.IntegerField(default=0)  # in seconds
    
    # Performance metrics
    first_call_resolution = models.FloatField(default=0.0)  # percentage
    customer_satisfaction = models.FloatField(default=0.0)  # percentage
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agent_stats'
        unique_together = ['agent', 'date']
        indexes = [
            models.Index(fields=['date']),
            models.Index(fields=['agent', 'date']),
        ]
        verbose_name = 'Agent Statistic'
        verbose_name_plural = 'Agent Statistics'
    
    def __str__(self):
        return f"{self.agent.agent_id} - {self.date}"
    
    @property
    def answer_rate(self):
        """Calculate answer rate"""
        if self.total_calls == 0:
            return 0.0
        return (self.answered_calls / self.total_calls) * 100
    
    @property
    def avg_calls_per_hour(self):
        """Calculate average calls per hour"""
        if self.total_calls == 0:
            return 0.0
        # Assuming 8-hour work day
        return self.total_calls / 8.0


class SystemSetting(models.Model):
    """
    System-wide configuration settings
    """
    SETTING_TYPES = [
        ('string', 'String'),
        ('integer', 'Integer'),
        ('boolean', 'Boolean'),
        ('json', 'JSON'),
        ('float', 'Float'),
    ]
    
    key = models.CharField(max_length=100, unique=True, db_index=True)
    value = models.TextField()
    setting_type = models.CharField(max_length=20, choices=SETTING_TYPES, default='string')
    description = models.TextField(null=True, blank=True)
    is_public = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'system_settings'
        ordering = ['key']
        verbose_name = 'System Setting'
        verbose_name_plural = 'System Settings'
    
    def __str__(self):
        return f"{self.key} = {self.value}"
    
    def get_typed_value(self):
        """Get value converted to proper type"""
        if self.setting_type == 'integer':
            return int(self.value)
        elif self.setting_type == 'boolean':
            return self.value.lower() in ('true', '1', 'yes')
        elif self.setting_type == 'float':
            return float(self.value)
        elif self.setting_type == 'json':
            import json
            return json.loads(self.value)
        else:
            return self.value