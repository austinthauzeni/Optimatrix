"""
Database models for real-time functionality
"""
import uuid
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator

class WebSocketConnection(models.Model):
    """
    Tracks active WebSocket connections
    """
    CONNECTION_TYPE_CHOICES = [
        ('agent', 'Agent Connection'),
        ('supervisor', 'Supervisor Connection'),
        ('administrator', 'Administrator Connection'),
        ('public', 'Public Connection'),
    ]
    
    STATUS_CHOICES = [
        ('connected', 'Connected'),
        ('disconnected', 'Disconnected'),
        ('reconnecting', 'Reconnecting'),
        ('error', 'Error'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    connection_id = models.CharField(max_length=100, unique=True, db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, db_index=True)
    session_key = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    connection_type = models.CharField(max_length=20, choices=CONNECTION_TYPE_CHOICES, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='connected', db_index=True)
    
    # Client information
    user_agent = models.TextField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    client_version = models.CharField(max_length=50, null=True, blank=True)
    
    # Subscription information
    subscribed_queues = models.JSONField(default=list)  # List of queue names
    subscribed_agents = models.JSONField(default=list)  # List of agent IDs
    subscribed_events = models.JSONField(default=list)  # List of event types
    
    # Performance metrics
    message_count_sent = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    message_count_received = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    total_data_sent = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])  # in bytes
    total_data_received = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])  # in bytes
    
    # Connection timing
    connect_time = models.DateTimeField(db_index=True)
    disconnect_time = models.DateTimeField(null=True, blank=True)
    last_activity = models.DateTimeField(auto_now=True)
    heartbeat_interval = models.IntegerField(default=30, validators=[MinValueValidator(5)])  # in seconds
    last_heartbeat = models.DateTimeField(null=True, blank=True)
    
    # Error handling
    error_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    last_error = models.TextField(null=True, blank=True)
    last_error_time = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'websocket_connections'
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['connection_type', 'status']),
            models.Index(fields=['last_activity', 'status']),
            models.Index(fields=['session_key', 'status']),
        ]
        ordering = ['-connect_time']
        verbose_name = 'WebSocket Connection'
        verbose_name_plural = 'WebSocket Connections'
    
    def __str__(self):
        return f"{self.connection_id} - {self.connection_type} - {self.status}"
    
    @property
    def connection_duration(self):
        """Calculate connection duration in seconds"""
        if self.disconnect_time:
            return int((self.disconnect_time - self.connect_time).total_seconds())
        elif self.connect_time:
            return int((timezone.now() - self.connect_time).total_seconds())
        return 0
    
    @property
    def is_active(self):
        """Check if connection is active"""
        return self.status == 'connected'
    
    def mark_disconnected(self):
        """Mark connection as disconnected"""
        self.status = 'disconnected'
        self.disconnect_time = timezone.now()
        self.save()
    
    def update_heartbeat(self):
        """Update heartbeat timestamp"""
        self.last_heartbeat = timezone.now()
        self.save()


