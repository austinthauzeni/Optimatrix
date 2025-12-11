"""
Database models for supervisor portal
"""
import uuid
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator

class SupervisorProfile(models.Model):
"""
Extends user model with supervisor-specific information
"""
SUPERVISOR_LEVEL_CHOICES = [
('team_lead', 'Team Lead'),
('supervisor', 'Supervisor'),
('senior_supervisor', 'Senior Supervisor'),
('manager', 'Manager'),
]

id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
user = models.OneToOneField(User, on_delete=models.CASCADE, db_index=True)
supervisor_id = models.CharField(max_length=50, unique=True, db_index=True)
employee_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)

# Professional information
level = models.CharField(max_length=20, choices=SUPERVISOR_LEVEL_CHOICES, default='supervisor', db_index=True)
department = models.CharField(max_length=100, null=True, blank=True)
team = models.CharField(max_length=100, null=True, blank=True)
hire_date = models.DateField(null=True, blank=True)

# Contact information
phone_number = models.CharField(max_length=20, null=True, blank=True)
extension = models.CharField(max_length=10, null=True, blank=True)
profile_picture = models.ImageField(upload_to='supervisor_profiles/', null=True, blank=True)

# Management scope
managed_queues = models.JSONField(default=list)  # List of queue names
managed_teams = models.JSONField(default=list)  # List of team names
managed_agents = models.JSONField(default=list)  # List of agent IDs
access_level = models.CharField(max_length=20, default='team')  # team, department, global

# Permissions
can_manage_agents = models.BooleanField(default=True)
can_manage_queues = models.BooleanField(default=False)
can_view_reports = models.BooleanField(default=True)
can_manage_schedules = models.BooleanField(default=True)
can_monitor_calls = models.BooleanField(default=True)
can_barge_calls = models.BooleanField(default=False)
can_whisper_calls = models.BooleanField(default=True)
can_intercept_calls = models.BooleanField(default=False)

# Notification preferences
receive_agent_alerts = models.BooleanField(default=True)
receive_queue_alerts = models.BooleanField(default=True)
receive_system_alerts = models.BooleanField(default=True)
alert_thresholds = models.JSONField(default=dict)  # Custom alert thresholds

# Dashboard preferences
default_dashboard_view = models.CharField(max_length=50, default='team_overview')
dashboard_layout = models.JSONField(default=dict)
favorite_reports = models.JSONField(default=list)

created_at = models.DateTimeField(auto_now_add=True)
updated_at = models.DateTimeField(auto_now=True)

class Meta:
    db_table = 'supervisor_profiles'
    verbose_name = 'Supervisor Profile'
    verbose_name_plural = 'Supervisor Profiles'

def __str__(self):
    return f"{self.supervisor_id} - {self.user.get_full_name()}"

@property
def full_name(self):
    return self.user.get_full_name()

@property
def email(self):
    return self.user.email

@property
def managed_agents_count(self):
    """Get count of managed agents"""
    return len(self.managed_agents)

@property
def managed_queues_count(self):
    """Get count of managed queues"""
    return len(self.managed_queues)
class SupervisorTeam(models.Model):
"""
Defines teams managed by supervisors
"""
id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
name = models.CharField(max_length=100, unique=True, db_index=True)
description = models.TextField(null=True, blank=True)

# Team configuration
department = models.CharField(max_length=100, null=True, blank=True)
location = models.CharField(max_length=100, null=True, blank=True)
timezone = models.CharField(max_length=50, default='UTC')

# Team members
supervisor = models.ForeignKey(SupervisorProfile, on_delete=models.CASCADE, db_index=True)
agents = models.JSONField(default=list)  # List of agent IDs
queue_assignments = models.JSONField(default=list)  # List of queue names

# Performance targets
service_level_target = models.FloatField(default=80.0, validators=[MinValueValidator(0), MaxValueValidator(100)])
average_speed_answer_target = models.IntegerField(default=20, validators=[MinValueValidator(1)])  # in seconds
abandonment_rate_target = models.FloatField(default=5.0, validators=[MinValueValidator(0), MaxValueValidator(100)])
first_call_resolution_target = models.FloatField(default=75.0, validators=[MinValueValidator(0), MaxValueValidator(100)])

# Schedule
operating_hours = models.JSONField(default=dict)  # Weekly operating hours
break_schedules = models.JSONField(default=dict)  # Team break schedules

# Status
is_active = models.BooleanField(default=True, db_index=True)

created_at = models.DateTimeField(auto_now_add=True)
updated_at = models.DateTimeField(auto_now=True)

class Meta:
    db_table = 'supervisor_teams'
    ordering = ['name']
    verbose_name = 'Supervisor Team'
    verbose_name_plural = 'Supervisor Teams'

