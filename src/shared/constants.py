"""
Constants for Optimax system
"""

# Queue Event Types
QUEUE_EVENT_TYPES = {
    'ENTERQUEUE': 'enterqueue',
    'CONNECT': 'connect', 
    'ABANDON': 'abandon',
    'COMPLETECALLER': 'complete_caller',
    'COMPLETEAGENT': 'complete_agent',
    'RINGNOANSWER': 'ring_no_answer',
    'EXITEMPTY': 'exit_empty',
    'PAUSE': 'pause',
    'UNPAUSE': 'unpause',
    'PENALTY': 'penalty',
    'RINGING': 'ringing',
    'HANGUP': 'hangup',
}

# Call Statuses
CALL_STATUS = {
    'QUEUED': 'queued',
    'RINGING': 'ringing',
    'CONNECTED': 'connected',
    'COMPLETED': 'completed',
    'ABANDONED': 'abandoned',
    'FAILED': 'failed',
    'MISSED': 'missed',
}

# Agent Statuses
AGENT_STATUS = {
    'LOGGED_OUT': 'logged_out',
    'AVAILABLE': 'available',
    'ON_CALL': 'on_call',
    'ON_BREAK': 'on_break',
    'PAUSED': 'paused',
    'WRAP_UP': 'wrap_up',
}

# Queue Statuses
QUEUE_STATUS = {
    'ACTIVE': 'active',
    'PAUSED': 'paused',
    'INACTIVE': 'inactive',
    'MAINTENANCE': 'maintenance',
}

# Recording Formats
RECORDING_FORMATS = {
    'WAV': 'wav',
    'MP3': 'mp3',
    'GSM': 'gsm',
}

# Permission Levels
PERMISSION_LEVELS = {
    'AGENT': 'agent',
    'SUPERVISOR': 'supervisor',
    'ADMINISTRATOR': 'administrator',
    'SYSTEM_ADMIN': 'system_admin',
}

# System Defaults
DEFAULT_CONFIG = {
    'MAX_CONCURRENT_CALLS': 100,
    'CALL_TIMEOUT': 300,  # 5 minutes
    'AGENT_WRAP_UP_TIME': 30,  # 30 seconds
    'QUEUE_TIMEOUT': 600,  # 10 minutes
    'MAX_QUEUE_SIZE': 50,
    'RECORDING_QUALITY': 'high',
    'REALTIME_UPDATE_INTERVAL': 5,  # 5 seconds
}

# Error Codes
ERROR_CODES = {
    'INVALID_QUEUE': 1001,
    'AGENT_NOT_FOUND': 1002,
    'CALL_NOT_FOUND': 1003,
    'RECORDING_NOT_FOUND': 1004,
    'PERMISSION_DENIED': 1005,
    'SYSTEM_ERROR': 1006,
    'DATABASE_ERROR': 1007,
    'NETWORK_ERROR': 1008,
}

# API Response Codes
API_RESPONSE_CODES = {
    'SUCCESS': 200,
    'CREATED': 201,
    'BAD_REQUEST': 400,
    'UNAUTHORIZED': 401,
    'FORBIDDEN': 403,
    'NOT_FOUND': 404,
    'INTERNAL_ERROR': 500,
    'SERVICE_UNAVAILABLE': 503,
}

# Time Constants (in seconds)
TIME_CONSTANTS = {
    'ONE_MINUTE': 60,
    'FIVE_MINUTES': 300,
    'TEN_MINUTES': 600,
    'THIRTY_MINUTES': 1800,
    'ONE_HOUR': 3600,
    'ONE_DAY': 86400,
    'ONE_WEEK': 604800,
    'ONE_MONTH': 2592000,  # 30 days
    'ONE_YEAR': 31536000,  # 365 days
}

# File Size Limits (in bytes)
FILE_SIZE_LIMITS = {
    'RECORDING_MAX_SIZE': 100 * 1024 * 1024,  # 100 MB
    'LOGO_MAX_SIZE': 5 * 1024 * 1024,  # 5 MB
    'AVATAR_MAX_SIZE': 2 * 1024 * 1024,  # 2 MB
}

# Cache Keys
CACHE_KEYS = {
    'QUEUE_STATS': 'queue_stats:{queue_name}',
    'AGENT_STATUS': 'agent_status:{agent_id}',
    'SYSTEM_HEALTH': 'system_health',
    'ACTIVE_CALLS': 'active_calls',
    'RECORDING_URL': 'recording_url:{call_id}',
}

# Database Table Names
DB_TABLES = {
    'QUEUE_EVENTS': 'queue_events',
    'CALL_SESSIONS': 'call_sessions',
    'AGENTS': 'agents',
    'QUEUES': 'queues',
    'RECORDINGS': 'recordings',
    'USERS': 'auth_user',
}

# AMI Event Types
AMI_EVENT_TYPES = {
    'NEW_CHANNEL': 'Newchannel',
    'HANGUP': 'Hangup',
    'BRIDGE_ENTER': 'BridgeEnter',
    'BRIDGE_EXIT': 'BridgeExit',
    'DTMF': 'DTMF',
    'QUEUE_CALLER_JOIN': 'QueueCallerJoin',
    'QUEUE_CALLER_LEAVE': 'QueueCallerLeave',
    'AGENT_CONNECTED': 'AgentConnected',
    'AGENT_COMPLETE': 'AgentComplete',
}