class RealTimeEvent(models.Model):
    """
    Stores real-time events for broadcasting
    """
    EVENT_TYPE_CHOICES = [
        ('queue_update', 'Queue Update'),
        ('agent_status', 'Agent Status'),
        ('call_start', 'Call Start'),
        ('call_end', 'Call End'),
        ('call_transfer', 'Call Transfer'),
        ('recording_ready', 'Recording Ready'),
        ('system_alert', 'System Alert'),
        ('notification', 'Notification'),
        ('statistics_update', 'Statistics Update'),
        ('custom', 'Custom Event'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low Priority'),
        ('normal', 'Normal Priority'),
        ('high', 'High Priority'),
        ('critical', 'Critical Priority'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=50, choices=EVENT_TYPE_CHOICES, db_index=True)
    event_name = models.CharField(max_length=100, db_index=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='normal', db_index=True)
    
    # Event data
    data = models.JSONField()
    target_queues = models.JSONField(default=list)  # Queues that should receive this event
    target_agents = models.JSONField(default=list)  # Agents that should receive this event
    target_groups = models.JSONField(default=list)  # User groups that should receive this event
    
    # Delivery information
    delivered_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    failed_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    total_recipients = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    
    # Expiration and timing
    created_at = models.DateTimeField(db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    
    # Source information
    source_system = models.CharField(max_length=100, default='optimax')
    source_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    
    class Meta:
        db_table = 'realtime_events'
        indexes = [
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['priority', 'created_at']),
            models.Index(fields=['expires_at', 'delivered_count']),
        ]
        ordering = ['-created_at']
        verbose_name = 'Real-time Event'
        verbose_name_plural = 'Real-time Events'
    
    def __str__(self):
        return f"{self.event_type} - {self.event_name} - {self.created_at}"
    
    @property
    def is_expired(self):
        """Check if event is expired"""
        if self.expires_at:
            return timezone.now() > self.expires_at
        return False
    
    @property
    def delivery_success_rate(self):
        """Calculate delivery success rate"""
        if self.total_recipients == 0:
            return 0.0
        return (self.delivered_count / self.total_recipients) * 100


class Notification(models.Model):
    """
    Stores user notifications for real-time delivery
    """
    TYPE_CHOICES = [
        ('info', 'Information'),
        ('success', 'Success'),
        ('warning', 'Warning'),
        ('error', 'Error'),
        ('alert', 'Alert'),
        ('system', 'System Message'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('delivered', 'Delivered'),
        ('read', 'Read'),
        ('dismissed', 'Dismissed'),
        ('failed', 'Failed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_index=True)
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='info', db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    
    # Notification content
    title = models.CharField(max_length=200)
    message = models.TextField()
    action_url = models.CharField(max_length=500, null=True, blank=True)
    action_text = models.CharField(max_length=100, null=True, blank=True)
    image_url = models.CharField(max_length=500, null=True, blank=True)
    
    # Delivery options
    is_urgent = models.BooleanField(default=False, db_index=True)
    require_acknowledgment = models.BooleanField(default=False)
    auto_dismiss_seconds = models.IntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    
    # Tracking
    created_at = models.DateTimeField(db_index=True)
    scheduled_for = models.DateTimeField(null=True, blank=True, db_index=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    dismissed_at = models.DateTimeField(null=True, blank=True)
    
    # Metadata
    source_module = models.CharField(max_length=100, default='system')
    reference_id = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    tags = models.JSONField(default=list)
    
    class Meta:
        db_table = 'notifications'
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['notification_type', 'created_at']),
            models.Index(fields=['is_urgent', 'created_at']),
            models.Index(fields=['scheduled_for', 'status']),
        ]
        ordering = ['-created_at']
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'
    
    def __str__(self):
        return f"{self.user.username} - {self.title} - {self.status}"
    
    @property
    def is_deliverable(self):
        """Check if notification is ready for delivery"""
        if self.status != 'pending':
            return False
        
        if self.scheduled_for and timezone.now() < self.scheduled_for:
            return False
        
        return True
    
    def mark_delivered(self):
        """Mark notification as delivered"""
        self.status = 'delivered'
        self.delivered_at = timezone.now()
        self.save()
    
    def mark_read(self):
        """Mark notification as read"""
        self.status = 'read'
        self.read_at = timezone.now()
        self.save()
    
    def mark_dismissed(self):
        """Mark notification as dismissed"""
        self.status = 'dismissed'
        self.dismissed_at = timezone.now()
        self.save()


class DashboardConfig(models.Model):
    """
    Stores dashboard configurations for users
    """
    LAYOUT_CHOICES = [
        ('standard', 'Standard Layout'),
        ('compact', 'Compact Layout'),
        ('expanded', 'Expanded Layout'),
        ('custom', 'Custom Layout'),
    ]
    
    THEME_CHOICES = [
        ('light', 'Light Theme'),
        ('dark', 'Dark Theme'),
        ('auto', 'Auto Theme'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, db_index=True)
    layout_type = models.CharField(max_length=20, choices=LAYOUT_CHOICES, default='standard')
    theme = models.CharField(max_length=20, choices=THEME_CHOICES, default='light')
    
    # Widget configuration
    enabled_widgets = models.JSONField(default=list)
    widget_positions = models.JSONField(default=dict)
    widget_settings = models.JSONField(default=dict)
    
    # Display preferences
    auto_refresh_interval = models.IntegerField(default=30, validators=[MinValueValidator(5)])  # in seconds
    show_offline_agents = models.BooleanField(default=True)
    show_system_stats = models.BooleanField(default=True)
    show_call_history = models.BooleanField(default=True)
    show_queue_stats = models.BooleanField(default=True)
    
    # Notification preferences
    enable_sound_notifications = models.BooleanField(default=True)
    enable_desktop_notifications = models.BooleanField(default=False)
    enable_email_notifications = models.BooleanField(default=False)
    notification_sound = models.CharField(max_length=100, default='default')
    
    # Data preferences
    date_range_default = models.CharField(max_length=20, default='today')  # today, yesterday, week, month, custom
    timezone = models.CharField(max_length=50, default='UTC')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'dashboard_configs'
        verbose_name = 'Dashboard Configuration'
        verbose_name_plural = 'Dashboard Configurations'
    
    def __str__(self):
        return f"Dashboard config for {self.user.username}"


class RealTimeMetric(models.Model):
    """
    Stores real-time metrics for performance monitoring
    """
    METRIC_TYPE_CHOICES = [
        ('websocket_connections', 'WebSocket Connections'),
        ('message_rate', 'Message Rate'),
        ('connection_latency', 'Connection Latency'),
        ('memory_usage', 'Memory Usage'),
        ('cpu_usage', 'CPU Usage'),
        ('active_users', 'Active Users'),
        ('event_queue_size', 'Event Queue Size'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    metric_type = models.CharField(max_length=50, choices=METRIC_TYPE_CHOICES, db_index=True)
    metric_name = models.CharField(max_length=100, db_index=True)
    
    # Metric values
    value = models.FloatField()
    unit = models.CharField(max_length=20, default='count')
    min_value = models.FloatField(null=True, blank=True)
    max_value = models.FloatField(null=True, blank=True)
    avg_value = models.FloatField(null=True, blank=True)
    
    # Metadata
    timestamp = models.DateTimeField(db_index=True)
    interval_seconds = models.IntegerField(default=60, validators=[MinValueValidator(1)])
    tags = models.JSONField(default=dict)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'realtime_metrics'
        indexes = [
            models.Index(fields=['metric_type', 'timestamp']),
            models.Index(fields=['timestamp', 'metric_type']),
        ]
        ordering = ['-timestamp']
        verbose_name = 'Real-time Metric'
        verbose_name_plural = 'Real-time Metrics'
    
    def __str__(self):
        return f"{self.metric_type} - {self.value} - {self.timestamp}"


class BroadcastGroup(models.Model):
    """
    Defines groups for targeted broadcasting
    """
    GROUP_TYPE_CHOICES = [
        ('queue', 'Queue Group'),
        ('team', 'Team Group'),
        ('role', 'Role Group'),
        ('location', 'Location Group'),
        ('custom', 'Custom Group'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True, db_index=True)
    group_type = models.CharField(max_length=20, choices=GROUP_TYPE_CHOICES, db_index=True)
    description = models.TextField(null=True, blank=True)
    
    # Group membership
    members = models.JSONField(default=list)  # List of user IDs, agent IDs, or other identifiers
    dynamic_query = models.TextField(null=True, blank=True)  # For dynamic group membership
    
    # Broadcasting settings
    is_active = models.BooleanField(default=True, db_index=True)
    max_connections = models.IntegerField(default=1000, validators=[MinValueValidator(1)])
    broadcast_priority = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    
    # Security
    require_authentication = models.BooleanField(default=True)
    allowed_roles = models.JSONField(default=list)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'broadcast_groups'
        ordering = ['name']
        verbose_name = 'Broadcast Group'
        verbose_name_plural = 'Broadcast Groups'
    
    def __str__(self):
        return f"{self.name} - {self.group_type}"
    
    @property
    def member_count(self):
        """Get number of members in group"""
        return len(self.members)
    
    def add_member(self, member_id: str):
        """Add member to group"""
        if member_id not in self.members:
            self.members.append(member_id)
            self.save()
    
    def remove_member(self, member_id: str):
        """Remove member from group"""
        if member_id in self.members:
            self.members.remove(member_id)
            self.save()