def __str__(self):
    return f"{self.name} - {self.supervisor.supervisor_id}"

@property
def agent_count(self):
    """Get number of agents in team"""
    return len(self.agents)

@property
def queue_count(self):
    """Get number of assigned queues"""
    return len(self.queue_assignments)

def add_agent(self, agent_id: str):
    """Add agent to team"""
    if agent_id not in self.agents:
        self.agents.append(agent_id)
        self.save()

def remove_agent(self, agent_id: str):
    """Remove agent from team"""
    if agent_id in self.agents:
        self.agents.remove(agent_id)
        self.save()
class SupervisorDashboard(models.Model):
"""
Stores supervisor dashboard configurations and layouts
"""
DASHBOARD_TYPE_CHOICES = [
('overview', 'Overview Dashboard'),
('realtime', 'Real-time Monitoring'),
('performance', 'Performance Analytics'),
('quality', 'Quality Management'),
('custom', 'Custom Dashboard'),
]

id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
supervisor = models.ForeignKey(SupervisorProfile, on_delete=models.CASCADE, db_index=True)
name = models.CharField(max_length=100, db_index=True)
dashboard_type = models.CharField(max_length=20, choices=DASHBOARD_TYPE_CHOICES, default='overview', db_index=True)
is_default = models.BooleanField(default=False, db_index=True)

# Layout configuration
layout_config = models.JSONField(default=dict)  # Dashboard layout
widget_config = models.JSONField(default=dict)  # Widget settings
data_sources = models.JSONField(default=list)  # Data sources for dashboard

# Display settings
refresh_interval = models.IntegerField(default=30, validators=[MinValueValidator(5)])  # in seconds
auto_refresh = models.BooleanField(default=True)
theme = models.CharField(max_length=20, default='light')  # light, dark, auto

# Access control
is_shared = models.BooleanField(default=False)
shared_with = models.JSONField(default=list)  # List of user IDs or team IDs

created_at = models.DateTimeField(auto_now_add=True)
updated_at = models.DateTimeField(auto_now=True)

class Meta:
    db_table = 'supervisor_dashboards'
    unique_together = ['supervisor', 'name']
    indexes = [
        models.Index(fields=['supervisor', 'is_default']),
        models.Index(fields=['dashboard_type', 'is_default']),
    ]
    verbose_name = 'Supervisor Dashboard'
    verbose_name_plural = 'Supervisor Dashboards'

def __str__(self):
    return f"{self.supervisor.supervisor_id} - {self.name}"

def save(self, *args, **kwargs):
    """Ensure only one default dashboard per supervisor"""
    if self.is_default:
        SupervisorDashboard.objects.filter(
            supervisor=self.supervisor,
            is_default=True
        ).update(is_default=False)
    super().save(*args, **kwargs)
class SupervisorAlert(models.Model):
"""
Tracks alerts and notifications for supervisors
"""
ALERT_TYPE_CHOICES = [
('queue_performance', 'Queue Performance'),
('agent_performance', 'Agent Performance'),
('service_level', 'Service Level'),
('abandonment_rate', 'Abandonment Rate'),
('long_wait_time', 'Long Wait Time'),
('agent_status', 'Agent Status'),
('system_health', 'System Health'),
('custom', 'Custom Alert'),
]

PRIORITY_CHOICES = [
    ('low', 'Low Priority'),
    ('medium', 'Medium Priority'),
    ('high', 'High Priority'),
    ('critical', 'Critical Priority'),
]

STATUS_CHOICES = [
    ('active', 'Active'),
    ('acknowledged', 'Acknowledged'),
    ('resolved', 'Resolved'),
    ('dismissed', 'Dismissed'),
]

id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
supervisor = models.ForeignKey(SupervisorProfile, on_delete=models.CASCADE, db_index=True)
alert_type = models.CharField(max_length=50, choices=ALERT_TYPE_CHOICES, db_index=True)
priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium', db_index=True)
status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', db_index=True)

# Alert details
title = models.CharField(max_length=200)
message = models.TextField()
trigger_value = models.FloatField(null=True, blank=True)
threshold_value = models.FloatField(null=True, blank=True)

# Affected entities
affected_queues = models.JSONField(default=list)
affected_agents = models.JSONField(default=list)
related_entity_id = models.CharField(max_length=100, null=True, blank=True)  # queue name, agent ID, etc.

# Timing
triggered_at = models.DateTimeField(db_index=True)
acknowledged_at = models.DateTimeField(null=True, blank=True)
resolved_at = models.DateTimeField(null=True, blank=True)
acknowledged_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='acknowledged_alerts')

