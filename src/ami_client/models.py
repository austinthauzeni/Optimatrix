"""
Database models for AMI client
"""
import uuid
from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator

class AMIEvent(models.Model):
    """
    Stores all AMI events from Asterisk Manager Interface
    """
    EVENT_TYPE_CHOICES = [
        ('Newchannel', 'New Channel'),
        ('Hangup', 'Hangup'),
        ('BridgeEnter', 'Bridge Enter'),
        ('BridgeExit', 'Bridge Exit'),
        ('DTMF', 'DTMF'),
        ('QueueCallerJoin', 'Queue Caller Join'),
        ('QueueCallerLeave', 'Queue Caller Leave'),
        ('AgentConnected', 'Agent Connected'),
        ('AgentComplete', 'Agent Complete'),
        ('Dial', 'Dial'),
        ('VarSet', 'Variable Set'),
        ('Hold', 'Call Hold'),
        ('Unhold', 'Call Unhold'),
        ('MonitorStart', 'Monitor Start'),
        ('MonitorStop', 'Monitor Stop'),
        ('Newexten', 'New Extension'),
        ('Newstate', 'New State'),
        ('PeerStatus', 'Peer Status'),
        ('Registry', 'Registry'),
        ('RTCPSent', 'RTCP Sent'),
        ('RTCPReceived', 'RTCP Received'),
        ('Other', 'Other'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=50, choices=EVENT_TYPE_CHOICES, db_index=True)
    event_name = models.CharField(max_length=100, db_index=True)
    timestamp = models.DateTimeField(db_index=True)
    unique_id = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    channel = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    caller_id = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    extension = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    queue = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    agent = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    event_data = models.JSONField(default=dict)
    processed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'ami_events'
        indexes = [
            models.Index(fields=['event_type', 'timestamp']),
            models.Index(fields=['channel', 'timestamp']),
            models.Index(fields=['unique_id', 'timestamp']),
            models.Index(fields=['queue', 'timestamp']),
            models.Index(fields=['agent', 'timestamp']),
            models.Index(fields=['processed', 'created_at']),
        ]
        ordering = ['-timestamp']
        verbose_name = 'AMI Event'
        verbose_name_plural = 'AMI Events'
    
    def __str__(self):
        return f"{self.timestamp} - {self.event_type} - {self.channel}"


class AMIConnection(models.Model):
    """
    Tracks AMI connection status and configuration
    """
    STATUS_CHOICES = [
        ('connected', 'Connected'),
        ('disconnected', 'Disconnected'),
        ('connecting', 'Connecting'),
        ('error', 'Error'),
        ('authentication_failed', 'Authentication Failed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True, db_index=True)
    host = models.CharField(max_length=200)
    port = models.IntegerField(default=5038, validators=[MinValueValidator(1), MaxValueValidator(65535)])
    username = models.CharField(max_length=100)
    enabled = models.BooleanField(default=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='disconnected')
    last_connected = models.DateTimeField(null=True, blank=True)
    last_disconnected = models.DateTimeField(null=True, blank=True)
    connection_count = models.IntegerField(default=0)
    error_count = models.IntegerField(default=0)
    last_error = models.TextField(null=True, blank=True)
    auto_reconnect = models.BooleanField(default=True)
    reconnect_interval = models.IntegerField(default=30, validators=[MinValueValidator(5)])  # seconds
    event_timeout = models.IntegerField(default=30, validators=[MinValueValidator(5)])  # seconds
    ping_interval = models.IntegerField(default=60, validators=[MinValueValidator(10)])  # seconds
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'ami_connections'
        ordering = ['name']
        verbose_name = 'AMI Connection'
        verbose_name_plural = 'AMI Connections'
    
    def __str__(self):
        return f"{self.name} - {self.host}:{self.port} - {self.status}"
    
    @property
    def connection_string(self):
        """Get connection string"""
        return f"{self.username}@{self.host}:{self.port}"
    
    def mark_connected(self):
        """Mark connection as connected"""
        self.status = 'connected'
        self.last_connected = timezone.now()
        self.connection_count += 1
        self.save()
    
    def mark_disconnected(self, error_message=None):
        """Mark connection as disconnected"""
        self.status = 'disconnected'
        self.last_disconnected = timezone.now()
        if error_message:
            self.last_error = error_message
            self.error_count += 1
        self.save()


class AMIEventFilter(models.Model):
    """
    Configures which AMI events to process
    """
    EVENT_CLASS_CHOICES = [
        ('call', 'Call Events'),
        ('queue', 'Queue Events'),
        ('agent', 'Agent Events'),
        ('system', 'System Events'),
        ('channel', 'Channel Events'),
        ('dialplan', 'Dialplan Events'),
        ('all', 'All Events'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True, db_index=True)
    event_class = models.CharField(max_length=50, choices=EVENT_CLASS_CHOICES, db_index=True)
    event_types = models.JSONField(default=list)  # List of specific event types to include
    enabled = models.BooleanField(default=True)
    description = models.TextField(null=True, blank=True)
    priority = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # Higher priority processes first
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'ami_event_filters'
        ordering = ['-priority', 'name']
        verbose_name = 'AMI Event Filter'
        verbose_name_plural = 'AMI Event Filters'
    
    def __str__(self):
        return f"{self.name} - {self.event_class}"


class AMIAction(models.Model):
    """
    Stores AMI actions sent to Asterisk
    """
    ACTION_TYPE_CHOICES = [
        ('Originate', 'Originate Call'),
        ('Hangup', 'Hangup Call'),
        ('QueueAdd', 'Add to Queue'),
        ('QueueRemove', 'Remove from Queue'),
        ('Pause', 'Pause Queue Member'),
        ('Unpause', 'Unpause Queue Member'),
        ('Redirect', 'Redirect Call'),
        ('Monitor', 'Monitor Call'),
        ('StopMonitor', 'Stop Monitor'),
        ('Command', 'CLI Command'),
        ('GetVar', 'Get Variable'),
        ('SetVar', 'Set Variable'),
        ('Status', 'Get Status'),
        ('Other', 'Other Action'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('sent', 'Sent'),
        ('success', 'Success'),
        ('error', 'Error'),
        ('timeout', 'Timeout'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    action_type = models.CharField(max_length=50, choices=ACTION_TYPE_CHOICES, db_index=True)
    action_id = models.CharField(max_length=100, unique=True, db_index=True)
    connection = models.ForeignKey(AMIConnection, on_delete=models.CASCADE, db_index=True)
    parameters = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    response = models.JSONField(null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    timeout_seconds = models.IntegerField(default=30, validators=[MinValueValidator(1)])
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'ami_actions'
        indexes = [
            models.Index(fields=['action_type', 'created_at']),
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['connection', 'created_at']),
        ]
        ordering = ['-created_at']
        verbose_name = 'AMI Action'
        verbose_name_plural = 'AMI Actions'
    
    def __str__(self):
        return f"{self.action_type} - {self.action_id} - {self.status}"
    
    def mark_sent(self):
        """Mark action as sent"""
        self.status = 'sent'
        self.sent_at = timezone.now()
        self.save()
    
    def mark_completed(self, response_data=None, error_message=None):
        """Mark action as completed"""
        self.status = 'error' if error_message else 'success'
        self.completed_at = timezone.now()
        self.response = response_data
        self.error_message = error_message
        self.save()


class AMIChannel(models.Model):
    """
    Tracks active channels via AMI events
    """
    STATE_CHOICES = [
        ('Down', 'Down'),
        ('Rsrvd', 'Reserved'),
        ('OffHook', 'Off Hook'),
        ('Dialing', 'Dialing'),
        ('Ring', 'Ring'),
        ('Ringing', 'Ringing'),
        ('Up', 'Up'),
        ('Busy', 'Busy'),
        ('Dialing Offhook', 'Dialing Offhook'),
        ('Pre-ring', 'Pre-ring'),
        ('Unknown', 'Unknown'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    channel_name = models.CharField(max_length=100, unique=True, db_index=True)
    unique_id = models.CharField(max_length=100, db_index=True)
    caller_id = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    caller_id_name = models.CharField(max_length=100, null=True, blank=True)
    connected_line = models.CharField(max_length=100, null=True, blank=True)
    connected_line_name = models.CharField(max_length=100, null=True, blank=True)
    state = models.CharField(max_length=50, choices=STATE_CHOICES, default='Unknown', db_index=True)
    context = models.CharField(max_length=100, null=True, blank=True)
    extension = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    priority = models.IntegerField(null=True, blank=True)
    account_code = models.CharField(max_length=100, null=True, blank=True)
    bridged_channel = models.CharField(max_length=100, null=True, blank=True)
    application = models.CharField(max_length=100, null=True, blank=True)
    application_data = models.TextField(null=True, blank=True)
    duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    creation_time = models.DateTimeField(db_index=True)
    last_update = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True, db_index=True)
    
    class Meta:
        db_table = 'ami_channels'
        indexes = [
            models.Index(fields=['state', 'last_update']),
            models.Index(fields=['is_active', 'last_update']),
            models.Index(fields=['caller_id', 'last_update']),
            models.Index(fields=['extension', 'last_update']),
        ]
        ordering = ['-last_update']
        verbose_name = 'AMI Channel'
        verbose_name_plural = 'AMI Channels'
    
    def __str__(self):
        return f"{self.channel_name} - {self.state} - {self.caller_id}"
    
    @property
    def current_duration(self):
        """Calculate current duration in seconds"""
        if self.creation_time:
            return int((timezone.now() - self.creation_time).total_seconds())
        return 0
    
    def update_from_event(self, event_data):
        """Update channel from AMI event data"""
        if 'CallerIDNum' in event_data:
            self.caller_id = event_data['CallerIDNum']
        if 'CallerIDName' in event_data:
            self.caller_id_name = event_data['CallerIDName']
        if 'ConnectedLineNum' in event_data:
            self.connected_line = event_data['ConnectedLineNum']
        if 'ConnectedLineName' in event_data:
            self.connected_line_name = event_data['ConnectedLineName']
        if 'ChannelState' in event_data:
            self.state = event_data['ChannelState']
        if 'Context' in event_data:
            self.context = event_data['Context']
        if 'Exten' in event_data:
            self.extension = event_data['Exten']
        if 'Priority' in event_data:
            self.priority = event_data['Priority']
        if 'AccountCode' in event_data:
            self.account_code = event_data['AccountCode']
        if 'BridgedChannel' in event_data:
            self.bridged_channel = event_data['BridgedChannel']
        if 'Application' in event_data:
            self.application = event_data['Application']
        if 'ApplicationData' in event_data:
            self.application_data = event_data['ApplicationData']
        
        self.last_update = timezone.now()
        self.save()


class AMIPeer(models.Model):
    """
    Tasters SIP/IAX peers status via AMI events
    """
    PEER_TYPE_CHOICES = [
        ('SIP', 'SIP Peer'),
        ('IAX', 'IAX Peer'),
        ('PJSIP', 'PJSIP Peer'),
        ('DAHDI', 'DAHDI Channel'),
        ('Other', 'Other'),
    ]
    
    STATUS_CHOICES = [
        ('Unknown', 'Unknown'),
        ('Reachable', 'Reachable'),
        ('Unreachable', 'Unreachable'),
        ('Lagged', 'Lagged'),
        ('Unregistered', 'Unregistered'),
        ('Registered', 'Registered'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    peer_name = models.CharField(max_length=100, unique=True, db_index=True)
    peer_type = models.CharField(max_length=20, choices=PEER_TYPE_CHOICES, default='SIP', db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    port = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='Unknown', db_index=True)
    description = models.CharField(max_length=200, null=True, blank=True)
    is_registered = models.BooleanField(default=False, db_index=True)
    last_registration = models.DateTimeField(null=True, blank=True)
    last_unregistration = models.DateTimeField(null=True, blank=True)
    call_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    total_call_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    last_call_time = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'ami_peers'
        indexes = [
            models.Index(fields=['peer_type', 'status']),
            models.Index(fields=['is_registered', 'updated_at']),
            models.Index(fields=['ip_address', 'updated_at']),
        ]
        ordering = ['peer_type', 'peer_name']
        verbose_name = 'AMI Peer'
        verbose_name_plural = 'AMI Peers'
    
    def __str__(self):
        return f"{self.peer_name} - {self.peer_type} - {self.status}"
    
    def mark_registered(self, ip_address=None, port=None):
        """Mark peer as registered"""
        self.status = 'Registered'
        self.is_registered = True
        self.last_registration = timezone.now()
        if ip_address:
            self.ip_address = ip_address
        if port:
            self.port = port
        self.save()
    
    def mark_unregistered(self):
        """Mark peer as unregistered"""
        self.status = 'Unregistered'
        self.is_registered = False
        self.last_unregistration = timezone.now()
        self.save()
    
    def increment_call_count(self, call_duration=0):
        """Increment call count and total call time"""
        self.call_count += 1
        self.total_call_time += call_duration
        self.last_call_time = timezone.now()
        self.save()