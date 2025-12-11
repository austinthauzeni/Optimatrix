"""
Database models for agent portal
"""
import uuid
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator

class AgentProfile(models.Model):
    """
    Extends user model with agent-specific information
    """
    AGENT_ROLE_CHOICES = [
        ('agent', 'Agent'),
        ('senior_agent', 'Senior Agent'),
        ('team_lead', 'Team Lead'),
        ('supervisor', 'Supervisor'),
    ]
    
    AGENT_TYPE_CHOICES = [
        ('full_time', 'Full Time'),
        ('part_time', 'Part Time'),
        ('contract', 'Contract'),
        ('remote', 'Remote'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, db_index=True)
    agent_id = models.CharField(max_length=50, unique=True, db_index=True)
    employee_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    
    # Personal information
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    extension = models.CharField(max_length=10, null=True, blank=True)
    profile_picture = models.ImageField(upload_to='agent_profiles/', null=True, blank=True)
    bio = models.TextField(null=True, blank=True)
    
    # Professional information
    role = models.CharField(max_length=20, choices=AGENT_ROLE_CHOICES, default='agent', db_index=True)
    agent_type = models.CharField(max_length=20, choices=AGENT_TYPE_CHOICES, default='full_time', db_index=True)
    department = models.CharField(max_length=100, null=True, blank=True)
    team = models.CharField(max_length=100, null=True, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    
    # Skills and capabilities
    skills = models.JSONField(default=list)  # List of skills/tags
    languages = models.JSONField(default=list)  # List of languages spoken
    max_concurrent_calls = models.IntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(5)])
    can_handle_voicemail = models.BooleanField(default=True)
    can_transfer_calls = models.BooleanField(default=True)
    can_conference_calls = models.BooleanField(default=False)
    
    # Schedule and availability
    work_schedule = models.JSONField(default=dict)  # Weekly schedule
    timezone = models.CharField(max_length=50, default='UTC')
    preferred_queues = models.JSONField(default=list)  # Preferred queues to work in
    
    # Performance settings
    wrap_up_time = models.IntegerField(default=30, validators=[MinValueValidator(0)])  # in seconds
    auto_answer = models.BooleanField(default=False)
    recording_consent = models.BooleanField(default=True)
    
    # Status and activity
    last_login = models.DateTimeField(null=True, blank=True)
    last_status_change = models.DateTimeField(null=True, blank=True)
    total_login_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    is_active = models.BooleanField(default=True, db_index=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agent_profiles'
        verbose_name = 'Agent Profile'
        verbose_name_plural = 'Agent Profiles'
    
    def __str__(self):
        return f"{self.agent_id} - {self.user.get_full_name()}"
    
    @property
    def full_name(self):
        return self.user.get_full_name()
    
    @property
    def email(self):
        return self.user.email
    
    @property
    def username(self):
        return self.user.username
    
    def update_last_login(self):
        """Update last login timestamp"""
        self.last_login = timezone.now()
        self.save()


class AgentSession(models.Model):
    """
    Tracks agent login sessions
    """
    SESSION_TYPE_CHOICES = [
        ('login', 'Login Session'),
        ('break', 'Break Session'),
        ('training', 'Training Session'),
        ('meeting', 'Meeting Session'),
        ('system', 'System Session'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, db_index=True)
    session_type = models.CharField(max_length=20, choices=SESSION_TYPE_CHOICES, default='login', db_index=True)
    
    # Session timing
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(null=True, blank=True, db_index=True)
    duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    
    # Session details
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)
    workstation = models.CharField(max_length=100, null=True, blank=True)
    
    # Status during session
    initial_status = models.CharField(max_length=50, default='logged_out')
    final_status = models.CharField(max_length=50, null=True, blank=True)
    
    # Activity metrics
    calls_handled = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    talk_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    wrap_up_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    
    # System information
    is_auto_logout = models.BooleanField(default=False)
    logout_reason = models.CharField(max_length=200, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'agent_sessions'
        indexes = [
            models.Index(fields=['agent', 'start_time']),
            models.Index(fields=['session_type', 'start_time']),
        ]
        ordering = ['-start_time']
        verbose_name = 'Agent Session'
        verbose_name_plural = 'Agent Sessions'
    
    def __str__(self):
        return f"{self.agent.agent_id} - {self.session_type} - {self.start_time}"
    
    def calculate_duration(self):
        """Calculate session duration"""
        if self.end_time:
            self.duration = int((self.end_time - self.start_time).total_seconds())
        else:
            self.duration = int((timezone.now() - self.start_time).total_seconds())
        self.save()
    
    def end_session(self, final_status: str = None, is_auto_logout: bool = False, reason: str = None):
        """End the session"""
        self.end_time = timezone.now()
        self.calculate_duration()
        
        if final_status:
            self.final_status = final_status
        
        self.is_auto_logout = is_auto_logout
        self.logout_reason = reason
        
        self.save()


class AgentBreak(models.Model):
    """
    Tracks agent breaks and time off
    """
    BREAK_TYPE_CHOICES = [
        ('coffee', 'Coffee Break'),
        ('lunch', 'Lunch Break'),
        ('restroom', 'Restroom Break'),
        ('training', 'Training Break'),
        ('meeting', 'Meeting Break'),
        ('personal', 'Personal Break'),
        ('technical', 'Technical Issue'),
        ('other', 'Other Break'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, db_index=True)
    break_type = models.CharField(max_length=20, choices=BREAK_TYPE_CHOICES, db_index=True)
    
    # Break timing
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(null=True, blank=True, db_index=True)
    scheduled_duration = models.IntegerField(validators=[MinValueValidator(1)])  # in seconds
    actual_duration = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    
    # Break details
    reason = models.TextField(null=True, blank=True)
    is_scheduled = models.BooleanField(default=False)
    is_approved = models.BooleanField(default=True)
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    
    # Status
    status = models.CharField(max_length=20, default='active', db_index=True)  # active, completed, cancelled
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agent_breaks'
        indexes = [
            models.Index(fields=['agent', 'start_time']),
            models.Index(fields=['break_type', 'start_time']),
            models.Index(fields=['status', 'start_time']),
        ]
        ordering = ['-start_time']
        verbose_name = 'Agent Break'
        verbose_name_plural = 'Agent Breaks'
    
    def __str__(self):
        return f"{self.agent.agent_id} - {self.break_type} - {self.start_time}"
    
    def calculate_duration(self):
        """Calculate actual break duration"""
        if self.end_time:
            self.actual_duration = int((self.end_time - self.start_time).total_seconds())
        else:
            self.actual_duration = int((timezone.now() - self.start_time).total_seconds())
        self.save()
    
    def end_break(self):
        """End the break"""
        self.end_time = timezone.now()
        self.calculate_duration()
        self.status = 'completed'
        self.save()
    
    def cancel_break(self):
        """Cancel the break"""
        self.end_time = timezone.now()
        self.calculate_duration()
        self.status = 'cancelled'
        self.save()
    
    @property
    def is_overdue(self):
        """Check if break is overdue"""
        if not self.end_time and self.scheduled_duration > 0:
            elapsed = (timezone.now() - self.start_time).total_seconds()
            return elapsed > self.scheduled_duration
        return False


class AgentQueueAssignment(models.Model):
    """
    Manages agent assignments to queues
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, db_index=True)
    queue = models.ForeignKey('queue_processor.Queue', on_delete=models.CASCADE, db_index=True)
    
    # Assignment details
    penalty = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # Queue penalty
    is_active = models.BooleanField(default=True, db_index=True)
    is_paused = models.BooleanField(default=False, db_index=True)
    pause_reason = models.CharField(max_length=200, null=True, blank=True)
    
    # Performance settings
    max_calls = models.IntegerField(default=1, validators=[MinValueValidator(1)])
    wrap_up_time = models.IntegerField(default=30, validators=[MinValueValidator(0)])  # in seconds
    call_timeout = models.IntegerField(default=60, validators=[MinValueValidator(10)])  # in seconds
    
    # Statistics
    calls_handled = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    total_talk_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    average_handle_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    
    # Assignment period
    assigned_at = models.DateTimeField(auto_now_add=True)
    assigned_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='removed_assignments')
    
    class Meta:
        db_table = 'agent_queue_assignments'
        unique_together = ['agent', 'queue']
        indexes = [
            models.Index(fields=['agent', 'is_active']),
            models.Index(fields=['queue', 'is_active']),
            models.Index(fields=['is_active', 'is_paused']),
        ]
        verbose_name = 'Agent Queue Assignment'
        verbose_name_plural = 'Agent Queue Assignments'
    
    def __str__(self):
        return f"{self.agent.agent_id} -> {self.queue.name}"
    
    def pause_assignment(self, reason: str = None):
        """Pause queue assignment"""
        self.is_paused = True
        self.pause_reason = reason
        self.save()
    
    def resume_assignment(self):
        """Resume queue assignment"""
        self.is_paused = False
        self.pause_reason = None
        self.save()
    
    def remove_assignment(self, removed_by: User = None):
        """Remove queue assignment"""
        self.is_active = False
        self.removed_at = timezone.now()
        self.removed_by = removed_by
        self.save()


class AgentPerformance(models.Model):
    """
    Tracks agent performance metrics
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, db_index=True)
    date = models.DateField(db_index=True)
    
    # Call statistics
    total_calls = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    answered_calls = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    missed_calls = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    abandoned_calls = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    
    # Duration statistics
    total_talk_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    total_wrap_up_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    total_hold_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    average_handle_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    
    # Quality metrics
    first_call_resolution = models.FloatField(default=0.0, validators=[MinValueValidator(0), MaxValueValidator(100)])  # percentage
    customer_satisfaction = models.FloatField(default=0.0, validators=[MinValueValidator(0), MaxValueValidator(100)])  # percentage
    quality_score = models.FloatField(default=0.0, validators=[MinValueValidator(0), MaxValueValidator(100)])  # percentage
    
    # Productivity metrics
    login_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    available_time = models.IntegerField(default=0, validators=[MinValueValidator(0)])  # in seconds
    utilization_rate = models.FloatField(default=0.0, validators=[MinValueValidator(0), MaxValueValidator(100)])  # percentage
    
    # Adherence metrics
    schedule_adherence = models.FloatField(default=0.0, validators=[MinValueValidator(0), MaxValueValidator(100)])  # percentage
    break_adherence = models.FloatField(default=0.0, validators=[MinValueValidator(0), MaxValueValidator(100)])  # percentage
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agent_performance'
        unique_together = ['agent', 'date']
        indexes = [
            models.Index(fields=['date']),
            models.Index(fields=['agent', 'date']),
        ]
        verbose_name = 'Agent Performance'
        verbose_name_plural = 'Agent Performances'
    
    def __str__(self):
        return f"{self.agent.agent_id} - {self.date}"
    
    @property
    def answer_rate(self):
        """Calculate answer rate"""
        if self.total_calls == 0:
            return 0.0
        return (self.answered_calls / self.total_calls) * 100
    
    @property
    def average_talk_time(self):
        """Calculate average talk time"""
        if self.answered_calls == 0:
            return 0
        return self.total_talk_time / self.answered_calls
    
    @property
    def average_wrap_up_time(self):
        """Calculate average wrap-up time"""
        if self.answered_calls == 0:
            return 0
        return self.total_wrap_up_time / self.answered_calls


class AgentNote(models.Model):
    """
    Stores notes and comments about agents
    """
    NOTE_TYPE_CHOICES = [
        ('performance', 'Performance Note'),
        ('coaching', 'Coaching Note'),
        ('disciplinary', 'Disciplinary Note'),
        ('recognition', 'Recognition Note'),
        ('general', 'General Note'),
        ('customer_feedback', 'Customer Feedback'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low Priority'),
        ('medium', 'Medium Priority'),
        ('high', 'High Priority'),
        ('critical', 'Critical Priority'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, db_index=True)
    author = models.ForeignKey(User, on_delete=models.CASCADE, db_index=True)
    
    # Note content
    note_type = models.CharField(max_length=20, choices=NOTE_TYPE_CHOICES, default='general', db_index=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium', db_index=True)
    title = models.CharField(max_length=200)
    content = models.TextField()
    
    # Reference information
    related_call = models.ForeignKey('queue_processor.CallSession', on_delete=models.SET_NULL, null=True, blank=True)
    related_queue = models.ForeignKey('queue_processor.Queue', on_delete=models.SET_NULL, null=True, blank=True)
    
    # Visibility and status
    is_private = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False, db_index=True)
    requires_follow_up = models.BooleanField(default=False)
    follow_up_date = models.DateTimeField(null=True, blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agent_notes'
        indexes = [
            models.Index(fields=['agent', 'created_at']),
            models.Index(fields=['note_type', 'created_at']),
            models.Index(fields=['priority', 'created_at']),
            models.Index(fields=['requires_follow_up', 'follow_up_date']),
        ]
        ordering = ['-created_at']
        verbose_name = 'Agent Note'
        verbose_name_plural = 'Agent Notes'
    
    def __str__(self):
        return f"{self.agent.agent_id} - {self.title} - {self.created_at}"
    
    @property
    def is_overdue_follow_up(self):
        """Check if follow-up is overdue"""
        if self.requires_follow_up and self.follow_up_date:
            return timezone.now() > self.follow_up_date
        return False


class AgentGoal(models.Model):
    """
    Tracks performance goals for agents
    """
    GOAL_TYPE_CHOICES = [
        ('calls_handled', 'Calls Handled'),
        ('answer_rate', 'Answer Rate'),
        ('average_handle_time', 'Average Handle Time'),
        ('first_call_resolution', 'First Call Resolution'),
        ('customer_satisfaction', 'Customer Satisfaction'),
        ('quality_score', 'Quality Score'),
        ('adherence', 'Schedule Adherence'),
        ('attendance', 'Attendance'),
        ('other', 'Other Goal'),
    ]
    
    PERIOD_CHOICES = [
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('yearly', 'Yearly'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, db_index=True)
    goal_type = models.CharField(max_length=50, choices=GOAL_TYPE_CHOICES, db_index=True)
    period = models.CharField(max_length=20, choices=PERIOD_CHOICES, db_index=True)
    
    # Goal details
    target_value = models.FloatField(validators=[MinValueValidator(0)])
    current_value = models.FloatField(default=0, validators=[MinValueValidator(0)])
    unit = models.CharField(max_length=20, default='count')
    
    # Time period
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(db_index=True)
    
    # Status and progress
    is_active = models.BooleanField(default=True, db_index=True)
    progress_percentage = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    is_achieved = models.BooleanField(default=False, db_index=True)
    
    # Additional information
    description = models.TextField(null=True, blank=True)
    assigned_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agent_goals'
        indexes = [
            models.Index(fields=['agent', 'is_active']),
            models.Index(fields=['goal_type', 'is_active']),
            models.Index(fields=['period', 'is_active']),
        ]
        verbose_name = 'Agent Goal'
        verbose_name_plural = 'Agent Goals'
    
    def __str__(self):
        return f"{self.agent.agent_id} - {self.goal_type} - {self.period}"
    
    def calculate_progress(self):
        """Calculate progress percentage"""
        if self.target_value == 0:
            self.progress_percentage = 0
        else:
            self.progress_percentage = (self.current_value / self.target_value) * 100
        
        self.is_achieved = self.progress_percentage >= 100
        self.save()
    
    def update_current_value(self, new_value: float):
        """Update current value and recalculate progress"""
        self.current_value = new_value
        self.calculate_progress()
    
    @property
    def is_expired(self):
        """Check if goal period has expired"""
        return timezone.now().date() > self.end_date