# Resolution
resolution_notes = models.TextField(null=True, blank=True)
resolution_action = models.CharField(max_length=200, null=True, blank=True)

# Notification
is_notified = models.BooleanField(default=False)
notification_sent_at = models.DateTimeField(null=True, blank=True)

created_at = models.DateTimeField(auto_now_add=True)

class Meta:
    db_table = 'supervisor_alerts'
    indexes = [
        models.Index(fields=['supervisor', 'status']),
        models.Index(fields=['alert_type', 'status']),
        models.Index(fields=['priority', 'triggered_at']),
        models.Index(fields=['triggered_at', 'status']),
    ]
    ordering = ['-triggered_at']
    verbose_name = 'Supervisor Alert'
    verbose_name_plural = 'Supervisor Alerts'

def __str__(self):
    return f"{self.alert_type} - {self.title} - {self.priority}"

def acknowledge(self, user: User = None):
    """Acknowledge the alert"""
    self.status = 'acknowledged'
    self.acknowledged_at = timezone.now()
    if user:
        self.acknowledged_by = user
    self.save()

def resolve(self, notes: str = None, action: str = None):
    """Resolve the alert"""
    self.status = 'resolved'
    self.resolved_at = timezone.now()
    self.resolution_notes = notes
    self.resolution_action = action
    self.save()

def dismiss(self):
    """Dismiss the alert"""
    self.status = 'dismissed'
    self.save()

@property
def duration(self):
    """Calculate alert duration in seconds"""
    if self.resolved_at:
        return int((self.resolved_at - self.triggered_at).total_seconds())
    elif self.acknowledged_at:
        return int((self.acknowledged_at - self.triggered_at).total_seconds())
    else:
        return int((timezone.now() - self.triggered_at).total_seconds())
class SupervisorReport(models.Model):
"""
Stores supervisor report configurations and history
"""
REPORT_TYPE_CHOICES = [
('daily_summary', 'Daily Summary'),
('performance_analysis', 'Performance Analysis'),
('quality_monitoring', 'Quality Monitoring'),
('agent_activity', 'Agent Activity'),
('queue_analysis', 'Queue Analysis'),
('custom', 'Custom Report'),
]

FORMAT_CHOICES = [
    ('pdf', 'PDF'),
    ('excel', 'Excel'),
    ('csv', 'CSV'),
    ('html', 'HTML'),
    ('json', 'JSON'),
]

SCHEDULE_CHOICES = [
    ('once', 'Once'),
    ('daily', 'Daily'),
    ('weekly', 'Weekly'),
    ('monthly', 'Monthly'),
    ('custom', 'Custom Schedule'),
]

id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
supervisor = models.ForeignKey(SupervisorProfile, on_delete=models.CASCADE, db_index=True)
name = models.CharField(max_length=100, db_index=True)
report_type = models.CharField(max_length=50, choices=REPORT_TYPE_CHOICES, db_index=True)
format = models.CharField(max_length=10, choices=FORMAT_CHOICES, default='pdf', db_index=True)

# Report configuration
parameters = models.JSONField(default=dict)  # Report parameters and filters
columns = models.JSONField(default=list)  # Selected columns
filters = models.JSONField(default=dict)  # Data filters

# Scheduling
schedule = models.CharField(max_length=20, choices=SCHEDULE_CHOICES, default='once', db_index=True)
schedule_config = models.JSONField(default=dict)  # Cron expression or schedule details
is_active = models.BooleanField(default=True, db_index=True)

# Delivery
recipients = models.JSONField(default=list)  # List of email addresses
include_data = models.BooleanField(default=True)
include_charts = models.BooleanField(default=True)

# Execution history
last_run = models.DateTimeField(null=True, blank=True)
last_status = models.CharField(max_length=20, null=True, blank=True)  # success, failed, running
total_runs = models.IntegerField(default=0, validators=[MinValueValidator(0)])

created_at = models.DateTimeField(auto_now_add=True)
updated_at = models.DateTimeField(auto_now=True)

class Meta:
    db_table = 'supervisor_reports'
    indexes = [
        models.Index(fields=['supervisor', 'is_active']),
        models.Index(fields=['report_type', 'is_active']),
        models.Index(fields=['schedule', 'is_active']),
    ]
    verbose_name = 'Supervisor Report'
    verbose_name_plural = 'Supervisor Reports'

def __str__(self):
    return f"{self.supervisor.supervisor_id} - {self.name} - {self.report_type}"

def mark_run(self, status: str):
    """Mark report execution"""
    self.last_run = timezone.now()
    self.last_status = status
    self.total_runs += 1
    self.save()
class CallMonitoringSession(models.Model):
"""
Tracks call monitoring sessions by supervisors
"""
MONITORING_TYPE_CHOICES = [
('silent', 'Silent Monitoring'),
('whisper', 'Whisper Coaching'),
('barge', 'Barge In'),
('intercept', 'Call Intercept'),
]

id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
supervisor = models.ForeignKey(SupervisorProfile, on_delete=models.CASCADE, db_index=True)
agent = models.ForeignKey('agents.AgentProfile', on_delete=models.CASCADE, db_index=True)
call = models.ForeignKey('queue_processor.CallSession', on_delete=models.CASCADE, db_index=True)

# Session details
monitoring_type = models.CharField(max_length=20, choices=MONITORING_TYPE_CHOICES, db_index=True)
start_time = models.DateTimeField(db_index=True)
end_time = models.DateTimeField(null=True, blank=True, db_index=True)
duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds

# Monitoring actions
whisper_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
barge_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])
intercept_count = models.IntegerField(default=0, validators=[MinValueValidator(0)])

# Evaluation
quality_score = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(100)])
evaluation_notes = models.TextField(null=True, blank=True)
evaluation_categories = models.JSONField(default=dict)  # Category-wise scores

# Technical details
channel = models.CharField(max_length=100, null=True, blank=True)
recording_available = models.BooleanField(default=False)
recording_path = models.CharField(max_length=500, null=True, blank=True)

# Status
is_completed = models.BooleanField(default=False, db_index=True)
is_acknowledged = models.BooleanField(default=False, db_index=True)
acknowledged_at = models.DateTimeField(null=True, blank=True)

created_at = models.DateTimeField(auto_now_add=True)

class Meta:
    db_table = 'call_monitoring_sessions'
    indexes = [
        models.Index(fields=['supervisor', 'start_time']),
        models.Index(fields=['agent', 'start_time']),
        models.Index(fields=['monitoring_type', 'start_time']),
    ]
    ordering = ['-start_time']
    verbose_name = 'Call Monitoring Session'
    verbose_name_plural = 'Call Monitoring Sessions'

def __str__(self):
    return f"{self.supervisor.supervisor_id} monitoring {self.agent.agent_id} - {self.call.call_id}"

def calculate_duration(self):
    """Calculate monitoring duration"""
    if self.end_time:
        self.duration = int((self.end_time - self.start_time).total_seconds())
    else:
        self.duration = int((timezone.now() - self.start_time).total_seconds())
    self.save()

def end_session(self):
    """End monitoring session"""
    self.end_time = timezone.now()
    self.calculate_duration()
    self.is_completed = True
    self.save()

def acknowledge(self):
    """Acknowledge the monitoring session by agent"""
    self.is_acknowledged = True
    self.acknowledged_at = timezone.now()
    self.save()
class SupervisorActionLog(models.Model):
"""
Logs actions performed by supervisors for audit purposes
"""
ACTION_TYPE_CHOICES = [
('agent_management', 'Agent Management'),
('queue_management', 'Queue Management'),
('call_monitoring', 'Call Monitoring'),
('report_generation', 'Report Generation'),
('system_configuration', 'System Configuration'),
('alert_management', 'Alert Management'),
('team_management', 'Team Management'),
]

id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
supervisor = models.ForeignKey(SupervisorProfile, on_delete=models.CASCADE, db_index=True)
action_type = models.CharField(max_length=50, choices=ACTION_TYPE_CHOICES, db_index=True)
action_name = models.CharField(max_length=200, db_index=True)

# Action details
description = models.TextField()
parameters = models.JSONField(default=dict)  # Action parameters
result = models.JSONField(default=dict)  # Action result

# Affected entities
affected_agents = models.JSONField(default=list)
affected_queues = models.JSONField(default=list)
affected_teams = models.JSONField(default=list)

# Timing
performed_at = models.DateTimeField(db_index=True)
duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds

# Status
status = models.CharField(max_length=20, default='completed')  # completed, failed, cancelled
error_message = models.TextField(null=True, blank=True)

# Client information
ip_address = models.GenericIPAddressField(null=True, blank=True)
user_agent = models.TextField(null=True, blank=True)

created_at = models.DateTimeField(auto_now_add=True)

class Meta:
    db_table = 'supervisor_action_logs'
    indexes = [
        models.Index(fields=['supervisor', 'performed_at']),
        models.Index(fields=['action_type', 'performed_at']),
        models.Index(fields=['status', 'performed_at']),
    ]
    ordering = ['-performed_at']
    verbose_name = 'Supervisor Action Log'
    verbose_name_plural = 'Supervisor Action Logs'

def __str__(self):
    return f"{self.supervisor.supervisor_id} - {self.action_type} - {self.action_name}"